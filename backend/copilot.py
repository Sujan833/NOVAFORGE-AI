"""Copilot: iterative, user-driven modification of an existing generated project."""

import html as html_lib
import json
import re
from difflib import SequenceMatcher

import project_writer as pw
import validator as val
from ai_engine import AIUnavailableError, GeminiEngine, classify_ai_error, clean_llm_output
from prompt_builder import SYSTEM_INSTRUCTION

BROAD_WORDS = ("redesign", "rewrite", "from scratch", "completely", "entire", "whole site", "new design", "overhaul")


class CopilotError(Exception):
    def __init__(self, message, status=400, ai_status=None):
        super().__init__(message)
        self.status = status
        self.ai_status = ai_status


def _load(safe_name: str):
    files = pw.read_project(safe_name)
    if not files:
        raise CopilotError("Project not found", 404)
    doc = val.join_document(files.get("index.html", ""), files.get("style.css", ""), files.get("app.js", ""))
    return files, doc


def _save(safe_name: str, files: dict, new_doc: str) -> dict:
    new_doc, _ = val.apply_rule_fixes(new_doc, safe_name)
    report = val.validate(new_doc, backend_code=files.get("server.py"), uses_backend="/api/" in files.get("server.py", ""))
    if not report.passed:
        raise CopilotError("The change produced an invalid page: " + "; ".join(report.failures[:4]), 422)
    page, css, js = val.split_document(new_doc)
    pw.write_project(safe_name, {"index.html": page, "style.css": css, "app.js": js})
    return {
        "html": page, "css": css, "js": js, "backend": files.get("server.py", ""),
        "validation": report.to_dict(),
    }


COPILOT_SYSTEM = (
    "You are NovaForge Copilot, a senior frontend engineer editing an existing, working website. "
    "You make precise, minimal changes that do exactly what the user asks, keep everything else working, "
    "and never introduce placeholder text or dead buttons."
)


def _ask_ai(engine, prompt: str, temperature: float, system: str = COPILOT_SYSTEM) -> str:
    try:
        return engine.generate(prompt, system, temperature)
    except AIUnavailableError as exc:
        info = classify_ai_error(str(exc), getattr(engine, "provider", ""))
        raise CopilotError(f"{info['title']}: {info['message']} Your site was not changed.", 502, info)
    except Exception as exc:  # SDK/environment problems must never surface as a bare 500
        info = classify_ai_error(str(exc), getattr(engine, "provider", ""))
        raise CopilotError(f"AI call failed ({type(exc).__name__}: {str(exc)[:200]}). Your site was not changed.",
                           502, info)


