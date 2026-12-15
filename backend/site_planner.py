"""Site planning: the step between the user's description and the code.

A *plan* is a JSON brief: site type, niche, vibe (design system), brand copy and
all the real content (menu items with prices, products with categories,
services, pricing tiers, projects, testimonials, contact details) plus an image
for everything. The plan comes from the LLM when one is available and from the
offline content packs below otherwise; both go through `finalize_plan`, which
fills gaps and resolves every image to a verified library photo.
"""

import json
import re
from typing import Dict, List, Optional

import design_systems as ds
import image_library as img

SITE_TYPES = {
    "auto": "Auto-detect from description",
    "restaurant": "Restaurant / Café / Bakery",
    "ecommerce": "Online Store",
    "saas": "SaaS / Startup / App",
    "business": "Business & Services",
    "portfolio": "Portfolio / Personal",
}

# old project types from the first version of the builder
LEGACY_TYPES = {
    "static": "auto", "landing": "auto", "ads": "auto", "custom": "auto", "fullstack": "auto",
    "apibased": "saas", "ai": "saas", "blog": "portfolio",
}

_TYPE_WORDS = {
    "restaurant": ("restaurant", "cafe", "café", "coffee", "bakery", "bistro", "pizza", "burger", "food",
                   "menu", "dine", "dining", "kitchen", "eatery", "roaster", "brew", "tea house", "dessert",
                   "biryani", "catering", "diner", "patisserie", "juice bar", "pub", "brewery"),
    "ecommerce": ("e-commerce", "ecommerce", "online store", "online shop", "webshop", "storefront", "sell ",
                  "selling", "products", "shopping cart", "checkout", "boutique", "clothing", "apparel",
                  "sneaker", "electronics", "gadgets", "merch", "marketplace", "cosmetics", "skincare brand"),
    "saas": ("saas", "startup", "software", "platform", "app ", "web app", "mobile app", "tool", "api",
             "subscription", "dashboard", "analytics", "ai-powered", "automation", "crm", "productivity"),
    "portfolio": ("portfolio", "personal website", "personal site", "resume", "cv", "my work", "freelance",
                  "photographer", "illustrator", "ui/ux designer", "web developer portfolio", "about me"),
    "business": ("agency", "clinic", "hospital", "dentist", "gym", "fitness", "salon", "spa", "real estate",
                 "realty", "hotel", "resort", "school", "academy", "coaching", "consulting", "law firm",
                 "services", "studio", "travel agency", "interior design", "wedding", "event"),
}

_NICHE_WORDS = [
    ("coffee", ("coffee", "espresso", "roaster", "roastery", "barista", "latte")),
    ("bakery", ("bakery", "patisserie", "cake", "cupcake", "pastry shop", "bread")),
    ("tea", ("tea house", "tea room", "chai")),
    ("indian", ("biryani", "indian", "curry", "tandoor", "dosa", "south indian", "north indian", "thali")),
    ("pizza", ("pizza", "italian", "pasta", "trattoria", "pizzeria")),
    ("burger", ("burger", "fast food", "fries", "food truck", "food delivery", "cloud kitchen")),
    ("healthy", ("salad", "healthy", "vegan", "bowl", "juice bar", "organic food")),
    ("finedining", ("fine dining", "tasting menu", "michelin", "chef's table")),
    ("sneakers", ("sneaker", "shoes", "footwear", "streetwear")),
    ("electronics", ("electronics", "gadget", "headphone", "laptop", "phone", "tech store", "camera")),
    ("beauty", ("cosmetic", "skincare", "makeup", "beauty products", "perfume", "fragrance")),
    ("furniture", ("furniture", "home decor", "interior store", "sofa")),
    ("jewellery", ("jewel", "jewellery", "jewelry", "watches")),
    ("fashion", ("fashion", "clothing", "apparel", "boutique", "wear", "saree", "ethnic")),
    ("gym", ("gym", "fitness", "crossfit", "personal trainer", "workout", "yoga")),
    ("salon", ("salon", "spa", "barber", "beauty parlour", "nail")),
    ("clinic", ("clinic", "hospital", "doctor", "dental", "dentist", "health care", "healthcare", "physio")),
    ("realestate", ("real estate", "realty", "property", "properties", "apartments", "villas")),
    ("hotel", ("hotel", "resort", "homestay", "travel", "tour", "trip")),
    ("education", ("school", "academy", "course", "coaching", "tuition", "learning", "university", "classes")),
    ("photographer", ("photographer", "photography")),
    ("developer", ("developer", "engineer", "programmer", "full stack", "full-stack")),
    ("designer", ("designer", "ui/ux", "illustrator", "artist", "creative")),
    ("agency", ("agency", "marketing", "branding", "studio")),
    ("consulting", ("consulting", "consultant", "law firm", "accounting", "finance", "advisory")),
]

_DEFAULT_NICHE = {"restaurant": "restaurant", "ecommerce": "store", "saas": "software",
                  "business": "consulting", "portfolio": "designer"}

# ------------------------------------------------------------------ helpers

def normalize_type(value: str) -> str:
    v = (value or "auto").strip().lower()
    v = LEGACY_TYPES.get(v, v)
    return v if v in SITE_TYPES else "auto"


def _score(text: str, words) -> int:
    return sum(text.count(w) for w in words)


def detect_type(text: str) -> str:
    low = f" {(text or '').lower()} "
    scores = {t: _score(low, w) for t, w in _TYPE_WORDS.items()}
    # "coffee shop" / "bake shop" are restaurants, not stores
    if scores["restaurant"] and not re.search(r"online (store|shop)|e-?commerce|sell(ing)? .*online", low):
        scores["restaurant"] += 2
    best = max(scores, key=scores.get)
    return best if scores[best] else "business"


def detect_niche(text: str, ptype: str) -> str:
    low = (text or "").lower()
    allowed = {
        "restaurant": {"coffee", "bakery", "tea", "indian", "pizza", "burger", "healthy", "finedining"},
        "ecommerce": {"sneakers", "electronics", "beauty", "furniture", "jewellery", "fashion", "bakery", "coffee"},
        "business": {"gym", "salon", "clinic", "realestate", "hotel", "education", "agency", "consulting"},
        "portfolio": {"photographer", "developer", "designer"},
        "saas": set(),
    }.get(ptype, set())
    best, best_score = None, 0
    for niche, words in _NICHE_WORDS:
        if niche not in allowed:
            continue
        sc = _score(low, words)
        if sc > best_score:
            best, best_score = niche, sc
    return best or _DEFAULT_NICHE.get(ptype, "consulting")


CURRENCIES = {"₹": 80, "$": 1, "€": 0.95, "£": 0.8, "AED ": 3.7}


def detect_currency(text: str) -> str:
    low = (text or "").lower()
    if re.search(r"₹|\binr\b|rupee|india|hyderabad|bangalore|bengaluru|mumbai|delhi|chennai|pune|kolkata|kochi|jaipur|telangana|kerala", low):
        return "₹"
    if re.search(r"€|\beur\b|euro|paris|berlin|madrid|rome|amsterdam", low):
        return "€"
    if re.search(r"£|\bgbp\b|pound|london|manchester|uk\b", low):
        return "£"
    if re.search(r"\baed\b|dubai|abu dhabi", low):
        return "AED "
    return "$"


def localize_price(usd: float, currency: str) -> float:
    rate = CURRENCIES.get(currency, 1)
    value = usd * rate
    if currency == "₹":
        return float(int(round(value / 10.0)) * 10)
    if value >= 100:
        return float(round(value))
    return round(value, 2) if currency == "$" and value < 20 else float(round(value))


def detect_location(text: str) -> Optional[str]:
    m = re.search(r"\b(?:in|at|based in|located in)\s+((?:[A-Z][\w'-]+)(?:,? (?:[A-Z][\w'-]+)){0,4})", text or "")
    if not m:
        return None
    loc = m.group(1).strip(" ,.")
    if len(loc) < 3 or loc.split()[0] in {"The", "A", "An", "Our", "My"}:
        return None
    return loc


