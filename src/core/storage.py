import json
from pathlib import Path
from urllib.parse import unquote

from src.config import DATA_DIR


def save_json(data: object, name: str, output_dir: Path = DATA_DIR) -> Path:
    """Write structured data to `data/<name>.json`."""
    count = len(data) if isinstance(data, (list, dict)) else 1
    print(f"Parsed {count} {name} entries")
    out_path = output_dir / f"{name}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
    print(f"Created {out_path}")
    return out_path


def save_urls(urls: list[str], output_path: str | Path) -> Path:
    """Write a list of URLs (one per line) to a `.txt` file."""
    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text("\n".join(urls) + ("\n" if urls else ""), encoding="utf-8")
    return out_file


def load_urls(file_path: str | Path, exclude_files: bool = True) -> list[str]:
    """Read non-empty URLs from a `.txt` file."""
    path = Path(file_path)
    if not path.is_file():
        return []
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and (not exclude_files or "/wiki/File:" not in line)
    ]


def load_existing_items(
    json_path: str | Path,
) -> tuple[list[dict[str, object]], set[str]]:
    """Load already-crawled valid JSON records so reruns can skip duplicates."""
    path = Path(json_path)
    if not path.is_file():
        return [], set()

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return [], set()

    if not isinstance(raw, list):
        return [], set()

    valid_items: list[dict[str, object]] = []
    seen_keys: set[str] = set()

    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("Name") or "").strip()
        if not name and not item.get("Sublocations") and not item.get("FishingLocations"):
            continue
        valid_items.append(item)
        if name:
            seen_keys.add(name.lower())
            seen_keys.add(name.replace(" ", "_").lower())
        link = str(item.get("Link") or "").strip()
        if link:
            seen_keys.add(link)
            slug = unquote(link.rstrip("/").split("/")[-1]).lower()
            seen_keys.add(slug)
            seen_keys.add(slug.replace("_", " "))

    return valid_items, seen_keys


def to_html(content: str, output_path: str | Path = "index.html") -> str:
    """Wrap an HTML fragment in a standalone document for local inspection."""
    html_content = f"""<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>FischMap Preview</title>
</head>
<body>
{content}
</body>
</html>
"""
    path = Path(output_path)
    path.write_text(html_content, encoding="utf-8")
    return str(path.resolve())
