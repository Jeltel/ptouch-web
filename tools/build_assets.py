"""Copy Material Design Icons, Icons8 PNGs + fonts into app/static/vendor and build a search index.

Usage: python tools/build_assets.py <node_modules dir> [<dir with Icons8 zips/PNGs>]
"""

import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "static" / "vendor"

# Status variants (cookie-alert, fish-off, ...) that would only clutter the kitchen overview.
VARIANT = re.compile(r"-(off|alert|check|clock|cog|edit|lock|minus|plus|refresh|remove|settings)(-|$)")

# Dutch search words -> icon names, best one first. Leave out "-outline":
# the outline version is put first automatically when there is one.
NL = {
    # keuken
    "zout": "shaker", "peper": "shaker chili-mild", "paprika": "chili-mild",
    "chili": "chili-hot chili-medium chili-mild", "cayenne": "chili-hot", "sambal": "chili-hot",
    "kerrie": "chili-medium bowl-mix", "curry": "chili-medium bowl-mix", "specerij": "shaker leaf",
    "kruiden": "leaf sprout grass", "basilicum": "leaf", "oregano": "leaf", "tijm": "leaf",
    "rozemarijn": "leaf", "peterselie": "leaf", "munt": "leaf", "laurier": "leaf", "kaneel": "shaker leaf",
    "ei": "egg egg-fried", "eieren": "egg egg-fried", "bloem": "barley", "meel": "barley", "tarwe": "barley",
    "gerst": "barley", "havermout": "barley bowl-mix", "muesli": "bowl-mix barley",
    "granola": "bowl-mix barley", "ontbijt": "bowl-mix coffee", "rijst": "rice bowl", "noedels": "noodles",
    "pasta": "pasta", "spaghetti": "pasta", "macaroni": "pasta", "couscous": "bowl", "quinoa": "seed bowl",
    "linzen": "seed bowl", "bonen": "seed", "kikkererwten": "seed bowl", "erwten": "seed",
    "zaden": "seed sprout", "pitten": "seed", "sesam": "seed", "sesamzaad": "seed", "maanzaad": "seed",
    "zonnebloem": "flower seed", "zonnebloempitten": "flower seed", "gember": "sprout leaf", "knoflook": "sprout leaf",
    "noten": "peanut", "pinda": "peanut", "pindakaas": "peanut",
    "amandel": "peanut seed", "cashew": "peanut", "walnoot": "peanut", "suiker": "spoon-sugar cube",
    "basterd": "spoon-sugar", "poedersuiker": "spoon-sugar cupcake", "snoep": "candy candycane",
    "drop": "candy", "chocola": "candy cookie", "chocolade": "candy cookie", "cacao": "coffee candy",
    "koek": "cookie", "koekjes": "cookie", "taart": "cake-variant cake-layered", "bakpoeder": "cupcake muffin",
    "bakken": "cake-variant muffin", "vanille": "cupcake", "gist": "bread-slice",
    "brood": "bread-slice baguette", "beschuit": "bread-slice", "crackers": "cookie",
    "croissant": "food-croissant", "muffin": "muffin", "cupcake": "cupcake", "koffie": "coffee coffee-maker",
    "bonen koffie": "coffee", "thee": "tea kettle", "melk": "cow cup", "melkpoeder": "cow cup",
    "kaas": "cheese", "boter": "cheese", "olie": "bottle-tonic water", "olijfolie": "bottle-tonic water",
    "azijn": "bottle-tonic", "saus": "bottle-tonic soy-sauce", "ketchup": "bottle-tonic",
    "sojasaus": "soy-sauce", "siroop": "bottle-tonic", "honing": "beehive bee",
    "jam": "fruit-cherries food-apple", "wortel": "carrot", "wortelen": "carrot", "appel": "food-apple",
    "citroen": "fruit-citrus", "limoen": "fruit-citrus", "sinaasappel": "fruit-citrus",
    "druiven": "fruit-grapes", "rozijnen": "fruit-grapes", "meloen": "fruit-watermelon",
    "watermeloen": "fruit-watermelon", "ananas": "fruit-pineapple", "kersen": "fruit-cherries",
    "peren": "fruit-pear", "fruit": "food-apple fruit-grapes fruit-cherries", "groente": "carrot leek corn",
    "prei": "leek", "mais": "corn", "popcorn": "popcorn", "salade": "leaf bowl-mix", "paddenstoel": "mushroom",
    "champignon": "mushroom", "champignons": "mushroom", "vlees": "food-steak",
    "gehakt": "food-steak hamburger", "biefstuk": "food-steak", "kip": "food-drumstick",
    "kalkoen": "food-turkey", "vis": "fish", "worst": "sausage", "soep": "pot-steam bowl",
    "bouillon": "pot-steam", "pizza": "pizza", "hamburger": "hamburger", "friet": "french-fries",
    "ijs": "ice-cream ice-pop", "diepvries": "snowflake fridge", "vriezer": "snowflake fridge",
    "koelkast": "fridge", "bier": "beer glass-mug-variant", "wijn": "glass-wine bottle-wine",
    "drank": "bottle-soda glass-cocktail", "frisdrank": "bottle-soda", "water": "water cup-water",
    "hond": "dog bone", "kat": "cat paw", "hondenvoer": "bone dog paw", "kattenvoer": "cat fish paw",
    "brokken": "paw bone",
    # onderdelen / klussen
    "moer": "nut", "moeren": "nut", "bout": "screw-machine-flat-top screw-lag nut",
    "bouten": "screw-machine-flat-top screw-lag nut", "schroef": "screw-flat-top screw-round-top screw-lag",
    "schroeven": "screw-flat-top screw-round-top screw-lag", "spijker": "nail hammer",
    "spijkers": "nail hammer", "plug": "screw-round-top tools", "pluggen": "screw-round-top tools",
    "boor": "tools screwdriver", "boren": "tools screwdriver", "gereedschap": "tools toolbox",
    "sleutel": "wrench key", "hamer": "hammer", "beitel": "tools", "meten": "tape-measure ruler",
    "liniaal": "ruler", "magneet": "magnet", "magneten": "magnet", "kabel": "power-plug usb",
    "kabels": "power-plug usb", "usb": "usb-flash-drive usb", "stekker": "power-plug",
    "stroom": "power-plug lightning-bolt", "elektra": "lightning-bolt power-plug", "lamp": "lightbulb",
    "lampjes": "lightbulb", "led": "led-on led-strip", "batterij": "battery", "batterijen": "battery",
    "accu": "battery-charging car-battery", "weerstand": "resistor", "weerstanden": "resistor",
    "condensator": "chip", "diode": "led-on", "chip": "chip", "elektronica": "chip resistor",
    "sd": "sd micro-sd", "geheugen": "memory sd", "naald": "needle", "naalden": "needle", "garen": "needle",
    "naaien": "needle", "wol": "sheep needle", "knopen": "radiobox-marked", "schaar": "content-cut",
    "lijm": "bottle-tonic", "tape": "paper-roll", "verf": "format-paint bucket palette", "kwast": "brush",
    "pen": "pen", "pennen": "pen", "potlood": "pencil", "papier": "file paper-roll", "elastiek": "circle",
    "haak": "hook", "haken": "hook", "ketting": "link", "slot": "lock", "sleutels": "key key-chain",
    "filter": "filter", "zaadjes": "seed sprout", "zaad": "seed sprout", "planten": "sprout flower",
    "tuin": "watering-can shovel flower", "bloemen": "flower flower-tulip", "schoonmaak": "spray-bottle bucket",
    "medicijnen": "pill medical-bag", "pleisters": "bandage", "ehbo": "medical-bag bandage",
    "reserve": "package-variant archive", "diversen": "package-variant archive",
    "overig": "package-variant archive",
}


