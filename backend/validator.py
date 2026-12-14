"""Validation layer (report sections 3.2.4 and 3.3.4).

Runs structural, functional and security checks on a generated HTML document,
computes the metrics defined in the report, and applies rule-based corrections
used by the iterative refinement loop.

Metrics (all percentages):
  Validation Score         = N_passed / N_total * 100
  HTML Completeness        = T_present / T_required * 100
  Section Integrity        = S_nonempty / S_total * 100
  Component Completeness   = C_present / C_required * 100
"""

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field, asdict
from html.parser import HTMLParser
from typing import List, Optional, Tuple

REQUIRED_TAGS = ["!doctype", "html", "head", "meta-charset", "meta-viewport", "title", "body", "nav", "main", "section", "footer"]
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
CONTENT_CHILDREN = {"form", "button", "input", "svg", "canvas", "table", "ul", "ol", "select", "textarea", "video", "iframe"}
SAFE_FETCH_MARKER = "NovaForge safe-fetch"
# Third-party resources generated sites may use: Google Fonts and the verified photo library.
ALLOWED_STYLE_HOSTS = ("fonts.googleapis.com", "fonts.gstatic.com")


def _allowed_external(url: str) -> bool:
    return any(h in (url or "") for h in ALLOWED_STYLE_HOSTS)


def _is_dynamic(src: str) -> bool:
    """A src filled in by script (template literal / string concat), e.g. ${item.image.url}."""
    return any(t in src for t in ("${", "' +", "\" +", "{{"))


def _allowed_image(src: str) -> bool:
    import image_library
    return bool(src) and (src.startswith("data:") or _is_dynamic(src) or image_library.is_library_url(src))
PLACEHOLDER_CLASS = "nf-image-placeholder"


# ---------------------------------------------------------------- parsing
class _DocScanner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = set()
        self.has_doctype = False
        self.meta_charset = False
        self.meta_viewport = False
        self.sections: List[dict] = []
        self._section_stack: List[dict] = []
        self.styles: List[str] = []
        self.scripts: List[str] = []
        self.external_scripts: List[str] = []
        self.external_links: List[str] = []
        self._in = None
        self._buf: List[str] = []

    def handle_decl(self, decl):
        if decl.lower().startswith("doctype"):
            self.has_doctype = True

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        self.tags.add(tag)
        if tag == "meta":
            if "charset" in a or a.get("http-equiv", "").lower() == "content-type":
                self.meta_charset = True
            if a.get("name", "").lower() == "viewport":
                self.meta_viewport = True
        if tag == "section":
            sec = {"id": a.get("id", ""), "text": 0, "rich": False}
            self.sections.append(sec)
            self._section_stack.append(sec)
        elif tag in CONTENT_CHILDREN:
            for sec in self._section_stack:
                sec["rich"] = True
        if tag == "script":
            src = a.get("src", "")
            if src:
                if re.match(r"^(https?:)?//", src):
                    self.external_scripts.append(src)
            else:
                self._in, self._buf = "script", []
        elif tag == "style":
            self._in, self._buf = "style", []
        elif tag == "link":
            href = a.get("href", "")
            if "stylesheet" in a.get("rel", "").lower() and re.match(r"^(https?:)?//", href):
                self.external_links.append(href)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag == "section":
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == "section" and self._section_stack:
            self._section_stack.pop()
        if tag == self._in:
            content = "".join(self._buf)
            (self.scripts if tag == "script" else self.styles).append(content)
            self._in, self._buf = None, []

    def handle_data(self, data):
        if self._in:
            self._buf.append(data)
            return
        n = len(data.strip())
        if n:
            for sec in self._section_stack:
                sec["text"] += n


def scan(html: str) -> _DocScanner:
    s = _DocScanner()
    try:
        s.feed(html or "")
        s.close()
    except Exception:
        pass
    return s


# ---------------------------------------------------------------- report
@dataclass
class Check:
    id: str
    name: str
    passed: bool
    critical: bool
    detail: str = ""


