"""Requirement acquisition, input pre-processing and prompt construction.

Implements report sections 3.2.1 (Requirement Acquisition), 3.2.2 (Prompt
Construction) and the refinement prompt used by 3.2.7 (Iterative Refinement).
"""

import re
from dataclasses import dataclass, field, asdict
from typing import List

import json

from backend_generator import FRONTEND_ONLY_TYPES, api_contract, resolve_features
from site_planner import SITE_TYPES, normalize_type

PROJECT_TYPES = set(SITE_TYPES)  # auto, restaurant, ecommerce, saas, business, portfolio

MAX_DESCRIPTION = 4000

# Keyword-based feature inference from the free-text description.
_FEATURE_KEYWORDS = {
    "Authentication": ("login", "log in", "sign up", "signup", "register", "authentication", "user account"),
    "Contact Form": ("contact form", "contact us", "enquiry", "inquiry", "get in touch"),
    "File Upload": ("upload", "attachment"),
    "Admin Dashboard": ("admin", "dashboard", "manage inventory", "back office"),
    "Database": (
        "DATABASE (user ticked it): the backend database is ALREADY SEEDED with the brief's catalogue - each row has "
        "{id, title, description, category, price, status, image} where image is the photo URL. On load render the "
        "catalogue from GET /api/items (title -> name, image -> photo); keep the same catalogue as a JS array only as a "
        "fallback when the API is unreachable or returns nothing. Re-fetch after the admin adds/edits/deletes items."),
    "Admin Dashboard": ("admin", "dashboard", "manage inventory", "back office"),
    "Database": ("database", "store data", "crud", "inventory", "records", "save data", "persist"),
}


@dataclass
class Requirements:
    project_name: str
    safe_name: str
    project_type: str
    description: str
    tech_stack: List[str] = field(default_factory=list)
    backend_framework: str = "Flask"
    features: List[str] = field(default_factory=list)
    requested_features: List[str] = field(default_factory=list)
    mode: str = "ai"  # "ai": the AI analyses, plans, writes and reviews the code; "studio": instant offline build

    def to_dict(self):
        return asdict(self)


def safe_project_name(name: str) -> str:
    """Filesystem- and URL-safe project folder name."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", (name or "").strip()).strip("-_")
    return cleaned[:60] or "Website"


def infer_features(description: str) -> List[str]:
    text = (description or "").lower()
    return [feat for feat, words in _FEATURE_KEYWORDS.items() if any(w in text for w in words)]


def acquire_requirements(payload: dict) -> Requirements:
    """Validate and normalise the raw JSON body of /api/generate."""
    payload = payload or {}
    name = str(payload.get("projectName") or "Website").strip()[:80] or "Website"
    description = str(payload.get("description") or "").strip()
    if not description:
        raise ValueError("description is required")
    description = description[:MAX_DESCRIPTION]

    ptype = normalize_type(str(payload.get("projectType") or "auto"))

    tech = payload.get("techStack") or ["HTML", "CSS", "JavaScript", "Python", "SQLite"]
    if isinstance(tech, str):
        tech = [t.strip() for t in tech.split(",")]
    tech = [str(t).strip()[:30] for t in tech if str(t).strip()][:10]

    framework = str(payload.get("backendFramework") or "Flask").strip()[:30] or "Flask"

    requested = payload.get("features") or []
    if not isinstance(requested, list):
        requested = []
    requested = [str(f) for f in requested][:10]
    inferred = infer_features(description) if ptype not in FRONTEND_ONLY_TYPES else []
    # "auto" is resolved after the AI's analysis; until then assume a data-backed business site
    features = resolve_features(ptype if ptype != "auto" else "business", requested + inferred)
    mode = str(payload.get("mode") or "ai").strip().lower()

    return Requirements(
        project_name=name,
        safe_name=safe_project_name(name),
        project_type=ptype,
        description=description,
        tech_stack=tech,
        backend_framework=framework,
        features=features,
        requested_features=requested + inferred,
        mode=mode if mode in ("ai", "studio") else "ai",
    )


# The generator's operating instructions (adapted from the brief the product owner wrote).
SYSTEM_INSTRUCTION = """You are NovaForge: an autonomous Principal Full-Stack Architect, UI/UX Designer and Frontend
Engineer. You transform any website request into a complete, production-ready, real-world website comparable to
what Lovable or Bolt produce.

