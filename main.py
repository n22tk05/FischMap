import asyncio
import sys

from src.crawlers.fish import fetch_fish_urls
from src.crawlers.location import fetch_location_by_url, fetch_locations
from src.crawlers.rod import run_rod
from src.crawlers.router import router


def main() -> None:
    args = sys.argv[1:]
    if not args:
        asyncio.run(router())
        return

    cmd = args[0].lower()
    if cmd == "fish":
        asyncio.run(fetch_fish_urls())
    elif cmd == "location":
        if len(args) > 1:
            detail = asyncio.run(fetch_location_by_url(args[1]))
            print("Parsed:", detail.get("Name", args[1]), "| Sublocations:", len(detail.get("Sublocations", [])))
        else:
            asyncio.run(fetch_locations())
    elif cmd == "rod":
        asyncio.run(run_rod())
    else:
        print("Usage: python main.py [fish | location [PageName] | rod]")
        sys.exit(1)


if __name__ == "__main__":
    main()