@dataclass
class ValidationReport:
    checks: List[Check] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks if c.critical)

    @property
    def needs_work(self) -> bool:
        """Critical failures or missing archetype features: worth another AI refinement pass."""
        return not self.passed or any(not c.passed and c.id.startswith("feature_") for c in self.checks)

    @property
    def failures(self) -> List[str]:
        return [f"{c.name}: {c.detail}" if c.detail else c.name for c in self.checks if not c.passed]

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "checks": [asdict(c) for c in self.checks],
            "metrics": self.metrics,
            "failures": self.failures,
        }


def _pct(a: int, b: int) -> float:
    return round(a / b * 100, 1) if b else 100.0


def _node_js_syntax_ok(js: str) -> Tuple[Optional[bool], str]:
    """Use `node --check` when Node.js is installed; return (None, reason) otherwise."""
    node = shutil.which("node")
    if not node or not js.strip():
        return None, "node not available" if not node else "no script"
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
        fh.write(js)
        path = fh.name
    try:
        proc = subprocess.run([node, "--check", path], capture_output=True, text=True, timeout=20)
        if proc.returncode == 0:
            return True, ""
        lines = [ln for ln in (proc.stderr or "").splitlines() if ln.strip()]
        return False, (lines[-1] if lines else "syntax error")[:200]
    except Exception as exc:
        return None, str(exc)[:100]
    finally:
        try:
            import os
            os.unlink(path)
        except OSError:
            pass


def _feature_checks(html: str, js: str, site_type: str) -> List[Check]:
    """Does the site actually have the flows its archetype needs? (heuristic, case-insensitive)"""
    low = (html or "").lower()
    jsl = (js or "").lower()
    imgs = len(re.findall(r"<img\b", low))
    forms = len(re.findall(r"<form\b", low))
    has = lambda *words: any(w in low for w in words)  # noqa: E731
    posts_orders = "/api/orders" in jsl or "/api/orders" in low
    posts_contact = "/api/contact" in jsl or "/api/contact" in low
    filters = bool(re.search(r"data-(filter|category)|filter", low)) and ("addeventlistener" in jsl or "onclick" in low)
    out = [Check("media", "Contextual photography on the page", imgs >= 3, False, f"{imgs} image(s)")]
    needs = {
        "restaurant": [
            ("menu", "Menu with category filters", has("id=\"menu\"", "menu") and filters),
            ("ordering", "Order cart with checkout", has("cart", "your order") and posts_orders),
            ("booking", "Reservation / booking form", has("type=\"date\"", "type='date'") and posts_orders),
        ],
        "ecommerce": [
            ("catalog", "Product grid with filters", filters and (len(re.findall(r"add to (cart|bag)|>\s*add\s*<", low)) >= 3
                                                                  or (re.search(r"add to (cart|bag)|addtocart|add-to-cart", jsl)
                                                                      and re.search(r"\.map\(|foreach|for \(", jsl)))),
            ("cart", "Cart with quantities and totals", has("cart") and has("total") and ("qty" in low or "quantity" in low)),
            ("checkout", "Checkout posts the order", posts_orders and forms >= 1),
        ],
        "saas": [
            ("pricing", "Pricing plans", has("pricing") and has("/mo", "month", "per user")),
            ("signup", "Working signup / demo form", forms >= 1 and (posts_orders or posts_contact)),
        ],
        "business": [
            ("services", "Services section", has("services")),
            ("booking", "Booking form posts to the API", has("type=\"date\"", "type='date'") and posts_orders),
        ],
        "portfolio": [
            ("projects", "Project showcase", has("project", "work") and imgs >= 4),
            ("contact", "Contact form posts to the API", forms >= 1 and posts_contact),
        ],
    }.get(site_type or "", [])
    for cid, name, ok in needs:
        # not critical: these drive the AI's refinement, but never force a template over the AI's design
        out.append(Check("feature_" + cid, name, bool(ok), False, "" if ok else "missing or not wired up"))
    nav_links = re.findall(r"<nav\b.*?</nav>", low, re.S)
    dead = len(re.findall(r"href\s*=\s*['\"]#['\"]", low))
    out.append(Check("dead_links", "No dead links (href=\"#\")", dead <= 2, False, f"{dead} dead link(s)" if dead > 2 else ""))
    out.append(Check("mobile_nav", "Mobile navigation", bool(nav_links) and ("@media" in low) and
                     bool(re.search(r"menu|toggle|hamburger|burger", low)), False))
    return out


