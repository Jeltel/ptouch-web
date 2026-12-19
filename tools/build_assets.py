"""Copy Material Design Icons, Icons8 PNGs + fonts into app/static/vendor and build search indexes (en, nl).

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
    # kitchen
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
    # parts / DIY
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


# English search words -> icon names. Many English words already find their icon through the
# icon names and aliases themselves, so this only covers words whose icon is named differently.
EN = {
    # kitchen
    "salt": "shaker", "pepper": "shaker chili-mild", "paprika": "chili-mild", "chili": "chili-hot chili-medium chili-mild",
    "cayenne": "chili-hot", "curry": "chili-medium bowl-mix", "spice": "shaker leaf", "spices": "shaker leaf",
    "herbs": "leaf sprout grass", "basil": "leaf", "oregano": "leaf", "thyme": "leaf", "rosemary": "leaf",
    "parsley": "leaf", "mint": "leaf", "bay leaves": "leaf", "cinnamon": "shaker leaf", "eggs": "egg egg-fried",
    "flour": "barley", "wheat": "barley", "oats": "barley bowl-mix", "oatmeal": "barley bowl-mix",
    "porridge": "bowl-mix barley", "muesli": "bowl-mix barley", "granola": "bowl-mix barley", "cereal": "bowl-mix barley",
    "breakfast": "bowl-mix coffee", "noodles": "noodles", "spaghetti": "pasta", "macaroni": "pasta",
    "couscous": "bowl", "quinoa": "seed bowl", "lentils": "seed bowl", "beans": "seed", "chickpeas": "seed bowl",
    "peas": "seed", "seeds": "seed sprout", "sesame": "seed", "poppy seeds": "seed", "sunflower seeds": "flower seed",
    "ginger": "sprout leaf", "garlic": "sprout leaf", "nuts": "peanut", "peanuts": "peanut",
    "peanut butter": "peanut", "almonds": "peanut seed", "cashews": "peanut", "walnuts": "peanut",
    "sugar": "spoon-sugar cube", "icing sugar": "spoon-sugar cupcake", "sweets": "candy candycane",
    "candy": "candy candycane", "chocolate": "candy cookie", "cocoa": "coffee candy", "biscuits": "cookie",
    "cookies": "cookie", "cake": "cake-variant cake-layered", "baking powder": "cupcake muffin",
    "baking soda": "cupcake muffin", "baking": "cake-variant muffin", "vanilla": "cupcake", "yeast": "bread-slice",
    "bread": "bread-slice baguette", "crackers": "cookie", "croissant": "food-croissant", "coffee": "coffee coffee-maker",
    "tea": "tea kettle", "milk": "cow cup", "milk powder": "cow cup", "butter": "cheese",
    "oil": "bottle-tonic water", "olive oil": "bottle-tonic water", "vinegar": "bottle-tonic",
    "sauce": "bottle-tonic soy-sauce", "ketchup": "bottle-tonic", "syrup": "bottle-tonic", "honey": "beehive bee",
    "jam": "fruit-cherries food-apple", "carrots": "carrot", "apple": "food-apple", "apples": "food-apple",
    "lemon": "fruit-citrus", "lime": "fruit-citrus", "orange": "fruit-citrus", "grapes": "fruit-grapes",
    "raisins": "fruit-grapes", "melon": "fruit-watermelon", "pineapple": "fruit-pineapple",
    "cherries": "fruit-cherries", "pears": "fruit-pear", "fruit": "food-apple fruit-grapes fruit-cherries",
    "vegetables": "carrot leek corn", "veg": "carrot leek corn", "salad": "leaf bowl-mix",
    "mushrooms": "mushroom", "meat": "food-steak", "mince": "food-steak hamburger", "steak": "food-steak",
    "chicken": "food-drumstick", "turkey": "food-turkey", "fish": "fish", "sausages": "sausage",
    "soup": "pot-steam bowl", "stock": "pot-steam", "fries": "french-fries", "chips": "french-fries",
    "ice cream": "ice-cream ice-pop", "frozen": "snowflake fridge", "freezer": "snowflake fridge",
    "fridge": "fridge", "beer": "beer glass-mug-variant", "wine": "glass-wine bottle-wine",
    "drinks": "bottle-soda glass-cocktail", "soda": "bottle-soda", "water": "water cup-water",
    "dog food": "bone dog paw", "cat food": "cat fish paw", "pet food": "paw bone",
    # parts / DIY
    "nuts and bolts": "nut screw-machine-flat-top", "bolt": "screw-machine-flat-top screw-lag nut",
    "bolts": "screw-machine-flat-top screw-lag nut", "screw": "screw-flat-top screw-round-top screw-lag",
    "screws": "screw-flat-top screw-round-top screw-lag", "nails": "nail hammer",
    "wall plugs": "screw-round-top tools", "anchors": "screw-round-top tools", "drill": "tools screwdriver",
    "drill bits": "tools screwdriver", "tools": "tools toolbox", "spanner": "wrench", "chisel": "tools",
    "measuring": "tape-measure ruler", "magnets": "magnet", "cable": "power-plug usb", "cables": "power-plug usb",
    "usb": "usb-flash-drive usb", "plug": "power-plug", "power": "power-plug lightning-bolt",
    "electrical": "lightning-bolt power-plug", "lamp": "lightbulb", "bulbs": "lightbulb", "led": "led-on led-strip",
    "batteries": "battery", "resistors": "resistor", "capacitors": "chip", "diodes": "led-on",
    "electronics": "chip resistor", "sd card": "sd micro-sd", "memory": "memory sd", "needles": "needle",
    "thread": "needle", "sewing": "needle", "yarn": "sheep needle", "wool": "sheep needle",
    "buttons": "radiobox-marked", "scissors": "content-cut", "glue": "bottle-tonic", "tape": "paper-roll",
    "paint": "format-paint bucket palette", "brushes": "brush", "pens": "pen", "pencils": "pencil",
    "paper": "file paper-roll", "rubber bands": "circle", "hooks": "hook", "chain": "link", "lock": "lock",
    "keys": "key key-chain", "plants": "sprout flower", "garden": "watering-can shovel flower",
    "flowers": "flower flower-tulip", "cleaning": "spray-bottle bucket", "medicine": "pill medical-bag",
    "plasters": "bandage", "band-aids": "bandage", "first aid": "medical-bag bandage",
    "spare": "package-variant archive", "spares": "package-variant archive", "misc": "package-variant archive",
    "other": "package-variant archive",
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


# English words -> Icons8 names, for words that differ from the Icons8 name.
EN8 = {
    "salt": "salt-shaker sodium", "pepper": "spice", "spices": "spice", "herbs": "spice", "curry": "spice",
    "rice": "rice-bowl", "sugar": "sugar spoon-of-sugar sugar-cubes sugar-cube", "sugar cubes": "sugar-cubes sugar-cube",
    "icing sugar": "sugar spoon-of-sugar", "flour": "flour", "wheat": "flour", "cinnamon": "cinnamon-sticks cinnamon-roll",
    "chili": "chili-pepper", "cayenne": "chili-pepper", "oil": "olive-oil", "olive oil": "olive-oil",
    "pasta": "spaghetti", "macaroni": "spaghetti", "oats": "porridge", "oatmeal": "porridge", "muesli": "porridge",
    "coffee": "coffee-beans coffee-bean", "milk": "milk-bottle", "yoghurt": "yogurt", "eggs": "eggs sunny-side-up-eggs",
    "egg": "eggs sunny-side-up-eggs", "omelette": "omlette", "peanut butter": "peanuts", "nuts": "nut hazelnut brazil-nut",
    "mayo": "mayonnaise", "soy sauce": "soy sauce", "beans": "soy", "canned": "tin-can", "tins": "tin-can",
    "cans": "tin-can", "toast": "the-toast", "wraps": "wrap", "tortillas": "wrap", "crisps": "nachos",
    "jam": "jelly", "biscuits": "cookies cookie", "cookies": "cookies cookie", "chocolate": "chocolate-bar",
    "donut": "doughnut", "carrots": "carrot", "tomatoes": "tomato", "potatoes": "potato", "salad": "salad lettuce",
    "olives": "olive", "vegetables": "healthy-food vegetarian-food", "apple": "apple-fruit", "apples": "apple-fruit",
    "pears": "pear", "lemon": "citrus", "lime": "citrus", "juice": "orange-juice", "bananas": "banana",
    "strawberries": "strawberry", "raspberries": "raspberry", "cherries": "cherry", "raisins": "grapes",
    "fruit": "healthy-food", "mince": "meat", "lamb": "rack-of-lamb", "chicken": "poultry-leg",
    "fish": "whole-fish fish-fillet dressed-fish", "salmon": "fish-fillet", "prawns": "prawn", "shrimp": "prawn",
    "fries": "french-fries", "chips": "french-fries", "ice cream": "ice-cream-cone", "bbq": "barbecue",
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

    for lang, words, words8 in (("nl", NL, NL8), ("en", EN, EN8)):
        missing = sorted({n for v in words.values() for n in v.split() if n not in names and n + "-outline" not in names})
        if missing:
            print(f"Warning ({lang}), icons not found:", ", ".join(missing))
        i8 = {k: [f"i8-{n}" for n in v.split() if f"i8-{n}" in names] for k, v in words8.items()}
        if any(n.startswith("i8-") for n in names):
            missing8 = sorted({n for v in words8.values() for n in v.split() if f"i8-{n}" not in names})
            if missing8:
                print(f"Warning ({lang}), Icons8 icons not found:", ", ".join(missing8))
        found = {k: i8.get(k, []) + with_outline(words.get(k, ""), names) for k in {**words, **words8}}
        found = {k: v for k, v in found.items() if v}
        (OUT / f"words-{lang}.json").write_text(json.dumps(found, ensure_ascii=False))
        print(f"{len(found)} search words ({lang})")

    for fam in ("inter", "nunito"):
        for w in (500, 700, 800):
            src = nm / "@fontsource" / fam / "files" / f"{fam}-latin-{w}-normal.woff2"
            shutil.copy(src, OUT / "fonts" / src.name)
    n8 = sum(row[0].startswith("i8-") for row in index)
    print(f"{len(index)} icons ({n8} from Icons8)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "node_modules",
         Path(sys.argv[2]) if len(sys.argv) > 2 else None)