def extract_categories(text: str) -> List[str]:
    """Pull an explicit list such as 'categories (Espresso, Pour-Over, Cold Brew, Pastries)'."""
    m = re.search(r"(?:categor(?:y|ies)|sections?|collections?|menu)[^()]{0,60}\(([^)]{3,200})\)", text or "", re.I)
    if not m:
        m = re.search(r"categor(?:y|ies)\s*(?:like|such as|:)\s*([^.;]{3,200})", text or "", re.I)
    if not m:
        return []
    parts = re.split(r",|\band\b|/|;", m.group(1))
    cats = [p.strip(" .'\"").strip() for p in parts]
    cats = [c[:28] for c in cats if 1 < len(c) <= 28]
    return cats[:8]


def _key(s: str) -> str:
    return re.sub(r"[^a-z]", "", (s or "").lower())


# ------------------------------------------------------------------ content packs
# items: (name, description, usd_price, category, image_query, badge)
PACKS: Dict[str, dict] = {
    "coffee": {
        "tagline": "Small-batch coffee, roasted with care",
        "items": [
            ("Single-Origin Espresso", "Bright, syrupy shot pulled from this week's estate lot.", 2.8, "Espresso", "espresso americano", "House favourite"),
            ("Flat White", "Velvety micro-foam over a double ristretto.", 3.6, "Espresso", "latte cappuccino", ""),
            ("Cortado", "Equal parts espresso and steamed milk, perfectly balanced.", 3.4, "Espresso", "espresso barista", ""),
            ("Cappuccino", "Classic foam, cocoa dusting optional.", 3.8, "Espresso", "latte people", ""),
            ("Estate V60", "Hand-poured single estate with notes of jaggery and citrus.", 4.6, "Pour-Over", "pourover brew", "Single origin"),
            ("Chemex for Two", "A slow, clean brew to share - ask for today's beans.", 6.2, "Pour-Over", "beans roast", ""),
            ("Classic Cold Brew", "Steeped 18 hours for a smooth, chocolatey finish.", 4.2, "Cold Brew", "coldbrew iced drink", "Bestseller"),
            ("Iced Vanilla Latte", "Cold brew, Madagascar vanilla and chilled milk.", 4.5, "Cold Brew", "iced latte", ""),
            ("Butter Croissant", "Laminated for three days, baked every morning.", 3.0, "Pastries", "croissant pastry", ""),
            ("Choc-Chunk Cookie", "Brown butter dough loaded with dark chocolate.", 2.2, "Pastries", "cookie dessert", ""),
            ("Fudge Cake Slice", "Rich chocolate layers with espresso ganache.", 4.4, "Pastries", "cake chocolate", ""),
            ("Fresh Beans 250g", "Take home our current roast, ground to order.", 9.5, "Retail", "beans roast", "New roast"),
        ],
        "about_q": "coffee cafe interior counter", "hero_q": "coffee latte art cups",
        "gallery_q": ["cafe interior", "coffee beans", "latte art", "pourover brew", "coffee espresso barista", "iced latte"],
    },
    "bakery": {
        "tagline": "Baked fresh every morning",
        "items": [
            ("Country Sourdough", "48-hour fermented loaf with a crackling crust.", 6.0, "Breads", "bread loaf", "Daily bake"),
            ("Butter Croissant", "Flaky, golden and properly buttery.", 3.2, "Pastries", "croissant", ""),
            ("Chocolate Drip Cake", "Celebration cake with silky ganache drip.", 32.0, "Cakes", "cake chocolate", "Order ahead"),
            ("Raspberry Cream Slice", "Light sponge, fresh berries and whipped cream.", 5.5, "Cakes", "raspberry cake", ""),
            ("Mint Cupcakes (6)", "Vanilla cupcakes with mint buttercream.", 14.0, "Cupcakes & Cookies", "cupcake mint", ""),
            ("Cocoa Cupcakes (6)", "Dark chocolate cupcakes, cream cheese frosting.", 15.0, "Cupcakes & Cookies", "cupcakes chocolate", ""),
            ("Choc-Chip Cookies (4)", "Chewy centres, crisp edges.", 6.0, "Cupcakes & Cookies", "cookie", "Bestseller"),
            ("Weekend Pancake Stack", "Buttermilk pancakes, syrup and berries.", 8.5, "Breakfast", "pancake", ""),
        ],
        "about_q": "bakery counter interior", "hero_q": "bakery bread loaf",
        "gallery_q": ["bakery counter", "croissant", "cupcake", "cake", "cookie", "bread"],
    },
    "indian": {
        "tagline": "Recipes passed down, flavours turned up",
        "items": [
            ("Punjabi Samosa", "Crisp pastry, spiced potato and peas, tamarind chutney.", 3.0, "Starters", "samosa snack", "Must try"),
            ("Paneer Tikka", "Charred cottage cheese marinated in hung curd and spices.", 6.5, "Starters", "grill platter", ""),
            ("Butter Chicken", "Tandoori chicken in a silky tomato-butter gravy.", 9.5, "Curries", "curry indian", "Bestseller"),
            ("Dal Makhani", "Black lentils slow-cooked overnight with cream.", 7.0, "Curries", "curry bowls", ""),
            ("Hyderabadi Veg Biryani", "Dum-cooked basmati with saffron and fried onions.", 8.5, "Biryani", "biryani rice", ""),
            ("Chicken Dum Biryani", "Layered, sealed and slow-cooked the Hyderabadi way.", 10.0, "Biryani", "biryani indian", "Chef's pick"),
            ("Garden Salad Bowl", "Fresh greens, sprouts and lemon-mint dressing.", 5.0, "Healthy", "salad bowl", ""),
            ("Gulab Jamun Cheesecake", "Our fusion favourite with rose syrup.", 4.5, "Desserts", "cake dessert", ""),
        ],
        "about_q": "restaurant interior dining", "hero_q": "indian curry",
        "gallery_q": ["restaurant interior", "indian curry", "biryani", "samosa", "dishes", "grill platter"],
    },
    "pizza": {
        "tagline": "Wood-fired, hand-stretched, shared",
        "items": [
            ("Margherita Classica", "San Marzano tomato, fior di latte, basil.", 11.0, "Pizza", "pizza italian", ""),
            ("Spicy Pepperoni", "Double pepperoni, chilli honey drizzle.", 13.5, "Pizza", "pepperoni pizza", "Bestseller"),
            ("Garden Pizza", "Roasted peppers, olives, onion and rocket.", 12.5, "Pizza", "loaded pizza", ""),
            ("Penne Pomodoro", "Slow tomato sauce, parmesan and basil.", 10.5, "Pasta", "pasta italian", ""),
            ("Meatball Pasta", "House meatballs in rich marinara.", 13.0, "Pasta", "meatballs", ""),
            ("Caesar Salad", "Crisp romaine, parmesan, garlic croutons.", 8.0, "Salads", "salad", ""),
            ("Berry Cream Cake", "Light sponge with raspberries and cream.", 6.0, "Desserts", "raspberry cake", ""),
        ],
        "about_q": "restaurant interior", "hero_q": "pizza loaded",
        "gallery_q": ["restaurant interior", "pizza", "pasta", "salad", "dishes", "restaurant outdoor"],
    },
    "burger": {
        "tagline": "Smash burgers, crispy fries, zero compromise",
        "items": [
            ("Classic Smash", "Double patty, American cheese, house sauce.", 8.5, "Burgers", "cheeseburger", "Bestseller"),
            ("Burger & Fries Combo", "Any burger with skin-on fries and a dip.", 11.0, "Combos", "burger fries", "Save 15%"),
            ("Double Trouble", "Two burgers, two drinks - built for sharing.", 18.0, "Combos", "two burgers drinks", ""),
            ("Grilled Chicken Plate", "Peri-peri chicken, slaw and garlic sauce.", 10.5, "Grill", "grilled chicken platter", ""),
            ("Power Poke Bowl", "Salmon, rice, edamame and sesame.", 11.5, "Bowls", "poke bowl seafood", ""),
            ("Buddha Bowl", "Roasted veg, hummus, quinoa and greens.", 9.5, "Bowls", "buddha bowl vegan", "Vegan"),
            ("Iced Coffee Shake", "Cold brew blended with vanilla ice cream.", 5.0, "Drinks", "iced coffee", ""),
        ],
        "about_q": "restaurant interior busy", "hero_q": "burger fries",
        "gallery_q": ["burger", "fries", "bowl", "grill", "restaurant interior", "iced coffee"],
    },
    "healthy": {
        "tagline": "Real food that loves you back",
        "items": [
            ("Rainbow Buddha Bowl", "Quinoa, roasted veg, hummus and seeds.", 10.0, "Bowls", "buddha bowl", "Vegan"),
            ("Salmon Poke", "Sushi rice, salmon, avocado, edamame.", 12.5, "Bowls", "poke bowl salmon", ""),
            ("Green Goddess Salad", "Crunchy greens with herby yoghurt dressing.", 9.0, "Salads", "fresh salad", ""),
            ("Pasta Primavera Salad", "Bow-tie pasta, cherry tomatoes, basil.", 8.5, "Salads", "pasta salad", ""),
            ("Avocado & Egg Toast", "Sourdough, smashed avocado, soft eggs.", 8.0, "Breakfast", "avocado toast breakfast", "Bestseller"),
            ("Berry Pancakes", "Oat pancakes with berries and maple.", 7.5, "Breakfast", "pancake", ""),
            ("Iced Oat Latte", "Cold brew with creamy oat milk.", 4.5, "Drinks", "iced latte", ""),
        ],
        "about_q": "cafe interior plants", "hero_q": "healthy salad bowl",
        "gallery_q": ["salad", "bowl", "breakfast", "cafe interior", "iced latte", "dishes"],
    },
    "finedining": {
        "tagline": "An evening, composed course by course",
        "items": [
            ("Garden Course", "Heirloom greens, smoked yoghurt, citrus.", 14.0, "Starters", "fresh salad", ""),
            ("Chef's Signature Plate", "Seasonal tasting plate from the pass.", 38.0, "Mains", "fine dining plated", "Signature"),
            ("Herb-Roasted Chicken", "Jus, charred greens, pomme purée.", 32.0, "Mains", "grilled chicken platter", ""),
            ("Braised Meatballs", "Slow-braised, with greens and gremolata.", 28.0, "Mains", "meatballs", ""),
            ("Chocolate Entremet", "Dark chocolate, espresso, gold leaf.", 16.0, "Desserts", "chocolate cake", ""),
            ("Berry Pavlova", "Raspberries, cream and crisp meringue.", 14.0, "Desserts", "raspberry cake", ""),
        ],
        "about_q": "restaurant interior dining modern", "hero_q": "fine dining plated",
        "gallery_q": ["fine dining", "restaurant interior", "dishes", "dessert", "restaurant modern", "plated"],
    },
    "restaurant": {
        "tagline": "Good food, warm company",
        "items": [
            ("House Salad", "Seasonal greens, toasted seeds, citrus dressing.", 8.0, "Starters", "fresh salad", ""),
            ("Avocado Toast", "Sourdough, avocado, soft egg and chilli.", 9.0, "Starters", "avocado toast", ""),
            ("Grilled Chicken Platter", "Herb chicken, roast veg and garlic sauce.", 16.0, "Mains", "grilled chicken platter", "Bestseller"),
            ("Wood-fired Pizza", "Tomato, mozzarella, basil.", 14.0, "Mains", "pizza", ""),
            ("Pasta of the Day", "Fresh pasta with seasonal sauce.", 13.0, "Mains", "pasta", ""),
            ("Chocolate Cake", "Rich, dark and generous.", 7.0, "Desserts", "chocolate cake", ""),
            ("Iced Latte", "Cold brew and milk over ice.", 4.5, "Drinks", "iced latte", ""),
        ],
        "about_q": "restaurant interior", "hero_q": "restaurant dishes",
        "gallery_q": ["restaurant interior", "dishes", "pizza", "salad", "dessert", "cafe outdoor"],
    },
    # ----- stores
    "fashion": {
        "tagline": "Everyday pieces, made to last",
        "items": [
            ("Knit Poncho Top", "Hand-finished open knit in natural cotton.", 48, "Women", "knit top", "New"),
            ("Neutral Edit Set", "Relaxed shirt and trousers in breathable linen.", 89, "Women", "clothing rack", ""),
            ("Sunset Streetwear Set", "Oversized hoodie and joggers in saffron.", 95, "Women", "streetwear yellow", "Trending"),
            ("Graphic Tee", "Heavyweight cotton with screen-printed art.", 29, "Men", "graphic tshirt", ""),
            ("Essential Black Tee", "The one you'll reach for every day.", 24, "Men", "black tshirt", "Bestseller"),
            ("Weekend Layers Bundle", "Denim, knit beanie and tee.", 72, "Men", "casual outfit", ""),
            ("Tan Leather Sneaker", "Full-grain leather, cushioned sole.", 120, "Shoes", "tan sneaker", ""),
            ("Teal Suede Derby", "Soft suede with a crepe sole.", 135, "Shoes", "teal shoe", ""),
            ("Classic Sunglasses", "Polarised lenses, acetate frame.", 59, "Accessories", "sunglasses", ""),
            ("Minimal Watch", "Sapphire glass, Italian leather strap.", 149, "Accessories", "white watch", ""),
            ("Everyday Backpack", "Water-resistant, laptop sleeve inside.", 79, "Accessories", "backpack", ""),
        ],
        "hero_q": "fashion shopping store people", "about_q": "fashion store interior",
    },
    "sneakers": {
        "tagline": "Drops you'll actually wear",
        "items": [
            ("Velocity Red Runner", "Featherweight knit upper, responsive foam.", 140, "Running", "red sneaker", "Hot drop"),
            ("Night Stride", "All-black runner with reflective details.", 130, "Running", "black running shoe", ""),
            ("Heritage Tan", "Premium leather court classic.", 120, "Lifestyle", "tan sneaker", "Bestseller"),
            ("Teal Suede Low", "Soft suede, gum sole.", 115, "Lifestyle", "teal shoe", ""),
            ("Peace Graphic Tee", "Heavyweight tee with bold print.", 35, "Streetwear", "graphic tshirt", ""),
            ("Sunset Fleece Set", "Oversized hoodie and joggers.", 110, "Streetwear", "streetwear yellow", "New"),
            ("Logo Tee - Black", "Boxy fit, embroidered logo.", 32, "Streetwear", "black tshirt", ""),
            ("Daypack 20L", "Fits a laptop and a spare pair.", 70, "Accessories", "backpack", ""),
            ("Shades", "Polarised lenses for the city.", 45, "Accessories", "sunglasses", ""),
        ],
        "hero_q": "red sneaker shoes", "about_q": "fashion store interior",
    },
    "electronics": {
        "tagline": "Tech that just works",
        "items": [
            ("Studio Wireless Headphones", "40-hour battery, adaptive noise cancelling.", 199, "Audio", "headphones", "Bestseller"),
            ("Boom Portable Speaker", "Waterproof, 360° sound, 20-hour play.", 99, "Audio", "bluetooth speaker", ""),
            ("Nova X Smartphone", "6.4\" OLED, triple camera, all-day battery.", 699, "Phones", "smartphone", "New"),
            ("Aero 14 Laptop", "Ultra-light, 18-hour battery, backlit keys.", 1099, "Laptops", "laptop glowing keyboard", ""),
            ("Pulse Smartwatch", "Health tracking, GPS and 7-day battery.", 249, "Wearables", "smartwatch", ""),
            ("Classic Analog Watch", "Minimal design with sapphire glass.", 149, "Wearables", "white watch", ""),
            ("Instant Camera", "Print memories in seconds.", 119, "Cameras", "instant camera", "Gift idea"),
        ],
        "hero_q": "laptop glowing", "about_q": "office interior",
    },
    "beauty": {
        "tagline": "Clean beauty for every day",
        "items": [
            ("Daily Glow Cleanser", "Gentle gel cleanser with niacinamide.", 22, "Skincare", "skincare tubes", "Bestseller"),
            ("Hydra Night Cream", "Ceramide-rich overnight repair.", 34, "Skincare", "skincare cosmetics", ""),
            ("Pro Brush Set", "Eight vegan brushes in a travel roll.", 45, "Makeup", "makeup brushes", ""),
            ("Soft Matte Lip Kit", "Three everyday shades.", 28, "Makeup", "cosmetics makeup", "New"),
            ("Noir Eau de Parfum", "Amber, vanilla and black pepper.", 89, "Fragrance", "perfume bottle", ""),
            ("Golden Hour Mist", "A light floral body mist.", 32, "Fragrance", "perfume fragrance", ""),
        ],
        "hero_q": "beauty cosmetics makeup", "about_q": "woman portrait",
    },
    "furniture": {
        "tagline": "Furniture for slow living",
        "items": [
            ("Velvet Three-Seater", "Deep seats in emerald velvet.", 1290, "Living", "green velvet sofa", "Bestseller"),
            ("Sunny Lounge Chair", "Mustard armchair with oak legs.", 420, "Living", "living room armchair", ""),
            ("Form Dining Chair", "Moulded shell, cushioned seat.", 149, "Chairs", "black modern chair", ""),
            ("Weekend Backpack", "For every getaway.", 79, "Decor", "backpack", ""),
            ("Analog Wall Clock", "Minimal face, silent sweep.", 69, "Decor", "white watch", ""),
        ],
        "hero_q": "living room interior furniture", "about_q": "furniture interior",
    },
    "jewellery": {
        "tagline": "Timeless pieces, ethically made",
        "items": [
            ("Classic Steel Watch", "Swiss movement, sapphire crystal.", 349, "Watches", "white watch", "Bestseller"),
            ("Smart Luxe Watch", "Health tracking in a polished case.", 429, "Watches", "smartwatch", ""),
            ("Noir Parfum", "Amber and oud.", 129, "Fragrance", "perfume bottle", ""),
            ("Aviator Sunglasses", "Gold-tone frame, polarised.", 189, "Accessories", "sunglasses", ""),
        ],
        "hero_q": "perfume luxury", "about_q": "store interior",
    },
    "store": {
        "tagline": "Everything you love, delivered",
        "items": [
            ("Wireless Headphones", "Noise cancelling, 40-hour battery.", 149, "Electronics", "headphones", "Bestseller"),
            ("Smartwatch", "Fitness and notifications on your wrist.", 199, "Electronics", "smartwatch", ""),
            ("Portable Speaker", "Big sound, small size.", 79, "Electronics", "bluetooth speaker", ""),
            ("Graphic Tee", "Soft cotton, bold print.", 25, "Fashion", "graphic tshirt", ""),
            ("Running Sneaker", "Light, fast, comfortable.", 110, "Fashion", "red sneaker", "New"),
            ("Sunglasses", "Polarised UV protection.", 45, "Fashion", "sunglasses", ""),
            ("Velvet Sofa", "Three-seater in emerald velvet.", 999, "Home", "green velvet sofa", ""),
            ("Skincare Duo", "Cleanser and moisturiser.", 39, "Beauty", "skincare", ""),
            ("Perfume", "Warm amber scent.", 69, "Beauty", "perfume", ""),
        ],
        "hero_q": "shopping store people", "about_q": "store interior",
    },
}