FEATURE_WIRING = {
    "Authentication": ("auth", "Sign-in / sign-up wired to /api/auth", ("/api/auth/login", "/api/auth/signup")),
    "Database": ("database", "Catalogue loaded from /api/items", ("/api/items",)),
    "Admin Dashboard": ("admin", "Admin dashboard using /api/admin/stats", ("/api/admin/stats",)),
    "Contact Form": ("contact_form", "Contact form posts to /api/contact", ("/api/contact",)),
    "File Upload": ("upload", "File upload posts to /api/upload", ("/api/upload",)),
}


REQUEST_ASKS = [
    # (words in the client's request, check id, label, test on the lowercased document)
    (("price filter", "price range", "and price filter", "filter by price", "price filters"), "price_filter",
     "Price filter the client asked for",
     lambda low: bool(re.search(r"type=[\"']range[\"']|min-?price|max-?price|price-?range|price-?filter|"
                                r"data-price-(min|max)|data-max-price|data-min-price|under \$|under ₹|under €", low))),
    (("quick view", "quick-view", "quickview"), "quick_view", "Product quick view",
     lambda low: "quick" in low and ("modal" in low or "dialog" in low)),
    (("multi-step", "multistep", "multi step", "step-by-step checkout"), "multi_step", "Multi-step checkout",
     lambda low: len(re.findall(r"step", low)) >= 4),
    (("slide-out", "slide out", "drawer", "off-canvas"), "cart_drawer", "Slide-out cart drawer",
     lambda low: bool(re.search(r"drawer|slide|translatex|off-canvas|offcanvas", low))),
]


def _request_checks(html: str, request: str) -> List[Check]:
    req = (request or "").lower()
    low = (html or "").lower()
    out = []
    for words, cid, label, test in REQUEST_ASKS:
        if any(w in req for w in words):
            ok = bool(test(low))
            out.append(Check("feature_" + cid, label, ok, False, "" if ok else "asked for in the request but missing"))
    return out


def _selected_feature_checks(html: str, features) -> List[Check]:
    low = (html or "").lower()
    out = []
    for f in features or []:
        if f in FEATURE_WIRING:
            cid, name, needles = FEATURE_WIRING[f]
            ok = all(n in low for n in needles)
            out.append(Check("feature_" + cid, name, ok, False, "" if ok else "selected feature has no working UI"))
    return out


