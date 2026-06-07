from stud_flow.tools.mermaid_tool import GenerateMermaidDiagramTool


def test_clean_strips_markdown_fence():
    tool = GenerateMermaidDiagramTool()
    dsl = """```mermaid
flowchart LR
  A["Input"] --> B["Output"]
```"""
    cleaned = tool._clean_and_validate(dsl)
    assert cleaned.startswith("flowchart LR")
    assert "```" not in cleaned


def test_clean_normalizes_unicode_arrows():
    tool = GenerateMermaidDiagramTool()
    dsl = """flowchart LR
  A["Input"] → B["Output"]
"""
    cleaned = tool._clean_and_validate(dsl)
    assert 'A["Input"] --> B["Output"]' in cleaned


def test_clean_normalizes_common_edge_label_mistakes():
    tool = GenerateMermaidDiagramTool()
    dsl = """flowchart LR
  A["Start"] -.-->|"O(1) Access"| B["End"]
"""
    cleaned = tool._clean_and_validate(dsl)
    assert 'A["Start"] -.->|O(1) Access| B["End"]' in cleaned


def test_clean_rejects_unknown_start_keyword():
    tool = GenerateMermaidDiagramTool()
    dsl = """notMermaid
  A --> B
"""
    try:
        tool._clean_and_validate(dsl)
        assert False, "Should reject unknown Mermaid keyword"
    except ValueError as exc:
        assert "valid Mermaid keyword" in str(exc)


def test_clean_rejects_one_line_diagram():
    tool = GenerateMermaidDiagramTool()
    try:
        tool._clean_and_validate("flowchart LR")
        assert False, "Should reject one-line diagrams"
    except ValueError as exc:
        assert "only one line" in str(exc)


if __name__ == "__main__":
    import sys

    try:
        test_clean_strips_markdown_fence()
        test_clean_normalizes_unicode_arrows()
        test_clean_normalizes_common_edge_label_mistakes()
        test_clean_rejects_unknown_start_keyword()
        test_clean_rejects_one_line_diagram()
        print("All GenerateMermaidDiagramTool tests passed successfully!")
    except Exception as exc:
        print("Test failed:", exc)
        sys.exit(1)
