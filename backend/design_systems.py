"""Design systems ("vibes") for generated sites.

Each vibe is a complete visual identity: palette, font pairing (Google Fonts),
corner radius, hero layout and card treatment. The planner picks one from the
site's type, niche and the words in the description ("luxury", "dark",
"playful", ...), so a specialty coffee shop, a sneaker store and an AI startup
look nothing alike.
"""

from typing import Dict

VIBES: Dict[str, dict] = {
    "warm-artisan": {
        "label": "Warm artisan (cafés, bakeries, roasteries)",
        "bg": "#FBF6EF", "surface": "#FFFFFF", "surface2": "#F3E9DC", "text": "#2B1D14", "muted": "#7A6656",
        "primary": "#8B5E34", "primaryText": "#FFFFFF", "accent": "#D9A066", "border": "#E8DCCB",
        "heading": "Playfair Display", "body": "Inter", "radius": "18px", "hero": "fullbleed", "card": "soft",
        "dark": False,
    },
    "fresh-vibrant": {
        "label": "Fresh & vibrant (food delivery, burgers, juice bars)",
        "bg": "#FFFDF8", "surface": "#FFFFFF", "surface2": "#FFF1E6", "text": "#1F2421", "muted": "#5F6B66",
        "primary": "#E4572E", "primaryText": "#FFFFFF", "accent": "#29A35A", "border": "#F1E4D8",
        "heading": "Poppins", "body": "Inter", "radius": "22px", "hero": "split", "card": "soft",
        "dark": False,
    },
    "elegant-dark": {
        "label": "Elegant dark (fine dining, luxury, jewellery, perfume)",
        "bg": "#0E0D0B", "surface": "#171512", "surface2": "#211E19", "text": "#F3EDE4", "muted": "#A89F92",
        "primary": "#C9A45C", "primaryText": "#14110C", "accent": "#E9D7B0", "border": "#2E2A23",
        "heading": "Cormorant Garamond", "body": "Inter", "radius": "4px", "hero": "fullbleed", "card": "outline",
        "dark": True,
    },
    "minimal-mono": {
        "label": "Minimal monochrome (fashion, studios, portfolios)",
        "bg": "#FAFAF9", "surface": "#FFFFFF", "surface2": "#F1F1EF", "text": "#111111", "muted": "#6B6B6B",
        "primary": "#111111", "primaryText": "#FFFFFF", "accent": "#C2410C", "border": "#E5E5E3",
        "heading": "Inter Tight", "body": "Inter", "radius": "6px", "hero": "split", "card": "outline",
        "dark": False,
    },
    "bold-street": {
        "label": "Bold street (sneakers, streetwear, gaming, music)",
        "bg": "#0B0B0C", "surface": "#151517", "surface2": "#1F1F22", "text": "#F5F5F5", "muted": "#A1A1AA",
        "primary": "#D7FF3A", "primaryText": "#0B0B0C", "accent": "#FF4D6D", "border": "#2A2A2E",
        "heading": "Space Grotesk", "body": "Inter", "radius": "14px", "hero": "split", "card": "glass",
        "dark": True,
    },
    "tech-gradient": {
        "label": "Tech gradient (SaaS, AI, developer tools)",
        "bg": "#0A0F1F", "surface": "#111831", "surface2": "#18213F", "text": "#E7EBF7", "muted": "#9AA4C4",
        "primary": "#6366F1", "primaryText": "#FFFFFF", "accent": "#22D3EE", "border": "#232C4D",
        "heading": "Plus Jakarta Sans", "body": "Inter", "radius": "16px", "hero": "centered", "card": "glass",
        "dark": True,
    },
    "clean-corporate": {
        "label": "Clean professional (consulting, clinics, agencies, finance)",
        "bg": "#F7F9FC", "surface": "#FFFFFF", "surface2": "#EEF3FA", "text": "#0F172A", "muted": "#55627A",
        "primary": "#2563EB", "primaryText": "#FFFFFF", "accent": "#0EA5E9", "border": "#E2E8F0",
        "heading": "Manrope", "body": "Inter", "radius": "14px", "hero": "split", "card": "soft",
        "dark": False,
    },
    "soft-pastel": {
        "label": "Soft pastel (beauty, salons, desserts, kids)",
        "bg": "#FFF7F9", "surface": "#FFFFFF", "surface2": "#FDEBF1", "text": "#3A2530", "muted": "#8A6E7B",
        "primary": "#E86A92", "primaryText": "#FFFFFF", "accent": "#7C83FD", "border": "#F6DCE5",
        "heading": "DM Serif Display", "body": "DM Sans", "radius": "24px", "hero": "split", "card": "soft",
        "dark": False,
    },
    "nature-calm": {
        "label": "Nature calm (wellness, yoga, organic, tea, travel, real estate)",
        "bg": "#F4F6F1", "surface": "#FFFFFF", "surface2": "#E7EDE3", "text": "#1E2B22", "muted": "#5E6E62",
        "primary": "#2F6B4F", "primaryText": "#FFFFFF", "accent": "#C8A96A", "border": "#DCE4D7",
        "heading": "Fraunces", "body": "Inter", "radius": "20px", "hero": "fullbleed", "card": "soft",
        "dark": False,
    },
    "energetic": {
        "label": "Energetic (gyms, sports, events)",
        "bg": "#0F1115", "surface": "#171A21", "surface2": "#20242D", "text": "#F4F4F5", "muted": "#A1A1AA",
        "primary": "#F97316", "primaryText": "#0F1115", "accent": "#FACC15", "border": "#2A2F3A",
        "heading": "Oswald", "body": "Inter", "radius": "10px", "hero": "fullbleed", "card": "outline",
        "dark": True,
    },
}

