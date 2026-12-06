from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
COOKIE_FILE = DATA_DIR / "cookies.txt"

BASE_URL = "https://fischipedia.org"
API_URL = f"{BASE_URL}/w/api.php"
USER_AGENT = "FischMap/1.0 (https://github.com/n22tk05/FischMap)"

NAVIGATOR = [
    "Fish",
    "Fishing_Rods",
    "Bait",
    "Guide",
    "Mutations",
    "Spears",
    "Harpoon_Guns",
    "Locations",
    "Boats",
    "Events",
    "Weather",
    "NPCs",
    "Shop",
    "Items",
    "Codes",
    "Enchanting",
    "Badges",
    "Companions",
    "Status_Effects",
    "Bobbers",
    "Titles",
    "Lanterns",
    "Skins",
    "Emotes",
]