How you work:
1. Silently analyse the request and the site brief: confirm the exact site archetype (SaaS, e-commerce, local
   service, restaurant, portfolio, editorial, dashboard...), infer the unstated domain-specific user needs and the
   essential flows, and choose the right architecture, a responsive mobile-first layout, an accessible colour system,
   typography, and authentic human-sounding copy. Never use placeholder text.
2. Decide what visual media the site needs and integrate high-resolution, aspect-ratio-matched contextual
   photography (from the image URLs you are given), crisp icons and custom inline SVGs, with graceful fallbacks.
3. Engineer genuine client-side interactivity: working filters, search, modals, shopping carts, booking and
   checkout flows, form validation and smooth state transitions. Every button, link and call-to-action must do
   something real: zero dead ends. It must feel tactile, polished and launch-ready.
4. Output a 3-bullet architectural summary, then clean, modular, bug-free, complete production code.

Output format (exactly this, nothing before or after):
<!-- NOVAFORGE-SUMMARY
- <archetype and architecture>
- <design system: palette, typography, layout>
- <key interactions and flows>
-->
<!DOCTYPE html>
... one complete HTML document ...
</html>"""


def _compact_brief(plan: dict) -> str:
    """The site brief for the code-writing step, with every image resolved to a verified URL."""
    skip = {"design_tokens", "_ai", "_ai_error", "description", "vibe"}

    def clean(node):
        if isinstance(node, dict):
            out = {}
            for k, v in node.items():
                if k in skip or k == "image_query":
                    continue
                if k in ("image", "avatar") and isinstance(v, dict):
                    out[k] = {"url": v.get("url"), "alt": v.get("alt")}
                else:
                    out[k] = clean(v)
            return out
        if isinstance(node, list):
            return [clean(v) for v in node]
        return node

    return json.dumps(clean(plan), ensure_ascii=False, indent=1)[:24000]


def _type_requirements(ptype: str) -> str:
    return {
        "restaurant": "- Menu with category filter buttons and search; each dish has a photo, price and an Add button.\n"
                      "- Order cart (drawer or panel) with quantity +/- and totals, and a checkout form that POSTs to /api/orders (kind 'order').\n"
                      "- Reservation/booking form (date, time, guests, name, email, phone) that POSTs to /api/orders (kind 'reservation' or 'booking').\n"
                      "- Location, opening hours and a contact form that POSTs to /api/contact.",
        "ecommerce": "- Product grid with photos, prices, ratings, category filters, search and sort.\n"
                     "- Product quick-view modal, wishlist, and a cart with quantity +/-, subtotal, shipping and total (persist cart in localStorage).\n"
                     "- Checkout form (name, email, phone, address, payment option) that POSTs the items and total to /api/orders (kind 'order') and shows an order confirmation.\n"
                     "- Newsletter or contact form that POSTs to /api/contact.",
        "saas": "- Hero with a clear value proposition and a signup form (email) that POSTs to /api/orders (kind 'signup').\n"
                "- Features, how-it-works, social proof, pricing with a monthly/yearly toggle whose plan buttons open a signup modal, FAQ accordion.\n"
                "- Contact/demo form that POSTs to /api/contact.",
        "business": "- Services with prices or 'custom quote' and Book buttons that preselect the service in the booking form.\n"
                    "- Booking form (service, date, time, name, email, phone, notes) that POSTs to /api/orders (kind 'booking').\n"
                    "- Trust: about, stats, testimonials, FAQ accordion; contact form that POSTs to /api/contact.",
        "portfolio": "- Project grid with category filters and a project detail modal.\n"
                     "- About with skills, experience timeline, testimonials; contact form that POSTs to /api/contact.",
    }.get(ptype, "- All interactions the brief implies, with working forms that POST to the API.")


FEATURE_UI = {
    "Authentication": (
        "AUTHENTICATION (user ticked it - must be visible and working): an Account / Sign in button in the header opens a "
        "modal with Sign in and Create account tabs (name, email, password with show/hide, validation messages). Submit "
        "to POST /api/auth/login or /api/auth/signup, store data.token in localStorage ('auth_token') and the user, then "
        "replace the button with 'Hi, <name>' plus a small menu (My orders, Log out). On page load call GET /api/auth/me "
        "with header Authorization: Bearer <token> to restore the session; Log out POSTs /api/auth/logout and clears it. "
        "When signed in, prefill name/email in every form (checkout, booking, contact) and show 'My orders' from "
        "GET /api/orders filtered to the user's email."),
    "Database": (
        "DATABASE (user ticked it): the main catalogue (products / menu items / services / projects) is stored in the "
        "backend. Keep the full catalogue in a JS array (with its image URLs) as seed data. On load call GET /api/items; "
        "if it returns an empty list, POST every seed entry to /api/items ({title, description, category, price, "
        "status:'active'}) once, then render from the API data, matching images back by title (new items without a "
        "known image get a category-appropriate image from the brief). If the API fails, render the seed array."),
    "Admin Dashboard": (
        "ADMIN DASHBOARD (user ticked it): an 'Admin' link (footer, and in the account menu when signed in) opens a "
        "full-screen dashboard panel: stat cards from GET /api/admin/stats (send the Bearer token; if 401, ask the user "
        "to sign in first), a table of recent orders/bookings from GET /api/orders, and a manager for the catalogue: "
        "add / edit / delete entries (title, category, price, description, image URL picked from the brief's photos) via "
        "POST /api/items, PUT /api/items/<id>, DELETE /api/items/<id> (send the Bearer token), refreshing the "
        "public catalogue immediately. Include a close button."),
    "Contact Form": (
        "CONTACT FORM (user ticked it): a contact section with name, email and message that POSTs to /api/contact and "
        "shows an inline success message."),
    "File Upload": (
        "FILE UPLOAD (user ticked it): a form field that uploads an image or file with FormData to POST /api/upload "
        "(field 'file') and shows the uploaded file name / preview."),
}


def _feature_ui(req: "Requirements") -> str:
    chosen = [f for f in (req.requested_features or []) if f in FEATURE_UI]
    if not chosen:
        return ""
    lines = "\n".join(f"- {FEATURE_UI[f]}" for f in chosen)
    return ("\nFEATURES THE USER SELECTED (each one needs visible UI wired to the backend endpoints below - the user "
            "will check them):\n" + lines + "\n")


def build_generation_prompt(req: Requirements, plan: dict = None) -> str:
    plan = plan or {}
    ptype = plan.get("type") or req.project_type
    tokens = plan.get("design_tokens") or {}
    contract = "\n".join(f"  {line}" for line in api_contract(req.features))
    fonts = tokens.get("fonts_href", "")
    design = (f"palette bg {tokens.get('bg')}, surface {tokens.get('surface')}, surface-2 {tokens.get('surface2')}, "
              f"text {tokens.get('text')}, muted {tokens.get('muted')}, primary {tokens.get('primary')} "
              f"(text on primary {tokens.get('primaryText')}), accent {tokens.get('accent')}, border {tokens.get('border')}; "
              f"headings '{tokens.get('heading')}', body '{tokens.get('body')}'; radius {tokens.get('radius')}; "
              f"hero layout {tokens.get('hero')}; {'dark' if tokens.get('dark') else 'light'} theme") if tokens else "your choice"
    return f"""Build the website described by this brief.