# Icons8 (free licence: PNG up to 100 px, with a link to icons8.com in the app).
# Files look like icons8-garlic-100.png or icons8-kawaii-bread-100-2.png.
ICONS8_FILE = re.compile(r"(?:.*/)?icons8-(.+?)-(\d+)(?:-(\d+))?\.png$")
ICONS8_SKIP = re.compile(r"mcdonald|heinz|^spam-can$|^list-view$|drive-thru|licensing|support-program")

# Dutch words -> Icons8 names (without "i8-"); these go before the Material icons of NL.
NL8 = {
    "knoflook": "garlic", "ui": "onion", "uien": "onion", "sjalot": "onion", "zout": "salt-shaker sodium",
    "peper": "spice", "rijst": "rice-bowl", "suiker": "sugar spoon-of-sugar sugar-cubes sugar-cube",
    "basterd": "spoon-of-sugar sugar", "klontjes": "sugar-cubes sugar-cube", "zoetstof": "sweetener",
    "poedersuiker": "sugar spoon-of-sugar", "bloem": "flour", "meel": "flour", "tarwe": "flour",
    "kaneel": "cinnamon-sticks cinnamon-roll", "specerij": "spice", "specerijen": "spice", "kruiden": "spice",
    "kerrie": "spice", "curry": "spice", "paprika": "paprika", "paprikapoeder": "spice paprika",
    "chili": "chili-pepper", "cayenne": "chili-pepper", "sambal": "chili-pepper sauce", "olie": "olive-oil",
    "olijfolie": "olive-oil", "honing": "honey", "noedels": "noodles", "mie": "noodles", "pasta": "spaghetti",
    "spaghetti": "spaghetti", "macaroni": "spaghetti", "havermout": "porridge", "pap": "porridge",
    "muesli": "porridge", "koffie": "coffee-beans coffee-bean", "melk": "milk-bottle",
    "yoghurt": "yogurt", "kwark": "yogurt", "kaas": "cheese", "ei": "eggs sunny-side-up-eggs",
    "eieren": "eggs sunny-side-up-eggs", "omelet": "omlette", "sesam": "sesame", "sesamzaad": "sesame",
    "pinda": "peanuts", "pinda's": "peanuts", "pindakaas": "peanuts", "noten": "nut hazelnut brazil-nut",
    "hazelnoot": "hazelnut", "paranoot": "brazil-nut", "mosterd": "mustard", "mayonaise": "mayonnaise",
    "mayo": "mayonnaise", "ketchup": "ketchup", "saus": "sauce", "sojasaus": "soy sauce",
    "worcestershire": "worcestershire-sauce", "soja": "soy", "blik": "tin-can", "conserven": "tin-can",
    "bonen": "soy", "brood": "bread the-toast baguette", "toast": "the-toast", "stokbrood": "baguette",
    "krentenbol": "bread", "naan": "naan", "tortilla": "wrap", "wraps": "wrap", "chips": "nachos",
    "popcorn": "popcorn", "jam": "jelly", "gelei": "jelly", "taart": "cake birthday-cake pie",
    "cake": "cake", "koek": "cookies cookie", "koekjes": "cookies cookie", "chocola": "chocolate-bar",
    "chocolade": "chocolate-bar", "cupcake": "cupcake", "donut": "doughnut", "croissant": "croissant",
    "pretzel": "pretzel brezel", "wortel": "carrot", "wortelen": "carrot", "prei": "leek",
    "tomaat": "tomato", "tomaten": "tomato", "aardappel": "potato", "aardappelen": "potato",
    "zoete aardappel": "sweet-potato", "komkommer": "cucumber", "broccoli": "broccoli",
    "spinazie": "spinach", "sla": "lettuce salad", "salade": "salad lettuce", "kool": "cabbage",
    "bloemkool": "cauliflower", "koolrabi": "kohlrabi", "champignon": "mushroom", "champignons": "mushroom",
    "paddenstoel": "mushroom", "olijf": "olive", "olijven": "olive", "avocado": "avocado",
    "guacamole": "guacamole", "mais": "corn", "erwten": "peas", "doperwten": "peas", "pompoen": "pumpkin",
    "biet": "beet", "bieten": "beet", "radijs": "radish", "selderij": "celery", "asperge": "asparagus",
    "asperges": "asparagus", "aubergine": "eggplant", "groente": "healthy-food vegetarian-food",
    "appel": "apple-fruit", "peer": "pear", "peren": "pear", "citroen": "citrus", "limoen": "citrus",
    "sinaasappel": "orange", "sinaasappelsap": "orange-juice", "sap": "orange-juice", "banaan": "banana",
    "aardbei": "strawberry", "aardbeien": "strawberry", "framboos": "raspberry", "frambozen": "raspberry",
    "kersen": "cherry", "druiven": "grapes", "rozijnen": "grapes", "perzik": "peach", "abrikoos": "apricot",
    "abrikozen": "apricot", "pruim": "plum", "pruimen": "plum", "papaja": "papaya",
    "kokos": "coconut", "ananas": "pineapple", "kiwi": "kiwi", "meloen": "melon cut-melon",
    "watermeloen": "watermelon slice-of-watermelon", "granaatappel": "pomegranate", "fruit": "healthy-food",
    "vlees": "meat steak beef", "biefstuk": "steak", "rund": "beef", "gehakt": "meat", "spek": "bacon",
    "bacon": "bacon", "ham": "jamon", "lam": "rack-of-lamb", "kip": "poultry-leg", "worst": "sausage sausages",
    "worstjes": "sausages", "vis": "whole-fish fish-fillet dressed-fish", "zalm": "fish-fillet",
    "garnalen": "prawn", "krab": "crab", "schelpdieren": "shellfish", "inktvis": "octopus",
    "sushi": "sushi", "pizza": "pizza", "hamburger": "hamburger", "friet": "french-fries",
    "patat": "french-fries", "taco": "taco", "dumplings": "dumplings dim-sum", "ijs": "ice-cream-cone",
    "lunch": "lunchbox tiffin", "broodtrommel": "lunchbox", "bbq": "barbecue", "barbecue": "barbecue",
}