# business niches: services (name, description, usd_price or None, emoji) + listings shown as cards
BUSINESS = {
    "gym": {
        "tagline": "Stronger every session",
        "services": [("Personal Training", "1:1 coaching with a plan built around you.", 40, "🏋️"),
                     ("Group Classes", "HIIT, spin and strength - 40+ classes a week.", 15, "🔥"),
                     ("Yoga & Mobility", "Recover better and move freely.", 12, "🧘"),
                     ("Nutrition Coaching", "Simple habits, measurable results.", 30, "🥗")],
        "listings": [("Strength Floor", "Racks, platforms and free weights.", "gym equipment"),
                     ("Studio Classes", "High-energy group sessions.", "group workout"),
                     ("Yoga Deck", "Calm sessions at sunrise.", "yoga sunset")],
        "hero_q": "barbell deadlift gym", "about_q": "gym dumbbells", "pricing": True,
    },
    "salon": {
        "tagline": "Look good, feel better",
        "services": [("Cut & Style", "Consultation, wash, cut and blow-dry.", 35, "✂️"),
                     ("Glow Facial", "Deep cleanse and hydration treatment.", 55, "✨"),
                     ("Bridal Makeup", "Trial plus on-the-day artistry.", 180, "💄"),
                     ("Manicure & Pedicure", "Shape, buff and polish.", 30, "💅")],
        "listings": [("Skincare Rituals", "Products we love and use.", "skincare cosmetics"),
                     ("Makeup Studio", "Pro artistry for every occasion.", "makeup brushes"),
                     ("Signature Scents", "Finish with a spritz.", "perfume")],
        "hero_q": "woman portrait golden", "about_q": "cosmetics makeup",
    },
    "clinic": {
        "tagline": "Care that puts you first",
        "services": [("General Consultation", "Same-day appointments with our physicians.", 25, "🩺"),
                     ("Diagnostics & Lab", "Blood tests and screenings with fast results.", 40, "🔬"),
                     ("Preventive Health Check", "Full-body check-up packages.", 90, "❤️"),
                     ("Teleconsultation", "See a doctor from home.", 15, "📱")],
        "listings": [("Modern Facility", "Comfortable, accessible and spotless.", "hospital reception"),
                     ("Experienced Doctors", "Specialists across 12 departments.", "doctor medical"),
                     ("Advanced Diagnostics", "Accurate results you can trust.", "stethoscope")],
        "hero_q": "doctor medical", "about_q": "hospital reception",
    },
    "realestate": {
        "tagline": "Find the home that fits your life",
        "services": [("Buy a Home", "Curated listings and honest advice.", None, "🏡"),
                     ("Sell Your Property", "Pricing, staging and marketing.", None, "📈"),
                     ("Rentals", "Verified homes, flexible terms.", None, "🔑"),
                     ("Property Management", "We handle tenants and maintenance.", None, "🛠️")],
        "listings": [("Palm Villa · 4 BHK", "Private pool, landscaped garden.", "white house pool palms", 650000),
                     ("Skyline Modern · 3 BHK", "Floor-to-ceiling glass, smart home.", "modern house dusk", 520000),
                     ("Azure Retreat · 5 BHK", "Infinity pool and sea breeze.", "white villa pool", 890000),
                     ("Courtyard House · 4 BHK", "Light-filled spaces, quiet street.", "modern villa pool", 710000)],
        "hero_q": "modern house villa luxury", "about_q": "realestate house home",
    },
    "hotel": {
        "tagline": "Stay somewhere unforgettable",
        "services": [("Rooms & Suites", "Thoughtful comfort, beautiful views.", None, "🛏️"),
                     ("Spa & Wellness", "Massages, steam and yoga.", None, "🌿"),
                     ("Dining", "Farm-to-table restaurant and bar.", None, "🍽️"),
                     ("Experiences", "Guided tours and adventures.", None, "🧭")],
        "listings": [("Garden Room", "King bed, private balcony.", "hotel pool deck", 140),
                     ("Pool Villa", "Plunge pool and outdoor shower.", "tropical resort pool", 290),
                     ("Lake View Suite", "Panoramic views, separate lounge.", "boat alpine lake", 220)],
        "hero_q": "tropical resort pool", "about_q": "hotel resort",
    },
    "education": {
        "tagline": "Learn skills that open doors",
        "services": [("Live Classes", "Small cohorts with expert mentors.", None, "🎓"),
                     ("Self-paced Courses", "Learn on your schedule.", None, "📚"),
                     ("Career Support", "Portfolio reviews and mock interviews.", None, "💼"),
                     ("Certificates", "Show what you've achieved.", None, "🏅")],
        "listings": [("Full-Stack Web Development", "16 weeks · Live cohort", "laptop code", 499),
                     ("UI/UX Design", "10 weeks · Projects-first", "wireframe design", 399),
                     ("Data Analytics", "12 weeks · SQL, Python, dashboards", "analytics dashboard data", 449)],
        "hero_q": "classroom lecture", "about_q": "library books",
    },
    "agency": {
        "tagline": "We build brands people remember",
        "services": [("Brand Identity", "Strategy, naming, logo and visual systems.", None, "🎨"),
                     ("Web Design & Build", "Fast, beautiful, conversion-focused sites.", None, "💻"),
                     ("Growth Marketing", "Performance campaigns that pay back.", None, "📈"),
                     ("Content & Social", "Stories that travel.", None, "📣")],
        "listings": [("Rebrand for a fintech", "Identity · Web", "colour swatches branding"),
                     ("App launch campaign", "Social · Ads", "mobile app designs"),
                     ("E-commerce redesign", "UX · Development", "designer desk monitors")],
        "hero_q": "team brainstorming sticky notes", "about_q": "creative studio workspace",
    },
    "consulting": {
        "tagline": "Clear advice for confident decisions",
        "services": [("Strategy", "Market entry, growth plans and roadmaps.", None, "🧭"),
                     ("Finance & Tax", "Planning, compliance and reporting.", None, "📊"),
                     ("Operations", "Lean processes that scale.", None, "⚙️"),
                     ("Technology", "Digital transformation done right.", None, "💡")],
        "listings": [("Retail chain turnaround", "+32% margin in 18 months", "team meeting business"),
                     ("SaaS fundraising", "Series A readiness", "analytics dashboard"),
                     ("Manufacturing ops", "Lead time cut by 40%", "office business")],
        "hero_q": "colleagues high-fiving", "about_q": "office open-plan",
    },
}

