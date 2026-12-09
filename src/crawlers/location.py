import asyncio
import re
from pathlib import Path
from urllib.parse import unquote, urljoin
from bs4 import BeautifulSoup, Tag

from src.config import BASE_URL, DATA_DIR
from src.core.client import build_api_url, fetch_wiki_api_soup
from src.core.html_utils import extract_section_elements
from src.core.storage import load_existing_items, load_urls, save_json, save_urls

LOCATION_API_URL = build_api_url("Locations")


def _parse_gallery(gallery: Tag) -> list[str]:
    """Extract unique location wiki URLs from a MediaWiki <ul class='gallery'> element."""
    found_urls: dict[str, None] = {}

    for li in gallery.select("li.gallerybox"):
        link = li.find("a", href=True)
        if link is None:
            continue
        href = str(link["href"]).strip().split("#", 1)[0]
        if not href or "/wiki/File:" in href:
            continue
        found_urls.setdefault(urljoin(BASE_URL, href), None)

    return list(found_urls.keys())


def location_info(cell: Tag | None) -> dict[str, object]:
    """Extract heading, image, and key-value rows from a location infobox."""
    if cell is None:
        return {}

    result: dict[str, object] = {}
    heading_el = cell.find(class_="heading")
    result["Heading"] = heading_el.get_text(" ", strip=True) if heading_el else ""
    img_link = cell.find("a", href=True)
    result["Image"] = urljoin(BASE_URL, img_link["href"]) if img_link else ""

    information: dict[str, str] = {}
    for row in cell.find_all(class_="infobox-datarow"):
        title_el = row.find("p")
        content_el = row.find(class_="data-content")
        if title_el is None or content_el is None:
            continue
        information[title_el.get_text(" ", strip=True)] = content_el.get_text(" ", strip=True)
    result["Information"] = information
    return result


def sublocation_info(cell: Tag | None) -> list[dict[str, object]]:
    """Extract all sibling content grouped under each div.mw-heading3 section."""
    if cell is None:
        return []

    sections: list[dict[str, object]] = []
    for heading in cell.select("div.mw-heading3"):
        for edit_span in heading.select(".mw-editsection"):
            edit_span.decompose()
        title_el = heading.find("h3") or heading
        title = title_el.get_text(" ", strip=True)

        elements = extract_section_elements(heading)
        sections.append({
            "Name": title,
            **elements,
        })

    return sections


def location_detail_soup(soup: BeautifulSoup) -> dict[str, object]:
    """Parse infobox and mw-heading3 sections from a location detail page."""
    info = location_info(soup.find(class_="infobox"))
    sublocation = sublocation_info(soup.find(class_="mw-parser-output"))
    return {
        "Name": info.get("Heading", ""),
        "Info": info,
        "Sublocations": sublocation,
    }


