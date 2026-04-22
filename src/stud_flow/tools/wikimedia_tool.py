"""
CrewAI-compatible Wikimedia Commons Image Search Tool.

Searches Wikimedia Commons for educational images with proper attribution.
Free API, no key required. Includes rate limiting and call caps.
"""

from stud_flow.tools.search_cache import get_cache
import logging
import time
import requests
from crewai.tools import BaseTool
from pydantic import Field, PrivateAttr


logger = logging.getLogger(__name__)

WIKIMEDIA_API = "https://commons.wikimedia.org/w/api.php"

# Rate limiter (shared state)
_last_request_time = 0.0


def _rate_limit():
    """Ensure at least 1.5 seconds between Wikimedia API requests."""
    global _last_request_time
    now = time.time()
    elapsed = now - _last_request_time
    if elapsed < 1.5:
        time.sleep(1.5 - elapsed)
    _last_request_time = time.time()


def search_wikimedia_images(query: str, limit: int = 3, use_cache:bool = True) -> list[dict]:
    """Search Wikimedia Commons for images matching the query.

    Args:
        query: Search terms for finding images.
        limit: Maximum number of results to return.

    Returns:
        List of dicts with keys: title, thumb_url, page_url, attribution.
    """
    cache = get_cache(namespace="wikimedia_images")
    cache_key = cache._make_key(query, limit) if hasattr(cache, '_make_key') else None
    if use_cache and cache_key:
        cached = cache.get(cache_key)
        if cached is not None:
            print(f"   💾 Cache hit for: {query[:50]}...")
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
            continue  # Skip missing pages

        imageinfo = page.get("imageinfo", [{}])[0]
        mime = imageinfo.get("mime", "")

        # Only include actual images
        if not mime.startswith("image/"):
            continue

        # Extract metadata
        extmeta = imageinfo.get("extmetadata", {})
        artist = extmeta.get("Artist", {}).get("value", "Unknown")
        license_name = extmeta.get("LicenseShortName", {}).get("value", "")
        description = extmeta.get("ImageDescription", {}).get("value", "")

        # Clean HTML from artist/description
        import re
        artist = re.sub(r"<[^>]+>", "", artist).strip()
        description = re.sub(r"<[^>]+>", "", description).strip()

        # Prefer thumbnail URL, fallback to full URL
        thumb_url = imageinfo.get("thumburl", imageinfo.get("url", ""))
        page_url = imageinfo.get("descriptionurl", "")

        # Build attribution string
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
        cache.set(cache_key, results, query) if cache_key else None

    return results


class WikimediaSearchTool(BaseTool):
    """Search Wikimedia Commons for educational images (rate-limited).

    The agent can use this to find relevant images for concepts that
    benefit from visual representation. Each call returns up to 3 images
    with proper attribution. Limited number of calls per task.
    """

    name: str = "search_wikimedia_image"
    description: str = (
        "Search Wikimedia Commons for educational images related to a concept. "
        "Returns image URL, attribution, and description. "
        "Use this when a concept would benefit from a visual illustration "
        "(e.g., diagrams, photos of hardware, scientific visualizations). "
        "⚠️ You have a LIMITED number of image searches — use them wisely! "
        "Only search for nodes where a real photo/image truly aids understanding. "
        "For process flows or relationships, use Mermaid diagrams in content instead."
        "use english for query and choose keywords that are likely to yield good results (e.g., 'Von Neumann Architecture Diagram' instead of just 'Von Neumann')."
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
        """Execute a Wikimedia Commons image search.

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
            f"🖼️ Image search {self._call_count}/{self.max_calls} "
            f"(remaining: {remaining}): {query[:80]}"
        )

        images = search_wikimedia_images(query, limit=self.results_per_query)

        if not images:
            return (
                f"No images found for: '{query}'. "
                f"Consider using a Mermaid diagram instead. "
                f"({remaining} image searches remaining)"
            )

        lines = [f"🖼️ Found {len(images)} images ({remaining} searches remaining):"]
        lines.append("")

        for i, img in enumerate(images, 1):
            lines.append(f"[{i}] **{img['title']}**")
            lines.append(f"    Image URL: {img['thumb_url']}")
            lines.append(f"    Attribution: {img['attribution']}")
            lines.append(f"    Page: {img['page_url']}")
            if img.get("description"):
                lines.append(f"    Description: {img['description'][:150]}")
            lines.append("")

        lines.append(
            "To use an image, set the node's `illustration_url` to the Image URL, "
            "`illustration_caption` to a descriptive caption, and "
            "`illustration_attribution` to the Attribution string."
        )

        return "\n".join(lines)

    def reset(self):
        """Reset the call counter."""
        self._call_count = 0