PORTFOLIO = {
    "designer": {
        "role": "Product & Brand Designer",
        "skills": ["UI/UX Design", "Design Systems", "Branding", "Figma", "Prototyping", "User Research"],
        "projects": [("Fintech App Redesign", "UI/UX", "Onboarding flow that lifted activation 28%.", "mobile app designs"),
                     ("Coffee Brand Identity", "Branding", "Logo, packaging and colour system.", "colour swatches"),
                     ("Analytics Dashboard", "UI/UX", "Complex data made friendly.", "data dashboard charts"),
                     ("Illustration Series", "Illustration", "Editorial illustrations for a magazine.", "tablet drawing"),
                     ("Wireframe Toolkit", "UI/UX", "Open-source kit used by 4k designers.", "wireframe sketching"),
                     ("Studio Website", "Web", "Portfolio site for an architecture studio.", "designer desk monitors")],
    },
    "developer": {
        "role": "Full-Stack Developer",
        "skills": ["JavaScript", "React", "Python", "Flask", "SQL", "Cloud & DevOps"],
        "projects": [("Realtime Analytics Platform", "Web App", "Streams 2M events/day into live dashboards.", "analytics dashboard laptop"),
                     ("E-commerce API", "Backend", "Payments, inventory and search.", "laptop code"),
                     ("Team Chat App", "Web App", "WebSockets, presence and threads.", "team laptops"),
                     ("IoT Sensor Hub", "Hardware", "Edge firmware and cloud sync.", "circuit board"),
                     ("Design System", "Frontend", "40 accessible components.", "mobile app designs"),
                     ("Developer Blog", "Writing", "Articles read by 50k developers.", "laptop glowing dark")],
    },
    "photographer": {
        "role": "Photographer & Visual Storyteller",
        "skills": ["Portraits", "Travel", "Food", "Product", "Editing", "Film"],
        "projects": [("Faces of the City", "Portraits", "A year of street portraits.", "woman portrait golden"),
                     ("Alpine Lakes", "Travel", "Dolomites at first light.", "boat alpine lake"),
                     ("Café Stories", "Food", "Campaign for a specialty roaster.", "latte art cups"),
                     ("Desert Roads", "Travel", "Road trip across the canyon country.", "camper van desert"),
                     ("Studio Products", "Product", "Clean e-commerce imagery.", "instant camera"),
                     ("Coastal Light", "Travel", "Golden hour by the sea.", "beach sunset")],
    },
}