DEFAULT_VIBE = {
    "restaurant": "warm-artisan",
    "ecommerce": "minimal-mono",
    "saas": "tech-gradient",
    "business": "clean-corporate",
    "portfolio": "minimal-mono",
}

# niche -> vibe
NICHE_VIBE = {
    "coffee": "warm-artisan", "bakery": "warm-artisan", "tea": "nature-calm",
    "indian": "fresh-vibrant", "pizza": "fresh-vibrant", "burger": "fresh-vibrant", "healthy": "nature-calm",
    "finedining": "elegant-dark", "restaurant": "warm-artisan",
    "fashion": "minimal-mono", "sneakers": "bold-street", "electronics": "tech-gradient", "beauty": "soft-pastel",
    "furniture": "nature-calm", "jewellery": "elegant-dark", "store": "minimal-mono",
    "gym": "energetic", "salon": "soft-pastel", "clinic": "clean-corporate", "realestate": "nature-calm",
    "hotel": "nature-calm", "education": "clean-corporate", "agency": "minimal-mono", "consulting": "clean-corporate",
    "designer": "minimal-mono", "developer": "tech-gradient", "photographer": "elegant-dark",
}

# words in the description that override the niche default
KEYWORD_VIBE = [
    (("luxury", "premium", "elegant", "upscale", "fine dining", "gold"), "elegant-dark"),
    (("street", "bold", "edgy", "gaming", "neon", "urban"), "bold-street"),
    (("pastel", "cute", "playful", "kids", "girly", "soft"), "soft-pastel"),
    (("minimal", "monochrome", "clean and simple", "scandinavian"), "minimal-mono"),
    (("organic", "eco", "natural", "sustainable", "wellness", "calm"), "nature-calm"),
    (("futuristic", "ai-powered", "tech", "cyber"), "tech-gradient"),
    (("energetic", "sporty", "power", "intense"), "energetic"),
    (("warm", "cozy", "cosy", "rustic", "artisan", "handcrafted"), "warm-artisan"),
]


def choose_vibe(ptype: str, niche: str, text: str) -> str:
    low = (text or "").lower()
    for words, vibe in KEYWORD_VIBE:
        if any(w in low for w in words):
            return vibe
    return NICHE_VIBE.get(niche) or DEFAULT_VIBE.get(ptype, "clean-corporate")


def get(vibe: str) -> dict:
    return dict(VIBES.get(vibe) or VIBES["clean-corporate"])


def google_fonts_href(v: dict) -> str:
    fams = []
    for fam in (v["heading"], v["body"]):
        if fam not in fams:
            fams.append(fam)
    single_weight = {"DM Serif Display"}  # Google Fonts rejects weights a family does not have
    q = "&".join(
        f"family={f.replace(' ', '+')}" + ("" if f in single_weight else ":wght@400;500;600;700")
        for f in fams
    )
    return f"https://fonts.googleapis.com/css2?{q}&display=swap"


def vibe_menu_for_prompt() -> str:
    return "\n".join(f"- {k}: {v['label']}" for k, v in VIBES.items())
