from urllib.parse import urljoin
from bs4 import Tag

from src.config import BASE_URL


def has_class(el: Tag, target_class: str) -> bool:
    """Return True if `target_class` is present in `el`'s class list."""
    classes = el.get("class") or []
    return target_class in classes


def normalize_image_url(src: str | None) -> str:
    """Resolve protocol-relative or site-relative image URLs to full HTTPS URLs."""
    if not src:
        return ""
    if src.startswith("//"):
        return f"https:{src}"
    return urljoin(BASE_URL, src)


def parse_span(el: Tag, default: int = 1) -> dict[str, int]:
    """Parse HTML colspan and rowspan attributes safely."""
    def to_int(val: object) -> int:
        try:
            num = int(str(val).strip())
            return num if num > 1 else default
        except (ValueError, TypeError):
            return default

    return {
        "colspan": to_int(el.get("colspan")),
        "rowspan": to_int(el.get("rowspan")),
    }


def parse_html_table(table: Tag | None) -> dict:
    """Parse an HTML table (including MediaWiki location-fish-table) with rowspan/colspan support."""
    if table is None:
        return {}

    for hidden in table.select(".ext-floatingui-content, .sortkey, [aria-hidden='true'], [style*='display:none'], [style*='display: none']"):
        hidden.decompose()

    caption_el = table.find("caption")
    name = caption_el.get_text(" ", strip=True) if caption_el else ""
    headings: list[dict] = []
    body_content: list[dict[str, str]] = []

    body = table.find("tbody") or table
    header_els = table.find_all(attrs={"role": "columnheader"}) or table.select("thead tr:last-child th")
    if not header_els:
        th_rows = [tr for tr in body.find_all("tr") if tr.find("th") and not tr.find("td")]
        if th_rows:
            header_els = th_rows[-1].find_all("th")

    for heading in header_els:
        text = heading.get_text("", strip=True) if heading.find("br") else heading.get_text(" ", strip=True)
        headings.append({
            "heading": text,
            "span": parse_span(heading),
        })

    col_names = [h["heading"] for h in headings]
    pending: dict[int, tuple[str, int]] = {}  # col_idx -> (value, remaining_rows)

    for row in body.find_all("tr"):
        cells = row.find_all("td")
        if not cells:
            continue

        row_values: dict[int, str] = {}
        col_idx = 0

        def fill_pending(idx: int) -> int:
            while idx in pending:
                val, rem = pending[idx]
                row_values[idx] = val
                if rem > 1:
                    pending[idx] = (val, rem - 1)
                else:
                    del pending[idx]
                idx += 1
            return idx

        for cell in cells:
            col_idx = fill_pending(col_idx)
            val = cell.get_text(" ", strip=True)
            if val in ("-", "—", "None"):
                val = ""
            span = parse_span(cell)

            for offset in range(span["colspan"]):
                target_col = col_idx + offset
                row_values[target_col] = val
                if span["rowspan"] > 1:
                    pending[target_col] = (val, span["rowspan"] - 1)

            col_idx += span["colspan"]

        fill_pending(col_idx)

        item = {
            (col_names[i] if i < len(col_names) else f"col_{i}"): row_values[i]
            for i in sorted(row_values)
        }
        body_content.append(item)

    return {
        "name": name,
        "headings": headings,
        "rows": body_content,
    }


def extract_section_elements(heading: Tag) -> dict:
    """Collect figure, paragraph, and table elements after `heading` until the next heading."""
    result: dict = {}
    for sibling in heading.find_next_siblings():
        if not isinstance(sibling, Tag):
            continue
        if (
            has_class(sibling, "mw-heading3")
            or has_class(sibling, "mw-heading2")
            or sibling.name in ("h2", "h3")
        ):
            break
        if sibling.name == "style":
            continue

        if not sibling.get("class"):
            match sibling.name:
                case "figure":
                    a_el = sibling.find("a", href=True)
                    cap_el = sibling.find("figcaption")
                    fig_path = urljoin(BASE_URL, a_el["href"]) if a_el else ""
                    fig_name = cap_el.get_text(" ", strip=True) if cap_el else ""
                    if fig_path or fig_name:
                        result.setdefault("Image", []).append({
                            "Name": fig_name,
                            "Path": fig_path,
                        })
                case "p":
                    text = sibling.get_text(" ", strip=True)
                    if text:
                        result.setdefault("Description", []).append(text)
        elif has_class(sibling, "location-fish-table") or has_class(sibling, "fish-table"):
            table = parse_html_table(sibling)
            if table:
                result.setdefault("Tables", []).append(table)
        elif has_class(sibling, "content-table-wrapper"):
            table = parse_html_table(sibling.find(class_="content-table"))
            if table:
                result.setdefault("Tables", []).append(table)

    return result