def validate(html: str, backend_code: Optional[str] = None, uses_backend: bool = False,
             site_type: Optional[str] = None, features=None, request: Optional[str] = None) -> ValidationReport:
    s = scan(html)
    css = "\n".join(s.styles)
    js = "\n".join(s.scripts)
    lower = (html or "").lower()
    report = ValidationReport()
    add = lambda *a: report.checks.append(Check(*a))  # noqa: E731

    present = {
        "!doctype": s.has_doctype,
        "meta-charset": s.meta_charset,
        "meta-viewport": s.meta_viewport,
    }
    for t in REQUIRED_TAGS:
        present.setdefault(t, t in s.tags)
    missing = [t for t in REQUIRED_TAGS if not present[t]]
    core_missing = [t for t in ("!doctype", "html", "head", "body", "title") if not present[t]]
    add("html_core", "Required HTML document tags", not core_missing, True,
        f"missing: {', '.join(core_missing)}" if core_missing else "")
    sem_missing = [t for t in ("nav", "main", "section", "footer") if not present[t]]
    add("semantic", "Semantic layout (nav, main, section, footer)", not sem_missing, True,
        f"missing: {', '.join(sem_missing)}" if sem_missing else "")
    add("viewport", "Responsive viewport and charset meta tags", present["meta-viewport"] and present["meta-charset"], False,
        "" if present["meta-viewport"] and present["meta-charset"] else "add <meta charset> and <meta name=viewport>")

    empty = [sec["id"] or f"#{i + 1}" for i, sec in enumerate(s.sections) if sec["text"] < 15 and not sec["rich"]]
    add("sections", "No empty sections", bool(s.sections) and not empty, True,
        f"empty sections: {', '.join(empty)}" if empty else ("no sections" if not s.sections else ""))

    add("style_block", "CSS style block present", len(css.strip()) > 50, True, "" if css.strip() else "no <style> content")
    add("script_block", "JavaScript block present", len(js.strip()) > 20, True, "" if js.strip() else "no inline <script>")
    add("responsive", "Responsive CSS (@media query)", "@media" in css, False, "" if "@media" in css else "no @media rule")
    smooth = "scroll-behavior" in css or "scrollintoview" in js.lower() or "behavior: 'smooth'" in js or 'behavior:"smooth"' in js.replace(" ", "")
    add("smooth_scroll", "Smooth-scrolling navigation", smooth, False, "" if smooth else "no smooth scrolling")

    uses_fetch = bool(re.search(r"\bfetch\s*\(", js))
    has_fallback = (not uses_fetch) or SAFE_FETCH_MARKER in js or ".catch(" in js or re.search(r"\btry\s*\{", js) is not None
    add("fetch_fallback", "API fetch has fallback error handling", has_fallback, True,
        "" if has_fallback else "fetch() used without try/catch or .catch()")

    if uses_backend:
        hard_host = re.search(r"fetch\(\s*['\"`]https?://(localhost|127\.0\.0\.1)", js)
        add("relative_api", "API calls use relative URLs", not hard_host, False,
            "" if not hard_host else "fetch uses a hard-coded localhost URL")

    externals = s.external_scripts + [u for u in s.external_links if not _allowed_external(u)] + \
        [u for u in re.findall(r"@import\s+url\(['\"]?(https?:[^)'\"]+)", css) if not _allowed_external(u)]
    add("no_external", "No external libraries or CDNs", not externals, False,
        "" if not externals else f"external: {', '.join(externals[:3])}")

    has_base = re.search(r"<base\b", lower) is not None
    add("no_base", "No <base> tag", not has_base, True, "<base> tag found" if has_base else "")
    ext_imgs = []
    for tag in re.findall(r"<img\b[^>]*>", html or "", re.I):
        src = re.search(r"\bsrc\s*=\s*['\"]([^'\"]*)['\"]", tag, re.I)
        if not _allowed_image(src.group(1) if src else ""):
            ext_imgs.append(tag)
    ext_imgs += [u for u in re.findall(r"url\(['\"]?(https?://[^)'\"]+)", css) if not _allowed_image(u)]
    add("no_images", "Images load from verified sources", not ext_imgs, False,
        f"{len(ext_imgs)} unverified image(s) to replace" if ext_imgs else "")
    unsafe = re.findall(r"href\s*=\s*['\"]/['\"]|target\s*=\s*['\"]_(top|parent)['\"]|window\.top\.location|parent\.location", html or "", re.I)
    add("safe_navigation", "No unsafe or root navigation links", not unsafe, True,
        f"{len(unsafe)} unsafe link(s)" if unsafe else "")

    if site_type:
        report.checks.extend(_feature_checks(html, js, site_type))
    if features:
        report.checks.extend(_selected_feature_checks(html, features))
    if request:
        report.checks.extend(_request_checks(html, request))

    js_ok, js_detail = _node_js_syntax_ok(js)
    if js_ok is not None:
        add("js_syntax", "JavaScript syntax is valid", js_ok, True, js_detail)

    if backend_code is not None:
        try:
            compile(backend_code, "server.py", "exec")
            add("backend_compiles", "Backend server.py compiles", True, True)
        except SyntaxError as exc:
            add("backend_compiles", "Backend server.py compiles", False, True, str(exc)[:200])

    n_total = len(report.checks)
    n_pass = sum(1 for c in report.checks if c.passed)
    comps = [len(css.strip()) > 50, "<body" in lower, len(js.strip()) > 20]
    report.metrics = {
        "validationScore": _pct(n_pass, n_total),
        "htmlCompleteness": _pct(len(REQUIRED_TAGS) - len(missing), len(REQUIRED_TAGS)),
        "sectionIntegrity": _pct(len(s.sections) - len(empty), len(s.sections)) if s.sections else 0.0,
        "componentCompleteness": _pct(sum(comps), len(comps)),
        "checksPassed": n_pass,
        "checksTotal": n_total,
        "sections": len(s.sections),
        "htmlBytes": len(html or ""),
    }
    return report