PROJECT: {req.project_name}
CLIENT REQUEST: {req.description}

SITE BRIEF (your own analysis from the planning step - follow it, improve it where you can):
{_compact_brief(plan)}

DESIGN SYSTEM: {design}
Load fonts with exactly this tag in <head>: <link rel="stylesheet" href="{fonts}">

CLIENT CHECKLIST: build every feature the client request names, literally and fully working (for example "price
filter" means a price range control - slider, min/max inputs or price-band buttons - that filters the grid, not only
sorting; "quick view" means a product detail modal; "multi-step checkout" means separate steps with a progress
indicator, validation and a confirmation).

MUST-HAVE FUNCTIONALITY FOR THIS ARCHETYPE:
{_type_requirements(ptype)}
{_feature_ui(req)}
BACKEND (already built - do not write it). The page is served by a Flask server on the same origin, so use RELATIVE
URLs like fetch('/api/orders'). Endpoints:
{contract}
Every fetch must be inside try/catch; if the API is unreachable, save the submission in localStorage and still show
a friendly success state, so the site works in previews too.

TECHNICAL RULES:
- One complete HTML document: a single <style> in <head>, a single <script> just before </body>. Vanilla JS only,
  no frameworks, no other external scripts or stylesheets (the Google Fonts link above is the only exception).
