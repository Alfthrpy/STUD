"""
CrewAI-compatible Image Search Tool.

Supports searching for educational images via Wikimedia Commons (free)
or Google Images via Serper.dev (requires SERPER_API_KEY).
"""

from stud_flow.tools.search_cache import get_cache
import logging
import time
import requests
import os
import re
from typing import Literal
from crewai.tools import BaseTool
from pydantic import Field, PrivateAttr

logger = logging.getLogger(__name__)

WIKIMEDIA_API = "https://commons.wikimedia.org/w/api.php"
SERPER_API = "https://google.serper.dev/images"

# URL -> atribusi untuk setiap gambar yang benar-benar dikembalikan ke agent.
# Flow memakainya untuk membuang URL karangan.
ISSUED_IMAGES: dict[str, str] = {}

# Rate limiter (shared state)
_last_request_time = 0.0

def _rate_limit():
    """Ensure at least 1.5 seconds between API requests."""
    global _last_request_time
    now = time.time()
    elapsed = now - _last_request_time
    if elapsed < 1.5:
        time.sleep(1.5 - elapsed)
    _last_request_time = time.time()

def search_wikimedia_images(query: str, limit: int = 3, use_cache: bool = True) -> list[dict]:
    """Search Wikimedia Commons for images matching the query."""
    cache = get_cache(namespace="wikimedia_images")
    cache_key = cache._make_key(query, limit) if hasattr(cache, '_make_key') else None
    if use_cache and cache_key:
        cached = cache.get(cache_key)
        if cached is not None:
            logger.debug(f"[CACHE HIT WIKIMEDIA] {query[:50]}...")
            return cached.get("results", [])

    _rate_limit()

    try:
        response = requests.get(
            WIKIMEDIA_API,
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": query,
                "gsrnamespace": 6,  # File namespace
                "gsrlimit": limit,
                "prop": "imageinfo",
                "iiprop": "url|extmetadata|mime",
                "iiurlwidth": 800,  # Thumbnail width
                "format": "json",
                "origin": "*",
            },
            headers={
                "User-Agent": "EducationalContentGenerator/1.0 (academic research project)"
            },
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()

    except requests.RequestException as e:
        logger.error(f"Wikimedia search failed: {e}")
        return []

    pages = data.get("query", {}).get("pages", {})
    if not pages:
        return []

    results = []
    for page_id, page in pages.items():
        if int(page_id) < 0:
            continue

        imageinfo = page.get("imageinfo", [{}])[0]
        mime = imageinfo.get("mime", "")

        if not mime.startswith("image/"):
            continue

        extmeta = imageinfo.get("extmetadata", {})
        artist = extmeta.get("Artist", {}).get("value", "Unknown")
        license_name = extmeta.get("LicenseShortName", {}).get("value", "")
        description = extmeta.get("ImageDescription", {}).get("value", "")

        artist = re.sub(r"<[^>]+>", "", artist).strip()
        description = re.sub(r"<[^>]+>", "", description).strip()

        thumb_url = imageinfo.get("thumburl", imageinfo.get("url", ""))
        page_url = imageinfo.get("descriptionurl", "")

        attribution_parts = []
        if artist and artist != "Unknown":
            attribution_parts.append(artist)
        if license_name:
            attribution_parts.append(license_name)
        attribution_parts.append("via Wikimedia Commons")
        attribution = " — ".join(attribution_parts)

        results.append({
            "title": page.get("title", "").replace("File:", ""),
            "thumb_url": thumb_url,
            "page_url": page_url,
            "attribution": attribution,
            "description": description[:200] if description else "",
        })

    if use_cache and cache_key and results:
        cache.set(cache_key, results, query)

    return results

