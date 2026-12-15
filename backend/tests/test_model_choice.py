"""The Gemini engine picks the strongest available model and skips failing ones instead of erroring."""
import pytest

import ai_engine
from ai_engine import AIUnavailableError, GeminiEngine


class _Resp:
    def __init__(self, text):
        self.text = text


class _Models:
    def __init__(self, behaviour):
        self.behaviour, self.calls = behaviour, []

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        b = self.behaviour.get(model, "ok")
        if b == "ok":
            return _Resp(f"answer from {model}")
        raise RuntimeError(b)

    def list(self):
        return []


class _Client:
    def __init__(self, behaviour):
        self.models = _Models(behaviour)


def engine(behaviour, heavy=("big", "mid", "small"), light=("lite", "small")):
    ai_engine._COOLDOWN.clear()
    e = GeminiEngine(api_key="test", models=list(heavy), light_models=list(light))
    e._client = _Client(behaviour)
    return e


def test_heavy_work_uses_the_strongest_model():
    e = engine({})
    assert e.generate("x") == "answer from big"
    assert e.model_name == "big"


def test_busy_or_paid_models_are_skipped_without_waiting():
    e = engine({"big": "503 UNAVAILABLE. high demand", "mid": "429 RESOURCE_EXHAUSTED limit: 0, model: mid"})
    assert e.generate("x") == "answer from small"
    assert e._client.models.calls == ["big", "mid", "small"]
    # the next request goes straight to the model that works
    e._client.models.calls.clear()
    assert e.generate("y") == "answer from small"
    assert e._client.models.calls == ["small"]


def test_light_work_uses_the_fast_model():
    e = engine({})
    assert e.generate("x", tier="light") == "answer from lite"
    assert e.test_connection()["model"] == "lite"


def test_everything_down_still_falls_back_to_other_tier():
    e = engine({"big": "404 NOT_FOUND", "mid": "504 DEADLINE_EXCEEDED", "small": "500 INTERNAL"},
               light=("lite",))
    assert e.generate("x") == "answer from lite"


def test_invalid_key_stops_immediately():
    e = engine({"big": "400 API key not valid. Please pass a valid API key."})
    with pytest.raises(AIUnavailableError):
        e.generate("x")
    assert e._client.models.calls == ["big"]


def test_failure_kinds():
    k = ai_engine._failure_kind
    assert k("429 RESOURCE_EXHAUSTED ... check your plan and billing details ... PerMinute") == "quota_minute"
    assert k("429 RESOURCE_EXHAUSTED ... limit: 0, model: gemini-4-carbon") == "quota_long"
    assert k("503 UNAVAILABLE high demand") == "busy"
    assert k("404 This model is no longer available to new users") == "missing"