def add_icons8(src: Path, index: list) -> None:
    """Copy the largest version of each Icons8 PNG in src (loose or in zips) to vendor/icons/i8-<name>.png."""
    best = {}  # name -> (size, variant, bytes)

    def consider(fname: str, read) -> None:
        m = ICONS8_FILE.match(fname)
        if not m:
            return
        name = m[1].lower()
        if ICONS8_SKIP.search(name) or not re.fullmatch(r"[a-z0-9-]+", name):
            return
        rank = (int(m[2]), -int(m[3] or 1))
        if name not in best or rank > best[name][0]:
            best[name] = (rank, read())

    for f in sorted(src.glob("*.zip")):
        with zipfile.ZipFile(f) as z:
            for n in z.namelist():
                consider(n, lambda n=n, z=z: z.read(n))
    for f in sorted(src.glob("*.png")):
        consider(f.name, f.read_bytes)

    for name, (_, data) in best.items():
        (OUT / "icons" / f"i8-{name}.png").write_bytes(data)
        index.append([f"i8-{name}", "Food", name.replace("-", " ")])


def with_outline(icons: str, names: set[str]) -> list[str]:
    """Outline versions first, the filled ones after them as alternatives."""
    found = [n for n in icons.split() if n in names or n + "-outline" in names]
    best = [n + "-outline" if n + "-outline" in names else n for n in found]
    return best + [n for n in found if n in names and n not in best]