SAAS_FEATURES = [
    ("⚡", "Set up in minutes", "Connect your tools and import data with one click."),
    ("📊", "Real-time insights", "Live dashboards that update as your business moves."),
    ("🤖", "AI automation", "Let smart workflows handle the repetitive work."),
    ("🔒", "Enterprise-grade security", "SSO, audit logs and encryption at rest."),
    ("🤝", "Built for teams", "Comments, roles and shared workspaces."),
    ("🔌", "100+ integrations", "Slack, Google, Stripe, Notion and more."),
]

NAMES = {
    "₹": [("Ananya Rao", "Regular since 2021"), ("Karthik Reddy", "Software engineer"), ("Meera Iyer", "Food blogger"),
          ("Arjun Mehta", "Founder"), ("Sneha Kapoor", "Designer"), ("Rahul Varma", "Product manager")],
    "default": [("Emma Collins", "Regular customer"), ("Daniel Park", "Product designer"), ("Sofia Martins", "Founder"),
                ("James Carter", "Engineer"), ("Olivia Brown", "Marketing lead"), ("Lucas Weber", "Photographer")],
}
QUOTES = {
    "restaurant": ["Easily the best {thing} in town - and the team remembers your order.",
                   "Booked a table for my parents' anniversary and it was perfect from start to finish.",
                   "The vibe, the music, the food. We keep coming back every weekend."],
    "ecommerce": ["Delivery was quick and the quality is even better than the photos.",
                  "Smooth checkout, easy returns, and support actually replies. Rare!",
                  "I've ordered four times now - every piece has been a favourite."],
    "saas": ["We replaced three tools with {brand} and saved hours every week.",
             "Setup took ten minutes. The insights paid for the plan in the first month.",
             "The support team feels like part of our company."],
    "business": ["Professional, friendly and genuinely invested in the result.",
                 "Booking was effortless and the experience exceeded expectations.",
                 "I recommend {brand} to everyone who asks."],
    "portfolio": ["A rare mix of craft and clear communication. Delivered ahead of schedule.",
                  "Turned a messy brief into something our users love.",
                  "Thoughtful, fast and a pleasure to collaborate with."],
}

# ------------------------------------------------------------------ offline plan

def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower()) or "studio"