# ---------------------------------------------------------------- rule-based corrections
SAFE_FETCH_JS = """// ===== %s: network failures resolve to a JSON error response instead of crashing =====
(function () {
  if (!window.fetch || window.__nfSafeFetch) return;
  window.__nfSafeFetch = true;
  var nativeFetch = window.fetch.bind(window);
  window.fetch = function () {
    return nativeFetch.apply(null, arguments).catch(function (err) {
      console.warn('API unavailable, using fallback:', err && err.message);
      return new Response(JSON.stringify({ error: 'offline', items: [] }), {
        status: 503, headers: { 'Content-Type': 'application/json' }
      });
    });
  };
})();
""" % SAFE_FETCH_MARKER

PLACEHOLDER_CSS = """
.%s{display:flex;align-items:center;justify-content:center;min-height:180px;border-radius:12px;
background:linear-gradient(135deg,rgba(99,102,241,.25),rgba(236,72,153,.2));color:inherit;font-weight:600;
text-align:center;padding:1rem;opacity:.9}
""" % PLACEHOLDER_CLASS


def _img_to_placeholder(match: re.Match, hint: str = "") -> str:
    """Unverified <img> -> the best matching library photo (keeps alt); data: and library images stay."""
    import image_library
    tag = match.group(0)
    if "${" in tag or "{{" in tag:
        return tag  # rendered by script from data that is checked separately
    src = re.search(r"\bsrc\s*=\s*(['\"])([^'\"]*)\1", tag, re.I)
    if src and _allowed_image(src.group(2)):
        return tag
    alt = re.search(r"alt\s*=\s*['\"]([^'\"]*)['\"]", tag, re.I)
    label = (alt.group(1).strip() if alt else "") or "Image"
    label = label.replace("<", "").replace(">", "")[:80]
    photo = image_library.pick(f"{label} {hint}", set(), fallback=hint or "office")
    if src:
        return tag[:src.start(2)] + photo["url"] + tag[src.end(2):]
    return f'<img src="{photo["url"]}" alt="{label}" loading="lazy">'


def _fill_empty_sections(html: str, project_name: str) -> str:
    def fill(m: re.Match) -> str:
        open_tag, inner, close = m.group(1), m.group(2), m.group(3)
        text = re.sub(r"<[^>]+>", "", inner).strip()
        if len(text) >= 15 or re.search(r"<(form|button|input|svg|canvas|table|ul|ol|select|textarea)\b", inner, re.I):
            return m.group(0)
        sid = re.search(r"id\s*=\s*['\"]([^'\"]+)['\"]", open_tag)
        title = (sid.group(1) if sid else "More").replace("-", " ").replace("_", " ").title()
        filler = (f'<h2>{title}</h2><p>Explore {title.lower()} at {project_name}. '
                  f'This section is ready for your content.</p>')
        return f"{open_tag}{inner}{filler}{close}"

    return re.sub(r"(<section\b[^>]*>)(.*?)(</section>)", fill, html, flags=re.S | re.I)