def _format_table(table: dict) -> dict[str, object]:
    """Strip redundant heading metadata and group fish-table rows into Preferences & AvgValue."""
    name = str(table.get("name") or "").strip()
    rows = table.get("rows") or []
    if not rows:
        return {"Name": name, "Rows": []}

    pref_keys = ("Weather", "Time", "Season", "Bait")
    val_keys = ("C$/kg", "Kg", "C$")

    sample_keys = set(rows[0].keys()) if isinstance(rows[0], dict) else set()
    is_fish_table = bool(sample_keys & set(pref_keys)) and bool(sample_keys & set(val_keys))

    if not is_fish_table:
        return {"Name": name, "Rows": rows}

    formatted_fish: list[dict[str, object]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        item = dict(row)
        fish_entry: dict[str, object] = {
            "Name": item.pop("Name", ""),
            "Preferences": {k: item.pop(k, "") for k in pref_keys},
            "AvgValue": {k: item.pop(k, "") for k in val_keys},
        }
        if item:
            fish_entry.update(item)
        formatted_fish.append(fish_entry)

    return {
        "Name": name,
        "Fish": formatted_fish,
    }


def format_location_json(data: dict | None, link: str = "") -> dict[str, object] | None:
    """Filter empty entries and map raw location detail into structured JSON schema."""
    if not data:
        return None

    info = dict(data.get("Info") or {})
    name = str(data.get("Name") or info.get("Heading") or "").strip()
    raw_sections = data.get("Sublocations") or []
    if not name and not raw_sections:
        return None

    info_fields = dict(info.get("Information") or {})
    sea = info_fields.pop("Sea", "")
    gps_raw = info_fields.pop("GPS", "")
    gps = re.sub(r"\s*,\s*", ", ", str(gps_raw)).strip() if gps_raw else ""

    sublocations: list[dict[str, object]] = []
    fishing_locations: list[dict[str, object]] = []

    for sec in raw_sections:
        if not isinstance(sec, dict):
            continue
        sec_name = str(sec.get("Name") or "").strip()
        descs = [d.strip() for d in (sec.get("Description") or []) if isinstance(d, str) and d.strip()]
        images = sec.get("Image") or []
        tables = sec.get("Tables") or []

        if not sec_name and not descs and not images and not tables:
            continue

        entry: dict[str, object] = {"Name": sec_name}
        if descs:
            entry["Description"] = descs
        if images:
            entry["Image"] = images
        if tables:
            entry["Tables"] = [_format_table(t) for t in tables if isinstance(t, dict)]

        joined_desc = " ".join(descs).lower()
        if "fish can be caught" in joined_desc or tables:
            fishing_locations.append(entry)
        else:
            sublocations.append(entry)

    return {
        "Name": name,
        "Link": link,
        "Image": info.get("Image", ""),
        "Sea": sea,
        "GPS": gps,
        "Information": info_fields,
        "Sublocations": sublocations,
        "FishingLocations": fishing_locations,
    }


async def location_soup(
    soup: BeautifulSoup,
    output_path: str | Path = DATA_DIR / "locations_url.txt",
    json_path: str | Path = DATA_DIR / "location.json",
    max_retries: int = 3,
    retry_delay: float = 1.5,
) -> list[str]:
    """Extract first-gallery location URLs, resume from existing JSON, and retry skipped items."""
    galleries = soup.select("ul.gallery")
    if galleries:
        urls = _parse_gallery(galleries[0])
        out_file = save_urls(urls, output_path)
        print(f"Extracted {len(urls)} location URLs -> {out_file}")
    else:
        urls = load_urls(output_path)
        if not urls:
            return []
        print(f"Loaded {len(urls)} cached location URLs from {output_path}")

    result, existing_keys = load_existing_items(json_path)
    if result:
        print(f"Loaded {len(result)} existing locations from {json_path}")

    skipped: list[tuple[int, str, str]] = []

    for idx, url in enumerate(urls, start=1):
        title = unquote(url.rstrip("/").split("/")[-1])
        if (
            url in existing_keys
            or title.lower() in existing_keys
            or title.replace("_", " ").lower() in existing_keys
        ):
            print(f"Location {idx:<4}: [CACHED] {title}")
            continue

        api_url = build_api_url(title)
        detail_soup = await fetch_wiki_api_soup(api_url)
        formatted = format_location_json(location_detail_soup(detail_soup), link=url)
        if formatted is None:
            print(f"Location {idx:<4}: [SKIPPED] {title}")
            skipped.append((idx, url, title))
            continue
        result.append(formatted)
        existing_keys.update({url, title.lower(), title.replace("_", " ").lower()})
        print(f"Location {idx:<4}: {formatted['Name']}")

    for attempt in range(1, max_retries + 1):
        if not skipped:
            break
        print(f"\nRetry {attempt}/{max_retries} for {len(skipped)} skipped locations...")
        next_skipped: list[tuple[int, str, str]] = []
        for idx, url, title in skipped:
            await asyncio.sleep(retry_delay)
            api_url = build_api_url(title)
            detail_soup = await fetch_wiki_api_soup(api_url)
            formatted = format_location_json(location_detail_soup(detail_soup), link=url)
            if formatted is None:
                print(f"Location {idx:<4}: [SKIPPED {attempt}/{max_retries}] {title}")
                next_skipped.append((idx, url, title))
                continue
            result.append(formatted)
            existing_keys.update({url, title.lower(), title.replace("_", " ").lower()})
            print(f"Location {idx:<4}: [RECOVERED] {formatted['Name']}")
        skipped = next_skipped

    if skipped:
        print(f"Still skipped after {max_retries} retries: {[t for _, _, t in skipped]}")

    save_json(result, Path(json_path).stem)
    return urls


async def fetch_locations(
    local_html: str | Path = "locations.html",
    output_path: str | Path = DATA_DIR / "locations_url.txt",
) -> list[str]:
    """Load locations HTML locally if present, otherwise fetch via MediaWiki API."""
    path = Path(local_html)
    if path.is_file():
        soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    else:
        soup = await fetch_wiki_api_soup(LOCATION_API_URL)
    return await location_soup(soup, output_path=output_path)


async def fetch_location_by_url(target_url: str) -> dict[str, object]:
    """Fetch and parse a single location detail page directly via fetch_wiki_api_soup."""
    soup = await fetch_wiki_api_soup(target_url)
    formatted = format_location_json(location_detail_soup(soup), link=target_url)
    if formatted is not None:
        save_json(formatted, "locations")
        return formatted
    return {}