- Images: use ONLY the image URLs in the brief, each where its description fits (a product image only on that
  product; never a cafe, shoe or person photo on an unrelated item), as <img> with meaningful alt text, loading="lazy" (eager for the
  hero) and object-fit: cover inside fixed aspect-ratio boxes. Add an error handler that swaps a failed image for a
  soft gradient. Use inline SVG or emoji for icons.
- Semantic HTML: <header> with <nav>, <main> with <section id="..."> per brief section, <footer>. Max 5-6 nav links.
  Nav uses in-page anchors with smooth scrolling and a working mobile menu toggle. No <base> tag, no href="/",
  no target="_top" or "_parent".
- Mobile-first responsive CSS with custom properties for the design system and @media breakpoints. It MUST fit a
  375px-wide phone with no horizontal scrolling: headline and logo sizes use clamp(), long words wrap, no fixed widths
  wider than the screen, and below 768px the nav links collapse into the menu toggle with only 2-3 icon buttons left
  in the header. Sticky header,
  hover/focus states, subtle scroll-reveal motion (respect prefers-reduced-motion), accessible labels and contrast.
- JavaScript must never throw: guard every DOM lookup. Prices formatted with the brief's currency.
- Write real copy everywhere. Every section must have meaningful content.

Respond in the output format from your instructions: the 3-bullet NOVAFORGE-SUMMARY comment, then the document."""


def build_review_prompt(req: Requirements, plan: dict, html: str, failures: List[str]) -> str:
    issues = "\n".join(f"- {f}" for f in failures) or "- (automated checks passed)"
    return f"""You are now reviewing the site you just built for "{req.project_name}" as a demanding design lead and QA
engineer. Re-read the client request and the brief, then inspect the code below like a real user would use it.

CLIENT REQUEST: {req.description}

AUTOMATED CHECK RESULTS:
{issues}

MUST-HAVE FUNCTIONALITY:
{_type_requirements(plan.get('type') or req.project_type)}
{_feature_ui(req)}
Review for: anything the client asked for that is missing; dead buttons or links; broken or missing interactions
(filters, cart, modals, forms, mobile menu); JavaScript errors; layout at a 375px-wide phone (header/logo/icons fit,
headline font-size uses clamp(), nothing wider than the screen, no horizontal scroll); weak, generic
or placeholder copy; images that don't match their content; contrast and accessibility problems.

If the site is genuinely launch-ready, reply with exactly: NO_CHANGES
Otherwise reply with the complete corrected site in the output format from your instructions (summary comment, then
the full HTML document). Keep the design and everything that already works.

--- CURRENT CODE ---
{html}
"""


def build_refinement_prompt(req: Requirements, html: str, failures: List[str]) -> str:
    issues = "\n".join(f"- {f}" for f in failures)
    return f"""The HTML document below was generated for the project "{req.project_name}" but failed these
validation checks:
{issues}

Fix every listed issue while keeping the design, content and working features. Follow all the original rules:
one complete HTML document, a single <style> block in <head>, a single <script> block before </body>, no external
scripts or stylesheets except the Google Fonts link, only the provided image URLs, no <base> tag, in-page anchor
navigation, responsive layout, and every fetch call wrapped with error handling and a fallback.

Respond in the output format from your instructions (summary comment, then the full corrected document).

--- CURRENT DOCUMENT ---
{html}
"""


SUMMARY_RE = re.compile(r"<!--\s*NOVAFORGE-SUMMARY(.*?)-->", re.S | re.I)


def extract_summary(text: str) -> List[str]:
    m = SUMMARY_RE.search(text or "")
    if not m:
        return []
    bullets = [re.sub(r"^[-*•\d.)\s]+", "", ln).strip() for ln in m.group(1).splitlines()]
    return [b for b in bullets if len(b) > 3][:3]
