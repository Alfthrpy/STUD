import os
import threading
import time
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import stud_flow.ir.store as ir_store
import stud_flow.tools.ir_search_tool as ir_search_tool


class _FakeCollection:
    def __init__(self) -> None:
        self.active = 0
        self.max_active = 0
        self.query_started_at: list[float] = []
        self.lock = threading.Lock()

    def query(self, **kwargs):
        with self.lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            self.query_started_at.append(time.monotonic())

        time.sleep(0.02)

        with self.lock:
            self.active -= 1

        return {
            "documents": [["relevant evidence"]],
            "metadatas": [[{"source": "reference.pdf", "page": 1}]],
            "distances": [[0.1]],
        }


class IRSearchThrottlingTests(unittest.TestCase):
    def test_collection_is_initialized_once_for_parallel_calls(self):
        init_count = 0
        init_lock = threading.Lock()
        collection = object()

        def fake_embedding_function(*args, **kwargs):
            nonlocal init_count
            with init_lock:
                init_count += 1
            time.sleep(0.05)
            return object()

        class FakeClient:
            def list_collections(self):
                return [type("CollectionInfo", (), {"name": ir_store.COLLECTION_NAME})()]

            def get_collection(self, **kwargs):
                return collection

        with tempfile.TemporaryDirectory() as temp_dir:
            ir_store._collection = None
            with (
                patch.object(ir_store, "STORE_PATH", Path(temp_dir)),
                patch.object(ir_store, "get_embedding_function", fake_embedding_function),
                patch.object(ir_store.chromadb, "PersistentClient", lambda **kwargs: FakeClient()),
            ):
                with ThreadPoolExecutor(max_workers=3) as pool:
                    collections = list(pool.map(lambda _: ir_store.get_collection(), range(3)))

        ir_store._collection = None
        self.assertEqual(init_count, 1)
        self.assertTrue(all(item is collection for item in collections))

    def test_parallel_calls_are_queued_with_cooldown(self):
        original_get_collection = ir_search_tool.get_collection
        original_cooldown = os.environ.get("IR_TOOL_COOLDOWN_SECONDS")
        fake_collection = _FakeCollection()

        try:
            ir_search_tool.get_collection = lambda: fake_collection
            ir_search_tool._last_ir_call_finished = 0.0
            os.environ["IR_TOOL_COOLDOWN_SECONDS"] = "0.1"
            tool = ir_search_tool.IRSearchTool()

            with ThreadPoolExecutor(max_workers=3) as pool:
                results = list(
                    pool.map(
                        lambda query: tool._run(query, 1, 0.35, None),
                        ["query one", "query two", "query three"],
                    )
                )

            self.assertEqual(fake_collection.max_active, 1)
            self.assertEqual(len(results), 3)

            intervals = [
                current - previous
                for previous, current in zip(
                    fake_collection.query_started_at,
                    fake_collection.query_started_at[1:],
                )
            ]
            self.assertTrue(all(interval >= 0.11 for interval in intervals), intervals)
        finally:
            ir_search_tool.get_collection = original_get_collection
            ir_search_tool._last_ir_call_finished = 0.0
            if original_cooldown is None:
                os.environ.pop("IR_TOOL_COOLDOWN_SECONDS", None)
            else:
                os.environ["IR_TOOL_COOLDOWN_SECONDS"] = original_cooldown


if __name__ == "__main__":
    unittest.main()
