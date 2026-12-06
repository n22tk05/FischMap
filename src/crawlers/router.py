import asyncio
import inspect
from pathlib import Path
from typing import Callable
from urllib.parse import urljoin
from bs4 import BeautifulSoup

from src.config import BASE_URL, DATA_DIR, NAVIGATOR
from src.core.client import build_api_url, fetch_wiki_api_soup
from src.core.storage import save_urls
from src.crawlers.fish import fish_soup
from src.crawlers.location import location_soup

MAIN_API_URL = build_api_url("Fisch_Wiki")

PARSERS: dict[str, Callable[[BeautifulSoup], object]] = {
    "Fish": fish_soup,
    "Locations": location_soup,
}


async def get_all_urls() -> list[str]:
    """Fetch Fisch_Wiki via MediaWiki API and extract unique URLs matching NAVIGATOR."""
    target_slugs = set(NAVIGATOR)
    soup = await fetch_wiki_api_soup(MAIN_API_URL)
    found_urls: dict[str, None] = {}

    for tag in soup.find_all("a", href=True):
        href = str(tag["href"]).strip().split("#", 1)[0].split("?", 1)[0]
        if "/wiki/" not in href:
            continue
        slug = href.rsplit("/wiki/", 1)[-1].strip("/")
        if slug in target_slugs:
            full_url = urljoin(BASE_URL, f"/wiki/{slug}")
            found_urls.setdefault(full_url, None)

    return list(found_urls.keys())


async def export_urls(output_path: str | Path = DATA_DIR / "urls.txt") -> list[str]:
    """Fetch NAVIGATOR-filtered URLs and write them to a .txt file."""
    urls = await get_all_urls()
    out_file = save_urls(urls, output_path)
    print(f"Extracted {len(urls)} NAVIGATOR URLs -> {out_file}")
    return urls


async def _process_route(url: str, semaphore: asyncio.Semaphore) -> None:
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    api_url = build_api_url(slug)
    async with semaphore:
        soup = await fetch_wiki_api_soup(api_url)
    if slug in PARSERS:
        res = PARSERS[slug](soup)
        if inspect.isawaitable(res):
            await res


async def router() -> None:
    """Export NAVIGATOR URLs, build MediaWiki API URLs, and fetch/parse each page."""
    urls = await export_urls()
    semaphore = asyncio.Semaphore(4)
    await asyncio.gather(*(_process_route(url, semaphore) for url in urls))