def apply_rule_fixes(html: str, project_name: str = "Your site", image_hint: str = "") -> Tuple[str, List[str]]:
    """Deterministic corrections; returns (fixed_html, list_of_applied_fixes)."""
    applied: List[str] = []
    out = html or ""

    if not re.search(r"<!doctype", out, re.I):
        out = "<!DOCTYPE html>\n" + out
        applied.append("added doctype")
    if not re.search(r"<html\b", out, re.I):
        out = re.sub(r"(<!DOCTYPE html>\s*)", r'\1<html lang="en">\n', out, count=1, flags=re.I) + "\n</html>"
        applied.append("added <html>")
    if not re.search(r"<head\b", out, re.I):
        out = re.sub(r"(<html\b[^>]*>)", r"\1\n<head></head>", out, count=1, flags=re.I)
        applied.append("added <head>")
    if not re.search(r"<body\b", out, re.I):
        out = re.sub(r"(</head>)", r"\1\n<body>", out, count=1, flags=re.I)
        out = re.sub(r"(</html>)", r"</body>\n\1", out, count=1, flags=re.I)
        applied.append("added <body>")

    head_add = []
    if not re.search(r"<meta[^>]+charset", out, re.I):
        head_add.append('<meta charset="UTF-8">')
    if not re.search(r"<meta[^>]+name\s*=\s*['\"]viewport", out, re.I):
        head_add.append('<meta name="viewport" content="width=device-width, initial-scale=1.0">')
    if not re.search(r"<title\b", out, re.I):
        head_add.append(f"<title>{project_name}</title>")
    if head_add:
        out = re.sub(r"(<head\b[^>]*>)", lambda m: m.group(1) + "\n" + "\n".join(head_add), out, count=1, flags=re.I)
        applied.append("added head meta/title")

    if re.search(r"<base\b", out, re.I):
        out = re.sub(r"<base\b[^>]*>", "", out, flags=re.I)
        applied.append("removed <base> tag")

    before = out
    out = re.sub(r"<img\b[^>]*>", lambda m: _img_to_placeholder(m, image_hint), out, flags=re.I)

    def _css_url(m):
        import image_library
        u = m.group(2)
        if _allowed_image(u) or _allowed_external(u):
            return m.group(0)
        return f"url({m.group(1)}{image_library.pick(image_hint or project_name, set())['url']}{m.group(1)})"
    out = re.sub(r"url\((['\"]?)(https?://[^)'\"]+)\1\)", _css_url, out)
    if out != before:
        applied.append("swapped unverified images for matching library photos")

    before = out
    out = re.sub(r"href\s*=\s*(['\"])/\1", 'href="#"', out, flags=re.I)
    out = re.sub(r"\s*target\s*=\s*['\"]_(top|parent)['\"]", "", out, flags=re.I)
    out = re.sub(r"window\.top\.location", "window.location", out)
    out = re.sub(r"\bparent\.location", "window.location", out)
    if out != before:
        applied.append("removed unsafe navigation links")

    before = out
    out = re.sub(r"<script\b[^>]*\bsrc\s*=\s*['\"](https?:)?//[^'\"]*['\"][^>]*>\s*</script>", "", out, flags=re.I)
    out = re.sub(r"<link\b[^>]*href\s*=\s*['\"](?:https?:)?//([^'\"]*)['\"][^>]*>",
                 lambda m: m.group(0) if _allowed_external(m.group(1)) else "", out, flags=re.I)
    if out != before:
        applied.append("removed external libraries")

    before = out
    out = _fill_empty_sections(out, project_name)
    if out != before:
        applied.append("filled empty sections")

    # CSS additions
    css_add = ""
    s = scan(out)
    css = "\n".join(s.styles)
    if PLACEHOLDER_CLASS in out and PLACEHOLDER_CLASS not in css:
        css_add += PLACEHOLDER_CSS
    if "scroll-behavior" not in css:
        css_add += "\nhtml{scroll-behavior:smooth}\n"
        applied.append("enabled smooth scrolling")
    if "@media" not in css:
        css_add += "\n@media (max-width:768px){body{font-size:15px}section{padding-left:1rem;padding-right:1rem}nav ul{flex-direction:column}}\n"
        applied.append("added responsive @media rule")
    if "nf-mobile-guard" not in css:
        # Mobile safety net: no sideways scrolling, media and long words never push the layout wider.
        css_add += ("\n/* nf-mobile-guard */html,body{max-width:100%;overflow-x:clip}"
                    "img,video,svg,iframe{max-width:100%}h1,h2,h3{overflow-wrap:break-word}"
                    "@media (max-width:640px){header *{min-width:0}header,header>div,header>nav,header [class*=container]{flex-wrap:wrap;row-gap:.5rem;column-gap:.5rem}}\n")
        applied.append("added mobile overflow guard")
    if not css.strip():
        css_add = ":root{--bg:#0f172a;--fg:#e2e8f0}body{margin:0;font-family:system-ui,sans-serif;background:var(--bg);color:var(--fg)}" + css_add
    if css_add:
        if re.search(r"</style>", out, re.I):
            out = re.sub(r"</style>", lambda m: css_add + "</style>", out, count=1, flags=re.I)
        else:
            out = re.sub(r"</head>", lambda m: f"<style>{css_add}</style>\n</head>", out, count=1, flags=re.I)

    # JS safety net for fetch fallback
    js = "\n".join(scan(out).scripts)
    if re.search(r"\bfetch\s*\(", js) and SAFE_FETCH_MARKER not in js:
        inline = re.search(r"<script\b(?![^>]*\bsrc=)[^>]*>", out, re.I)
        if inline:
            out = out[: inline.end()] + "\n" + SAFE_FETCH_JS + out[inline.end():]
        applied.append("added fetch fallback guard")
    if not js.strip():
        script = "document.addEventListener('DOMContentLoaded',function(){document.querySelectorAll('a[href^=\"#\"]').forEach(function(a){a.addEventListener('click',function(e){var t=document.querySelector(a.getAttribute('href'));if(t){e.preventDefault();t.scrollIntoView({behavior:'smooth'});}});});});"
        out = re.sub(r"</body>", lambda m: f"<script>{script}</script>\n</body>", out, count=1, flags=re.I)
        applied.append("added navigation script")

    return out, applied


