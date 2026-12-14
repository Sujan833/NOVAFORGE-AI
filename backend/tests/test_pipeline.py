import json

from conftest import BAD_HTML, GOOD_HTML, FakeEngine
from pipeline import GenerationPipeline

PAYLOAD = {"projectName": "Test Shop", "projectType": "ecommerce",
           "description": "Jewelry store with product catalogue and contact form", "features": ["Contact Form"]}


PLAN = json.dumps({
    "type": "ecommerce", "archetype": "handmade jewellery boutique", "niche": "jewellery",
    "flows": ["browse -> cart -> checkout"], "sections": [{"id": "shop", "purpose": "catalogue"}],
    "design": {"mood": "elegant", "palette": {"bg": "#101010", "primary": "#C9A227"}, "heading_font": "Cormorant Garamond"},
    "brand": "Test Shop", "hero": {"title": "Jewellery made by hand", "image_query": "jewellery"},
    "items": [{"name": "Gold Ring", "price": 120, "category": "Rings", "image_query": "ring"}],
    "summary": ["a", "b", "c"],
})
SUMMARY = "<!-- NOVAFORGE-SUMMARY\n- Jewellery boutique SPA\n- Gold on black\n- Cart and checkout\n-->\n"


def test_ai_analyses_plans_generates_and_reviews(store):
    engine = FakeEngine([PLAN, "```html\n" + SUMMARY + GOOD_HTML + "\n```", "NO_CHANGES"])
    res = GenerationPipeline(engine, store).run(PAYLOAD)
    assert res["success"] and res["engine"] == "gemini", res["log"]
    assert "Analyse this website request" in engine.prompts[0]          # 1. AI analysis & plan
    assert "SITE BRIEF" in engine.prompts[1] and "C9A227" in engine.prompts[1]  # 2. AI's own design system
    assert "reviewing the site you just built" in engine.prompts[2]      # 3. self-review
    assert res["summary"] == ["Jewellery boutique SPA", "Gold on black", "Cart and checkout"]
    assert res["siteType"] == "ecommerce" and "Orders & Bookings" in res["features"]
    assert res["validation"]["passed"]
    assert res["functional"]["ok"], res["functional"]
    assert set(res["code"]["files"]) >= {"index.html", "style.css", "app.js", "server.py", "requirements.txt", "render.yaml"}
    assert "```" not in res["code"]["html"] and "NOVAFORGE-SUMMARY" not in res["code"]["html"]
    gens = store.list_generations()
    assert len(gens) == 1 and gens[0]["functional_ok"] == 1


def test_invalid_output_triggers_iterative_refinement(store):
    engine = FakeEngine([PLAN, BAD_HTML, "NO_CHANGES", GOOD_HTML])
    res = GenerationPipeline(engine, store).run(PAYLOAD)
    assert res["engine"] == "gemini" and res["iterations"] >= 3
    assert any("failed these" in p for p in engine.prompts)  # refinement prompt listed the failures
    assert res["validation"]["passed"]


def test_studio_build_without_api_key(store):
    engine = FakeEngine(configured=False)
    res = GenerationPipeline(engine, store).run(PAYLOAD)
    assert res["engine"] == "studio" and res["warning"]
    assert res["validation"]["passed"] and res["functional"]["ok"]
    assert len(res["summary"]) == 3


def test_falls_back_when_ai_errors(store):
    engine = FakeEngine([])  # configured but every call fails
    res = GenerationPipeline(engine, store).run(PAYLOAD)
    assert res["engine"] == "studio" and res["warning"]


def test_metadata_saved(store):
    from config import Config
    GenerationPipeline(FakeEngine([PLAN, SUMMARY + GOOD_HTML, "NO_CHANGES"]), store).run(PAYLOAD)
    meta = json.loads((Config.GENERATED_ROOT / "Test-Shop" / "novaforge.json").read_text())
    assert meta["engine"] == "gemini" and meta["validation"]["metrics"]["validationScore"] > 0
    assert meta["summary"] and meta["siteType"] == "ecommerce"


def test_rate_limit_is_reported_not_silent(store):
    from ai_engine import AIUnavailableError

    class Limited(FakeEngine):
        def generate(self, *a, **k):
            raise AIUnavailableError("429 RESOURCE_EXHAUSTED: quota exceeded")
    res = GenerationPipeline(Limited(), store).run(PAYLOAD)
    assert res["engine"] == "studio"
    assert res["aiStatus"]["ok"] is False and res["aiStatus"]["kind"] == "rate_limit"
    assert "rate limit" in res["warning"].lower() and "NOT AI-designed" in res["warning"]