def  search_serper_images(query: str, limit: int = 3, use_cache: bool = True) -> list[dict]:
    """Search Google Images via Serper.dev for the query."""
    api_key = os.environ.get("SERPER_API_KEY") or os.environ.get("SERPER_DEV_API_KEY")
    if not api_key:
        logger.error("SERPER_API_KEY or SERPER_DEV_API_KEY environment variable is missing.")
        return []

    cache = get_cache(namespace="serper_images")
    cache_key = cache._make_key(query, limit) if hasattr(cache, '_make_key') else None
    if use_cache and cache_key:
        cached = cache.get(cache_key)
        if cached is not None:
            logger.debug(f"[CACHE HIT SERPER] {query[:50]}...")
            return cached.get("results", [])

    _rate_limit()

    try:
        payload = {"q": query}
        headers = {
            'X-API-KEY': api_key,
            'Content-Type': 'application/json'
        }
        response = requests.post(
            SERPER_API,
            json=payload,
            headers=headers,
            timeout=15
        )
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as e:
        logger.error(f"Serper search failed: {e}")
        return []

    images = data.get("images", [])
    if not images:
        return []

    results = []
    for img in images[:limit]:
        title = img.get("title", "")
        thumb_url = img.get("imageUrl", "")  # Serper gives imageUrl and link
        page_url = img.get("link", "")
        source = img.get("source", "Unknown Source")
        
        attribution = f"Image via {source} (Google Images)"
        
        results.append({
            "title": title,
            "thumb_url": thumb_url,
            "page_url": page_url,
            "attribution": attribution,
            "description": title[:200],
        })

    if use_cache and cache_key and results:
        cache.set(cache_key, results, query)

    return results

class ImageSearchTool(BaseTool):
    """Search for educational images using specified service (Wikimedia or Serper)."""

    name: str = "search_image"
    description: str = (
        "Search for educational images related to a concept. "
        "Returns image URL, attribution, and description. "
        "Use this when a concept would benefit from a visual illustration "
        "(e.g., diagrams, photos of hardware, scientific visualizations). "
        "⚠️ You have a LIMITED number of image searches — use them wisely! "
        "Only search for nodes where a real photo/image truly aids understanding. "
        "For process flows or relationships, use Mermaid diagrams in content instead. "
        "Use simple English for query and choose broad keywords that are likely to yield good results (e.g., 'Server network', 'Microprocessor', 'Algorithm flowchart'). Avoid long descriptive phrases."
    )

    service: Literal["wikimedia", "serper"] = Field(
        default="wikimedia",
        description="The image search service to use."
    )
    max_calls: int = Field(
        default=10,
        description="Maximum number of image search calls per task."
    )
    results_per_query: int = Field(
        default=3,
        description="Number of images to return per search."
    )

    _call_count: int = PrivateAttr(default=0)

    def _run(self, query: str) -> str:
        """Execute an image search.

        Args:
            query: Search query for finding educational images.

        Returns:
            Formatted string of image results, or a limit-reached message.
        """
        if self._call_count >= self.max_calls:
            msg = (
                f"⚠️ Image search limit reached ({self.max_calls}/{self.max_calls}). "
                f"Use Mermaid diagrams for remaining nodes that need visuals."
            )
            logger.warning(f"Tool call blocked: {msg}")
            return msg

        self._call_count += 1
        remaining = self.max_calls - self._call_count

        logger.info(
            f"[IMG SEARCH] {self._call_count}/{self.max_calls} "
            f"(remaining: {remaining}) using {self.service}: {query[:80]}"
        )

        if self.service == "serper":
            images = search_serper_images(query, limit=self.results_per_query)
        else:
            images = search_wikimedia_images(query, limit=self.results_per_query)

        if not images:
            return (
                f"No images found for: '{query}'. "
                f"Consider using a Mermaid diagram instead. "
                f"({remaining} image searches remaining)"
            )

        lines = [f"Found {len(images)} images ({remaining} searches remaining):"]
        lines.append("")

        for i, img in enumerate(images, 1):
            ISSUED_IMAGES[img["thumb_url"]] = img["attribution"]
            lines.append(f"[{i}] **{img['title']}**")
            lines.append(f"    Image URL: {img['thumb_url']}")
            lines.append(f"    Attribution: {img['attribution']}")
            lines.append(f"    Page: {img['page_url']}")
            if img.get("description"):
                lines.append(f"    Description: {img['description'][:150]}")
            lines.append("")

        lines.append(
            "To use an image: set `illustration_url` = Image URL, "
            "`illustration_caption` = descriptive caption, "
            "`illustration_attribution` = Attribution string."
        )

        return "\n".join(lines)

    def reset(self):
        """Reset the call counter."""
        self._call_count = 0