# ---------------------------------------------------------------- file splitting
def split_document(html: str) -> Tuple[str, str, str]:
    """Move inline CSS/JS into style.css / app.js and link them from index.html."""
    s = scan(html)
    css = "\n\n".join(x.strip("\n") for x in s.styles).strip() + "\n"
    js = "\n\n".join(x.strip("\n") for x in s.scripts).strip() + "\n"
    page = re.sub(r"<style\b[^>]*>.*?</style>\s*", "", html, flags=re.S | re.I)
    page = re.sub(r"<script\b(?![^>]*\bsrc=)[^>]*>.*?</script>\s*", "", page, flags=re.S | re.I)
    page = re.sub(r"</head>", lambda m: '  <link rel="stylesheet" href="style.css">\n</head>', page, count=1, flags=re.I)
    page = re.sub(r"</body>", lambda m: '  <script src="app.js"></script>\n</body>', page, count=1, flags=re.I)
    return page, css, js


def join_document(page: str, css: str, js: str) -> str:
    """Inverse of split_document: inline style.css/app.js for validation and preview."""
    out = re.sub(r"<link[^>]+href\s*=\s*['\"]style\.css['\"][^>]*>",
                 lambda m: f"<style>\n{css}\n</style>", page, count=1, flags=re.I)
    out = re.sub(r"<script[^>]+src\s*=\s*['\"]app\.js['\"][^>]*>\s*</script>",
                 lambda m: f"<script>\n{js}\n</script>", out, count=1, flags=re.I)
    return out