def main(node_modules: str, icons8: Path | None = None) -> None:
    nm = Path(node_modules)
    mdi = nm / "@mdi" / "svg"
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "icons").mkdir(parents=True)
    (OUT / "fonts").mkdir()

    index = []
    for m in json.loads((mdi / "meta.json").read_text()):
        if m.get("deprecated") or "Brand / Logo" in m["tags"]:
            continue
        name = m["name"]
        # Firefox only draws an SVG on a canvas when it has a width and height.
        svg = (mdi / "svg" / f"{name}.svg").read_text().replace("<svg ", '<svg width="24" height="24" ', 1)
        (OUT / "icons" / f"{name}.svg").write_text(svg)
        category = m["tags"][0] if m["tags"] else ""
        if "Food / Drink" in m["tags"]:
            category = "Food" if not VARIANT.search(name) else ""
        index.append([name, category, " ".join(m["aliases"]).replace("-", " ")])
    if icons8 and icons8.is_dir():
        add_icons8(icons8, index)
    # Icons8 first (the kitchen icons), then each outline icon right before its filled version.
    index.sort(key=lambda row: (not row[0].startswith("i8-"), row[0].removesuffix("-outline"),
                                not row[0].endswith("-outline")))
    names = {row[0] for row in index}
    (OUT / "icons.json").write_text(json.dumps(index, separators=(",", ":")))

    missing = sorted({n for v in NL.values() for n in v.split() if n not in names and n + "-outline" not in names})
    if missing:
        print("Let op, iconen niet gevonden:", ", ".join(missing))
    i8 = {k: [f"i8-{n}" for n in v.split() if f"i8-{n}" in names] for k, v in NL8.items()}
    if any(n.startswith("i8-") for n in names):
        missing8 = sorted({n for v in NL8.values() for n in v.split() if f"i8-{n}" not in names})
        if missing8:
            print("Let op, Icons8-iconen niet gevonden:", ", ".join(missing8))
    nl = {k: i8.get(k, []) + with_outline(NL.get(k, ""), names) for k in {**NL, **NL8}}
    (OUT / "nl.json").write_text(json.dumps({k: v for k, v in nl.items() if v}, ensure_ascii=False))

    for fam in ("inter", "nunito"):
        for w in (500, 700, 800):
            src = nm / "@fontsource" / fam / "files" / f"{fam}-latin-{w}-normal.woff2"
            shutil.copy(src, OUT / "fonts" / src.name)
    n8 = sum(row[0].startswith("i8-") for row in index)
    print(f"{len(index)} iconen (waarvan {n8} van Icons8), {len(nl)} Nederlandse zoekwoorden")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "node_modules",
         Path(sys.argv[2]) if len(sys.argv) > 2 else None)
