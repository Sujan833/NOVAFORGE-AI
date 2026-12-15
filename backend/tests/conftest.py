import os
import sys
import pathlib

import pytest

BACKEND = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ["GEMINI_API_KEY"] = ""          # never call the real API from tests
os.environ.pop("NOVAFORGE_API_TOKEN", None)
os.environ.pop("MONGODB_URI", None)
os.environ.pop("DATABASE_URL", None)

from config import Config  # noqa: E402

GOOD_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Test Shop</title>
<style>:root{--c:#123}html{scroll-behavior:smooth}body{margin:0;font-family:sans-serif;color:var(--c)}
.grid{display:grid;gap:1rem} @media (max-width:700px){.grid{grid-template-columns:1fr}}</style></head>
<body><header><nav><a href="#home">Home</a><a href="#products">Products</a><a href="#contact">Contact</a></nav></header>
<main>
<section id="home"><h1>Handmade jewelry made to last</h1><p>Rings, necklaces and earrings crafted by hand.</p></section>
<section id="products"><h2>Products</h2><div id="list" class="grid"></div><button id="add">Add product</button></section>
<section id="contact"><h2>Contact us</h2><form id="cf"><label>Email <input type="email" name="email"></label><button>Send</button></form></section>
</main>
<footer><p>&copy; Test Shop</p></footer>
<script>
async function load(){ try { const r = await fetch('/api/items'); const d = await r.json(); document.getElementById('list').textContent = d.length + ' items'; } catch (e) { console.warn(e); } }
document.addEventListener('DOMContentLoaded', load);
</script></body></html>"""

BAD_HTML = """<html><head><base href="http://evil.example/"><title>x</title></head><body>
<nav><a href="/" target="_top">Home</a></nav><main><section id="empty"></section>
<section id="gallery"><h2>Gallery of our work</h2><img src="https://example.com/a.jpg" alt="Ring photo"></section></main>
<footer>f</footer><script>fetch('/api/items').then(r => r.json());</script></body></html>"""


class FakeEngine:
    """Stands in for Gemini: returns queued responses in order."""

    def __init__(self, responses=None, configured=True):
        self.responses = list(responses or [])
        self.configured = configured
        self.model_name = "fake-gemini"
        self.prompts = []

    def generate(self, prompt, system_instruction=None, temperature=0.7):
        self.prompts.append(prompt)
        if not self.responses:
            from ai_engine import AIUnavailableError
            raise AIUnavailableError("no more fake responses")
        return self.responses.pop(0)

    def test_connection(self):
        return {"ok": self.configured, "model": self.model_name}


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "GENERATED_ROOT", tmp_path / "generated_projects")
    monkeypatch.setattr(Config, "DEPLOY_TARGET", tmp_path / "deploy_target")
    monkeypatch.setattr(Config, "SQLITE_PATH", tmp_path / "novaforge.db")
    monkeypatch.setattr(Config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(Config, "API_TOKEN", "")
    monkeypatch.setattr(Config, "ACCOUNTS_DB", tmp_path / "accounts.db")
    monkeypatch.setattr(Config, "DATABASE_URL", "")   # tests use SQLite unless a test passes a url
    monkeypatch.setattr(Config, "FIREBASE_PROJECT_ID", "")   # sign-in off unless a test turns it on
    monkeypatch.setattr(Config, "FIREBASE_API_KEY", "")
    Config.GENERATED_ROOT.mkdir()
    Config.DEPLOY_TARGET.mkdir()
    return tmp_path


@pytest.fixture
def store(tmp_path):
    from storage import SQLiteStore
    return SQLiteStore(tmp_path / "store.db")