def _parse_edits(raw: str):
    text = (raw or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    edits = data.get("edits") if isinstance(data, dict) else None
    if not isinstance(edits, list):
        return None
    return [e for e in edits if isinstance(e, dict) and isinstance(e.get("find"), str) and isinstance(e.get("replace"), str)], \
        str(data.get("summary") or "")


def _apply_edits(doc: str, edits) -> tuple:
    """Apply exact find/replace edits; a 'find' must occur exactly once (whitespace-tolerant fallback)."""
    applied, missed = 0, []
    for e in edits:
        find, repl = e["find"], e["replace"]
        if not find:
            continue
        count = doc.count(find)
        if count == 1:
            doc = doc.replace(find, repl, 1)
            applied += 1
            continue
        if count == 0:
            # tolerate whitespace differences
            pattern = r"\s+".join(re.escape(part) for part in find.split())
            matches = list(re.finditer(pattern, doc))
            if len(matches) == 1:
                m = matches[0]
                doc = doc[:m.start()] + repl + doc[m.end():]
                applied += 1
                continue
        missed.append(find[:80])
    return doc, applied, missed


def modify(safe_name: str, instruction: str, engine: GeminiEngine) -> dict:
    instruction = (instruction or "").strip()[:2000]
    if not instruction:
        raise CopilotError("instruction is required")
    files, doc = _load(safe_name)
    if not engine.configured:
        raise CopilotError("Copilot needs an AI key: click API Key and add a Gemini or OpenRouter key.", 503,
                           classify_ai_error("no api key"))
    broad = any(w in instruction.lower() for w in BROAD_WORDS)

    if not broad:
        # Fast path: the AI returns only the edits (seconds instead of minutes for a full rewrite).
        prompt = f"""Change this website according to the instruction. Return ONLY a JSON object:
{{"summary": "one sentence describing what you changed",
  "edits": [{{"find": "an exact snippet copied from the document (unique, 1-15 lines)", "replace": "the new snippet"}}]}}

INSTRUCTION: {instruction}

RULES:
- Each "find" must be copied character-for-character from the document and occur exactly once.
- Change only what the instruction needs. To add something, replace a nearby snippet with itself plus the new code.
- New CSS goes inside the existing <style> block, new JS inside the existing <script> block.
- Keep fetch calls relative ('/api/...') with their error handling. No external libraries; reuse image URLs that
  are already in the document for any new images.

--- DOCUMENT ---
{doc}
"""
        raw = _ask_ai(engine, prompt, 0.2)
        parsed = _parse_edits(raw)
        if parsed and parsed[0]:
            edits, summary = parsed
            new_doc, applied, missed = _apply_edits(doc, edits)
            if applied and not missed and new_doc != doc:
                code = _save(safe_name, files, new_doc)
                msg = summary or "Change applied."
                return {"success": True, "mode": "scoped", "assistantMessage": f"{msg} ({applied} edit(s))",
                        "code": code}
        # edits could not be applied cleanly: fall back to a careful full rewrite below

    prompt = f"""Modify the HTML document below according to this instruction:

INSTRUCTION: {instruction}

RULES:
- {"You may restructure the page as needed." if broad else "Change ONLY what the instruction asks for. Keep every other element, style, script, id and class exactly as it is."}
- Keep one <style> block in <head> and one <script> block before </body>. No external libraries or scripts, no <base> tag.
  Keep the existing images and the Google Fonts link; for new images reuse image URLs already in the document.
- Keep API calls relative (e.g. fetch('/api/orders')) and keep their error handling.
- Return the complete updated HTML document only.

--- DOCUMENT ---
{doc}
"""
    new_doc = clean_llm_output(_ask_ai(engine, prompt, 0.4, SYSTEM_INSTRUCTION if broad else COPILOT_SYSTEM))
    if len(new_doc) < 200:
        raise CopilotError("Model returned an incomplete document", 502)
    similarity = SequenceMatcher(None, doc, new_doc, autojunk=False).quick_ratio()
    if not broad and similarity < 0.35:
        raise CopilotError("Copilot attempted a broad rewrite. Ask for a 'redesign' to allow major changes.", 409)
    code = _save(safe_name, files, new_doc)
    return {"success": True, "mode": "redesign" if broad else "scoped", "assistantMessage": "Change applied.", "code": code}


_DATA_URL = re.compile(r"^data:image/(png|jpe?g|gif|webp);base64,[A-Za-z0-9+/=\s]+$")


def add_image(safe_name: str, feature: str, image_data: str) -> dict:
    """Insert a user-uploaded image (data URL) into the best matching section."""
    image_data = (image_data or "").strip()
    if not _DATA_URL.match(image_data) or len(image_data) > 4 * 1024 * 1024:
        raise CopilotError("imageData must be a PNG/JPEG/GIF/WebP data URL under 3 MB")
    files, doc = _load(safe_name)
    caption = html_lib.escape((feature or "Uploaded image").strip()[:120])
    figure = (f'<figure class="nf-uploaded"><img src="{image_data}" alt="{caption}" '
              f'style="max-width:100%;height:auto;border-radius:12px"><figcaption>{caption}</figcaption></figure>')
    words = [w for w in re.findall(r"[a-z]{4,}", (feature or "").lower())]
    target = None
    for m in re.finditer(r"<section\b[^>]*id\s*=\s*['\"]([^'\"]+)['\"][^>]*>", doc, re.I):
        if any(w in m.group(1).lower() for w in words):
            target = m
            break
    if target:
        close = doc.lower().find("</section>", target.end())
        new_doc = doc[:close] + figure + doc[close:]
    else:
        block = f'<section id="gallery" class="nf-gallery"><h2>{caption}</h2>{figure}</section>'
        idx = doc.lower().rfind("</main>")
        if idx == -1:
            idx = doc.lower().rfind("<footer")
        if idx == -1:
            idx = doc.lower().rfind("</body>")
        new_doc = doc[:idx] + block + doc[idx:]
    return {"success": True, "code": _save(safe_name, files, new_doc)}
