from ai_engine import GeminiEngine, clean_llm_output


def test_clean_strips_fences_and_chatter():
    raw = "Sure! Here it is:\n```html\n<!DOCTYPE html><html><body>x</body></html>\n```\nEnjoy"
    assert clean_llm_output(raw) == "<!DOCTYPE html><html><body>x</body></html>"


def test_unconfigured_engine_reports_cleanly():
    e = GeminiEngine(api_key="")
    assert not e.configured
    assert e.test_connection()["ok"] is False