def offline_plan(name: str, description: str, ptype: str) -> dict:
    text = f"{name}. {description}"
    ptype = normalize_type(ptype)
    if ptype == "auto":
        ptype = detect_type(text)
    niche = detect_niche(text, ptype)
    currency = detect_currency(text)
    location = detect_location(description)
    vibe = ds.choose_vibe(ptype, niche, text)
    brand = (name or "").strip() or "Nova"
    plan: dict = {"type": ptype, "niche": niche, "vibe": vibe, "brand": brand, "currency": currency,
                  "location": location, "description": description}
    low = description.lower()
    india = currency == "₹"

    if ptype in ("restaurant", "ecommerce"):
        pack = PACKS.get(niche) or PACKS["restaurant" if ptype == "restaurant" else "store"]
        items = [
            {"name": n, "description": d, "price": localize_price(p, currency), "category": c,
             "image_query": q, "badge": b}
            for n, d, p, c, q, b in pack["items"]
        ]
        wanted = extract_categories(description)
        if wanted:
            items = _fit_categories(items, wanted, niche, currency)
        plan["items"] = items
        plan["categories"] = list(dict.fromkeys(i["category"] for i in items))
        plan["tagline"] = pack.get("tagline", "")
        plan["hero"] = {"image_query": pack.get("hero_q", niche)}
        plan["about"] = {"image_query": pack.get("about_q", niche)}
        plan["gallery"] = [{"image_query": q} for q in pack.get("gallery_q", [])]
    elif ptype == "business":
        b = BUSINESS.get(niche) or BUSINESS["consulting"]
        plan["tagline"] = b["tagline"]
        plan["services"] = [{"name": n, "description": d, "icon": e,
                             "price": localize_price(p, currency) if p else None}
                            for n, d, p, e in b["services"]]
        plan["listings"] = []
        for entry in b["listings"]:
            n, d, q = entry[:3]
            price = localize_price(entry[3], currency) if len(entry) > 3 else None
            plan["listings"].append({"name": n, "description": d, "image_query": q, "price": price})
        plan["hero"] = {"image_query": b["hero_q"]}
        plan["about"] = {"image_query": b["about_q"]}
        if b.get("pricing"):
            plan["pricing"] = _pricing(currency, ["Starter", "Pro", "Elite"], [29, 59, 99],
                                       period="month", noun="sessions")
    elif ptype == "saas":
        plan["tagline"] = "The smarter way to run your work"
        plan["features"] = [{"icon": i, "title": t, "description": d} for i, t, d in SAAS_FEATURES]
        plan["pricing"] = _pricing(currency, ["Starter", "Growth", "Scale"], [0, 29, 99], period="month")
        plan["hero"] = {"image_query": "analytics dashboard laptop"}
        plan["about"] = {"image_query": "team startup meeting"}
        plan["steps"] = [{"title": "Connect", "description": "Link your existing tools in a couple of clicks."},
                         {"title": "Automate", "description": "Turn on templates or build your own workflows."},
                         {"title": "Grow", "description": "Watch the dashboard and double down on what works."}]
    else:  # portfolio
        p = PORTFOLIO.get(niche) or PORTFOLIO["designer"]
        plan["role"] = p["role"]
        plan["tagline"] = p["role"]
        plan["skills"] = p["skills"]
        plan["projects"] = [{"title": t, "category": c, "description": d, "image_query": q}
                            for t, c, d, q in p["projects"]]
        plan["hero"] = {"image_query": "people portrait " + ("woman" if re.search(r"\b(she|her)\b", low) else "man")}
        plan["about"] = {"image_query": "workspace minimal"}
        plan["experience"] = [
            {"period": "2023 — Now", "title": f"Senior {p['role'].split(' & ')[0]}", "org": "Independent studio"},
            {"period": "2020 — 2023", "title": p["role"].split(" & ")[0], "org": "Growth-stage startup"},
            {"period": "2018 — 2020", "title": "Junior " + p["role"].split(" & ")[0].split()[-1], "org": "Digital agency"},
        ]

    # booking / ordering behaviour
    if ptype == "restaurant":
        extra = []
        if re.search(r"workshop|tasting|class|masterclass|event", low):
            m = re.search(r"((?:[\w-]+ ){0,2}(?:workshop|masterclass|class|tasting session|event))", description, re.I)
            label = m.group(1).strip() if m else "Tasting Workshop"
            label = re.sub(r"^(and|a|an|the|our|with|plus)\s+", "", label, flags=re.I)
            extra.append(" ".join(w if w.isupper() else w[:1].upper() + w[1:] for w in label.split()))
        plan["booking"] = {"kind": "reservation", "title": "Reserve a table", "options": ["Table reservation"] + extra}
    elif ptype == "business":
        plan["booking"] = {"kind": "booking", "title": "Book an appointment",
                           "options": [s["name"] for s in plan.get("services", [])]}
    plan.setdefault("hero", {})
    plan["hero"].setdefault("subtitle", _subtitle(ptype, niche, location, brand))
    plan.setdefault("about", {})
    plan["about"].setdefault("text", _about_text(ptype, niche, location, brand, description))
    plan["stats"] = _stats(ptype, niche)
    plan["faq"] = _faq(ptype, brand)
    names = NAMES["₹" if india else "default"]
    quotes = QUOTES[ptype]
    thing = {"coffee": "coffee", "bakery": "croissants", "pizza": "pizza", "burger": "burgers",
             "indian": "biryani"}.get(niche, "food")
    plan["testimonials"] = [{"name": names[i][0], "role": names[i][1],
                             "quote": quotes[i].format(brand=brand, thing=thing), "rating": 5} for i in range(3)]
    plan["contact"] = {
        "address": location or ("Road No. 36, Jubilee Hills, Hyderabad" if india else "214 Market Street, San Francisco"),
        "phone": "+91 98765 43210" if india else "+1 (555) 014-2290",
        "email": f"hello@{_slug(brand)}.com",
        "hours": ["Mon–Fri · 7:30 am – 10 pm", "Sat–Sun · 8 am – 11 pm"] if ptype == "restaurant"
        else ["Mon–Sat · 9 am – 7 pm", "Sunday · Closed"],
    }
    return plan


SUBTITLES = {
    "coffee": "Specialty coffee roasted in small batches, fresh pastries and a warm corner{loc} to slow down in.",
    "bakery": "Sourdough, pastries and celebration cakes baked from scratch every single morning{loc}.",
    "tea": "Rare leaves, slow brews and quiet afternoons{loc}.",
    "indian": "Slow-cooked curries, dum biryani and street-food favourites made the way they were meant to be{loc}.",
    "pizza": "Wood-fired pizza, fresh pasta and long tables made for sharing{loc}.",
    "burger": "Smashed-to-order burgers, crispy fries and bowls that actually fill you up{loc}.",
    "healthy": "Colourful bowls, fresh salads and all-day breakfast that keeps you going{loc}.",
    "finedining": "A seasonal tasting menu, an intimate room and service that anticipates everything{loc}.",
    "restaurant": "Seasonal plates, friendly faces and a table waiting for you{loc}.",
    "store": "Hand-picked products, honest prices and delivery to your door in days.",
    "fashion": "Thoughtfully made essentials and seasonal edits - designed to be worn on repeat.",
    "sneakers": "Limited drops, everyday classics and streetwear essentials, shipped fast.",
    "electronics": "The latest gadgets with honest reviews, fast delivery and a warranty you can count on.",
    "beauty": "Clean, effective skincare and makeup made for real routines.",
    "furniture": "Considered furniture and decor for homes that feel like you.",
    "jewellery": "Timeless watches and accessories, crafted to be handed down.",
    "gym": "Coaches who care, equipment that delivers and a community that keeps you showing up{loc}.",
    "salon": "Cuts, colour, skin and nails by stylists who listen{loc}.",
    "clinic": "Experienced doctors, modern diagnostics and same-day appointments{loc}.",
    "realestate": "Handpicked homes, honest advice and a smooth move from first visit to keys{loc}.",
    "hotel": "Thoughtful rooms, slow mornings and experiences you'll talk about for years{loc}.",
    "education": "Live mentors, hands-on projects and career support that gets you hired.",
    "agency": "Strategy, design and growth for brands that want to be remembered.",
    "consulting": "Practical advice from people who have done it before{loc}.",
}


def _subtitle(ptype, niche, location, brand):
    loc = f" in {location}" if location else ""
    if niche in SUBTITLES:
        return SUBTITLES[niche].format(loc=loc)
    return {
        "saas": f"{brand} brings your data, workflows and team together so you can ship faster with less busywork.",
        "business": f"Trusted experts{loc}, easy online booking and service that puts you first.",
        "portfolio": "I design and build thoughtful digital products that people genuinely enjoy using.",
    }.get(ptype, f"Welcome to {brand}.")


def _about_text(ptype, niche, location, brand, description):
    # Turn "a story section about sourcing beans from Chikmagalur" into real copy.
    m = re.search(r"\b(?:story|about us|history)\b[^.]{0,40}?\babout\s+([^.,;]{8,90})", description or "", re.I)
    topic = m.group(1).strip() if m else ""
    lead = ""
    if topic:
        topic = re.sub(r"^(our|the|their|its)\s+", "", topic, flags=re.I)
        lead = f"Our story is about {topic}. "
    loc = f" in {location}" if location else ""
    return lead + {
        "restaurant": f"{brand} started as a small dream{loc}: honest ingredients, recipes we believe in and a room "
                      f"where everyone feels like a regular. Everything is made in-house, in small batches, every day.",
        "ecommerce": f"{brand} works directly with makers we trust, so every product is checked for quality before it "
                     f"ships - and priced fairly because there's no middleman.",
        "saas": f"{brand} was built by a team who lived the problem. We obsess over speed, reliability and the small "
                f"details that make software a pleasure to use.",
        "business": f"For over a decade {brand} has helped clients{loc} with care, transparency and results "
                    f"you can measure.",
        "portfolio": "I've spent years turning complex problems into simple, beautiful experiences for startups and "
                     "global brands alike.",
    }.get(ptype, "")


def _fit_categories(items: List[dict], wanted: List[str], niche: str, currency: str) -> List[dict]:
    """Re-map pack items onto the categories the user asked for."""
    out = []
    for cat in wanted:
        k = _key(cat)
        matched = [i for i in items if _key(i["category"]) == k or k in _key(i["category"]) or _key(i["category"]) in k]
        if not matched:
            matched = [i for i in items if k[:5] and k[:5] in _key(i["name"] + i["description"])]
        if matched:
            for i in matched:
                out.append({**i, "category": cat})
        else:
            q = f"{cat} {niche}"
            out.append({"name": f"Signature {cat}", "description": f"Our most-loved {cat.lower()}, made fresh daily.",
                        "price": localize_price(6, currency), "category": cat, "image_query": q, "badge": ""})
            out.append({"name": f"{cat} Special", "description": f"A seasonal {cat.lower()} worth the trip.",
                        "price": localize_price(8, currency), "category": cat, "image_query": q, "badge": ""})
    return out or items


def _pricing(currency, names, usd, period="month", noun="projects"):
    tiers = []
    perks = [["Up to 3 " + noun, "Core features", "Email support"],
             ["Unlimited " + noun, "Advanced analytics", "Priority support", "Team workspaces"],
             ["Everything in Growth", "SSO & audit logs", "Dedicated manager", "Custom integrations"]]
    for i, (n, p) in enumerate(zip(names, usd)):
        tiers.append({"name": n, "price": localize_price(p, currency) if p else 0, "period": period,
                      "features": perks[i], "highlight": i == 1})
    return tiers


def _stats(ptype, niche):
    return {
        "restaurant": [{"value": "12k+", "label": "Happy guests"}, {"value": "4.9★", "label": "Average rating"},
                       {"value": "18", "label": "Signature recipes"}, {"value": "6 yrs", "label": "Serving the city"}],
        "ecommerce": [{"value": "50k+", "label": "Orders shipped"}, {"value": "4.8★", "label": "Customer rating"},
                      {"value": "48h", "label": "Average delivery"}, {"value": "30 days", "label": "Easy returns"}],
        "saas": [{"value": "10k+", "label": "Teams onboard"}, {"value": "99.99%", "label": "Uptime"},
                 {"value": "6 hrs", "label": "Saved per week"}, {"value": "4.9★", "label": "G2 rating"}],
        "business": [{"value": "15+", "label": "Years of experience"}, {"value": "3,200+", "label": "Clients served"},
                     {"value": "98%", "label": "Would recommend"}, {"value": "24/7", "label": "Support"}],
        "portfolio": [{"value": "8+", "label": "Years experience"}, {"value": "60+", "label": "Projects shipped"},
                      {"value": "25", "label": "Happy clients"}, {"value": "6", "label": "Awards"}],
    }[ptype]


def _faq(ptype, brand):
    data = {
        "restaurant": [("Do you take walk-ins?", "Yes! Reservations are recommended for weekends and groups of 6+."),
                       ("Do you have vegan options?", "Plenty - look for the vegan tag on the menu or ask our team."),
                       ("Do you deliver?", "Order online for pickup, or through our delivery partners within 5 km.")],
        "ecommerce": [("How long does shipping take?", "Most orders arrive in 2-4 business days. Free over the threshold."),
                      ("What is your return policy?", "30-day hassle-free returns on unused items."),
                      ("Which payment methods do you accept?", "Cards, UPI, wallets and cash on delivery.")],
        "saas": [("Is there a free plan?", "Yes - the Starter plan is free forever for small teams."),
                 ("Can I cancel anytime?", "Absolutely. No contracts, cancel from your settings."),
                 ("Is my data secure?", "Data is encrypted in transit and at rest, with SSO on paid plans.")],
        "business": [("How do I book?", "Use the booking form below - we confirm within a few hours."),
                     ("Can I reschedule?", "Yes, up to 24 hours before your appointment at no cost."),
                     ("Where are you located?", "See the contact section for our address and opening hours.")],
        "portfolio": [("Are you available for freelance work?", "Yes - I take on a few select projects each quarter."),
                      ("What is your process?", "Discovery, concepts, iteration and a polished hand-off."),
                      ("How do we start?", "Send a message with your goals and timeline.")],
    }[ptype]
    return [{"q": q, "a": a} for q, a in data]


# ------------------------------------------------------------------ AI plan

PLAN_SYSTEM = (
    "You are a principal product architect, UI/UX designer and copywriter. Before any code is written you "
    "silently analyse a website request, classify its archetype, infer the unstated needs and essential user "
    "flows of that domain, and design the information architecture, design system and every word of copy. "
    "You reply with one JSON object only - no markdown, no commentary."
)


def build_plan_prompt(name: str, description: str, ptype: str, base: dict) -> str:
    ptype_txt = ptype if ptype != "auto" else "auto - decide it yourself"
    return f"""Analyse this website request and produce the complete site brief.

PROJECT NAME: {name}
REQUESTED SITE TYPE: {ptype_txt}
CLIENT DESCRIPTION:
{description}

Think through, on your own: who the visitors are, what they must be able to do (the flows), which sections
the site needs and in what order, what visual identity fits the brand's vibe, and what real content would
make this feel launch-ready. Then return ONE JSON object:
{{
  "type": "restaurant | ecommerce | saas | business | portfolio  (closest archetype; business covers local services, clinics, gyms, hotels, real estate, education, agencies)",
  "archetype": "precise archetype in your words, e.g. 'specialty coffee roastery with dine-in, pickup ordering and workshops'",
  "niche": "one word",
  "audience": "who the visitors are and what they care about",
  "flows": ["essential user flow 1 (e.g. browse menu -> add to order -> checkout for pickup)", "..."],
  "sections": [{{"id": "kebab-id", "purpose": "what this section does and which interactions it has"}}],
  "design": {{
    "mood": "3-6 words describing the vibe",
    "palette": {{"bg": "#hex", "surface": "#hex", "surface2": "#hex", "text": "#hex", "muted": "#hex", "primary": "#hex", "primaryText": "#hex", "accent": "#hex", "border": "#hex"}},
    "heading_font": "a Google Font family", "body_font": "a Google Font family",
    "radius": "e.g. 16px", "dark": false,
    "hero_layout": "fullbleed | split | centered",
    "notes": "distinctive visual ideas for THIS brand (textures, shapes, motion, layout rhythm)"
  }},
  "brand": "brand name", "tagline": "...", "currency": "₹ / $ / € / £",
  "location": "city/area if known",
  "hero": {{"eyebrow": "...", "title": "6-10 word headline", "subtitle": "1-2 sentences", "cta": "...", "image_query": "2-4 words"}},
  "about": {{"title": "...", "text": "2-3 specific sentences", "highlights": ["..."], "image_query": "..."}},
  "categories": ["..."],
  "items": [{{"name": "...", "description": "...", "price": 0, "category": "...", "badge": "", "image_query": "..."}}],
  "services": [{{"name": "...", "description": "...", "price": null, "icon": "emoji"}}],
  "listings": [{{"name": "...", "description": "...", "price": null, "image_query": "..."}}],
  "features": [{{"icon": "emoji", "title": "...", "description": "..."}}],
  "steps": [{{"title": "...", "description": "..."}}],
  "pricing": [{{"name": "...", "price": 0, "period": "month", "features": ["..."], "highlight": false}}],
  "role": "...", "skills": ["..."],
  "projects": [{{"title": "...", "category": "...", "description": "...", "image_query": "..."}}],
  "experience": [{{"period": "...", "title": "...", "org": "..."}}],
  "gallery": [{{"image_query": "..."}}],
  "stats": [{{"value": "...", "label": "..."}}],
  "testimonials": [{{"name": "...", "role": "...", "quote": "...", "rating": 5}}],
  "faq": [{{"q": "...", "a": "..."}}],
  "booking": {{"kind": "reservation | booking | quote", "title": "...", "options": ["..."]}},
  "contact": {{"address": "...", "phone": "...", "email": "...", "hours": ["..."]}},
  "summary": ["3 short bullets: the archetype & architecture, the design system, the key interactions"]
}}
Include only the content keys that this site really needs, but always include type, archetype, flows,
sections, design, brand, hero, contact and summary.

CONTENT RULES:
- Use the client's exact names, categories, places, prices/currency and requests. Never drop something they asked for.
- Realistic, specific, human-sounding copy. No lorem ipsum, no "your text here", no placeholders.
- Shops: 9-14 products over 3-5 categories. Food places: 8-14 menu items over the categories. Services: 4-6.
- Every image_query must describe a real photo in plain words, e.g. latte art, espresso, croissant, chocolate cake,
  burger and fries, pizza, biryani, curry, salad bowl, cafe interior, restaurant interior, red sneaker, headphones,
  smartwatch, laptop, t-shirt, sofa, perfume, skincare, makeup brushes, makeup artist, salon interior, hair stylist,
  manicure, spa massage, desk setup, desk lamp, office chair, keyboard, computer mouse, monitor, laptop stand,
  headphones, gym dumbbells, yoga, villa with pool,
  hotel resort, classroom, doctor, team meeting, office, analytics dashboard, code on laptop, woman portrait, man portrait.
- Colours must have accessible contrast (body text vs background at least 4.5:1).

A rough automatic guess you may ignore: type={base['type']}, niche={base['niche']}, currency={base['currency']}.
"""


def parse_plan_json(text: str) -> Optional[dict]:
    if not text:
        return None
    t = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", t, re.S)
    if fence:
        t = fence.group(1)
    start, end = t.find("{"), t.rfind("}")
    if start == -1 or end <= start:
        return None
    raw = t[start:end + 1]
    for candidate in (raw, re.sub(r",\s*([}\]])", r"\1", raw)):
        try:
            data = json.loads(candidate)
            return data if isinstance(data, dict) else None
        except ValueError:
            continue
    return None


def merge_plan(base: dict, ai: Optional[dict]) -> dict:
    """The AI's brief drives the site. The offline guess only supplies essentials the AI left out
    (brand, currency, contact details), never content or layout."""
    if not ai:
        return base
    plan = {k: base[k] for k in ("brand", "currency", "location", "description", "niche") if base.get(k)}
    plan["type"] = normalize_type(str(ai.get("type") or "")) if normalize_type(str(ai.get("type") or "")) != "auto" \
        else base["type"]
    for key, val in ai.items():
        if val in (None, "", [], {}) or key == "type":
            continue
        plan[key] = val
    contact = dict(base.get("contact") or {})
    contact.update({k: v for k, v in (ai.get("contact") or {}).items() if v})
    plan["contact"] = contact
    if plan.get("vibe") not in ds.VIBES:
        plan["vibe"] = ds.choose_vibe(plan["type"], str(plan.get("niche") or ""),
                                      f"{base.get('description', '')} {(ai.get('design') or {}).get('mood', '')}")
    return plan


# ------------------------------------------------------------------ finalize

def _num(v) -> Optional[float]:
    try:
        if v is None or v == "":
            return None
        return float(str(v).replace(",", "").replace("₹", "").replace("$", "").strip())
    except ValueError:
        return None


def finalize_plan(plan: dict) -> dict:
    """Normalise shapes, cap list sizes and attach a verified photo to everything."""
    p = dict(plan)
    p["type"] = normalize_type(p.get("type") or "business")
    if p["type"] == "auto":
        p["type"] = "business"
    if p.get("vibe") not in ds.VIBES:
        p["vibe"] = ds.choose_vibe(p["type"], p.get("niche", ""), p.get("description", ""))
    p["currency"] = str(p.get("currency") or "$")[:4]
    niche = str(p.get("niche") or "")
    used: set = set()

    def photo(query: str, fallback: str) -> dict:
        return img.pick(f"{query} {niche}" if query else niche, used, fallback=fallback)

    # when nothing matches a product, stay in the store's own niche (never a random cafe or office photo)
    fallback = niche + " " + {"restaurant": "food", "ecommerce": "accessories", "saas": "saas dashboard",
                              "business": "office team", "portfolio": "design"}.get(p["type"], "office")
    items = []
    for it in (p.get("items") or [])[:16]:
        if not isinstance(it, dict) or not it.get("name"):
            continue
        it = dict(it)
        it["price"] = _num(it.get("price")) or 0.0
        it["category"] = str(it.get("category") or "Featured")[:30]
        name_q = it.get('image_query') or it['name']
        it["image"] = img.pick(f"{name_q} {name_q} {it['category']}",  # the product itself counts double
                               used if len(used) < 60 else set(), fallback=fallback)
        items.append(it)
    p["items"] = items
    cats = [c for c in (p.get("categories") or []) if isinstance(c, str)]
    present = list(dict.fromkeys(i["category"] for i in items))
    p["categories"] = [c for c in cats if c in present] + [c for c in present if c not in cats]

    hero = dict(p.get("hero") or {})
    hero["image"] = photo(hero.get("image_query") or niche, fallback)
    p["hero"] = hero
    about = dict(p.get("about") or {})
    about["image"] = photo(about.get("image_query") or f"{niche} interior", fallback)
    p["about"] = about

    for key in ("listings", "projects"):
        out = []
        for it in (p.get(key) or [])[:8]:
            if not isinstance(it, dict):
                continue
            it = dict(it)
            it["image"] = img.pick(f"{it.get('image_query') or it.get('name') or it.get('title')}", used, fallback=fallback)
            if "price" in it:
                it["price"] = _num(it.get("price"))
            out.append(it)
        p[key] = out
    p["gallery"] = [photo((g or {}).get("image_query", ""), fallback) for g in (p.get("gallery") or [])[:6]
                    if isinstance(g, dict)]
    people_used: set = set()
    tests = []
    for t in (p.get("testimonials") or [])[:3]:
        if isinstance(t, dict) and t.get("quote"):
            t = dict(t)
            t["avatar"] = img.pick("portrait avatar", people_used, fallback="people")
            tests.append(t)
    p["testimonials"] = tests
    for s in p.get("services") or []:
        if isinstance(s, dict):
            s["price"] = _num(s.get("price"))
    for tier in p.get("pricing") or []:
        if isinstance(tier, dict):
            tier["price"] = _num(tier.get("price")) or 0
            tier["features"] = [str(f) for f in (tier.get("features") or [])][:6]
    # any other block with an image_query (AI-designed sections) gets a verified photo too
    def walk(node):
        if isinstance(node, dict):
            if node.get("image_query") and not node.get("image"):
                node["image"] = img.pick(str(node["image_query"]), used, fallback=fallback)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    for key, val in list(p.items()):
        if key not in ("hero", "about", "items", "listings", "projects", "gallery", "testimonials"):
            walk(val)
    p["design_tokens"] = design_tokens(p)
    if p["type"] == "portfolio" and not p.get("avatar"):
        p["avatar"] = hero["image"]
    p.setdefault("tagline", "")
    p.setdefault("stats", _stats(p["type"], niche))
    p.setdefault("faq", _faq(p["type"], p.get("brand", "")))
    return p


_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def design_tokens(p: dict) -> dict:
    """The AI's own design system when it gave a valid one, otherwise the closest vibe."""
    v = ds.get(p.get("vibe"))
    d = p.get("design") if isinstance(p.get("design"), dict) else {}
    pal = d.get("palette") if isinstance(d.get("palette"), dict) else {}
    for k in ("bg", "surface", "surface2", "text", "muted", "primary", "primaryText", "accent", "border"):
        if isinstance(pal.get(k), str) and _HEX.match(pal[k].strip()):
            v[k] = pal[k].strip()
    for src, dst in (("heading_font", "heading"), ("body_font", "body")):
        f = d.get(src)
        if isinstance(f, str) and re.match(r"^[A-Za-z0-9 ]{2,40}$", f.strip()):
            v[dst] = f.strip()
    if isinstance(d.get("radius"), str) and re.match(r"^\d{1,2}px$", d["radius"].strip()):
        v["radius"] = d["radius"].strip()
    if d.get("hero_layout") in ("fullbleed", "split", "centered"):
        v["hero"] = d["hero_layout"]
    if isinstance(d.get("dark"), bool):
        v["dark"] = d["dark"]
    v["fonts_href"] = ds.google_fonts_href(v)
    return v


def plan_site(name: str, description: str, ptype: str, engine=None, log: Optional[list] = None) -> dict:
    """Offline plan, improved by the LLM when one is configured."""
    log = log if log is not None else []
    base = offline_plan(name, description, ptype)
    ai = None
    if engine is not None and getattr(engine, "configured", False):
        try:
            raw = engine.generate(build_plan_prompt(name, description, normalize_type(ptype), base), PLAN_SYSTEM, 0.6)
            ai = parse_plan_json(raw)
            log.append("AI content plan " + ("received" if ai else "was not valid JSON; using built-in content"))
        except Exception as exc:  # AIUnavailableError or anything unexpected
            log.append(f"AI planning unavailable ({str(exc)[:160]}); using built-in content")
            plan = finalize_plan(base)
            plan["_ai_error"] = str(exc)
            return plan
    plan = finalize_plan(merge_plan(base, ai))
    plan["_ai"] = bool(ai)
    log.append(f"Plan: type={plan['type']}, niche={plan.get('niche')}, vibe={plan['vibe']}, "
               f"items={len(plan.get('items') or [])}")
    return plan
