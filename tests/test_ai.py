import sys
import types

import ai


def test_template_message_high_vs_medium():
    high = ai.template_message("Emeka Okafor", "wedding cake", 28, "HIGH")
    medium = ai.template_message("Emeka Okafor", "wedding cake", 9, "MEDIUM")
    assert high != medium
    assert "Emeka" in high and "Okafor" not in high
    assert "wedding cake" in medium


def test_template_without_request_text():
    assert "about your" not in ai.template_message("Amaka", None, 20, "HIGH")


def test_first_name():
    assert ai.first_name("Emeka Okafor") == "Emeka"
    assert ai.first_name("") == "there"


def test_no_key_uses_template(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ai.generate_followup("Emeka", "cake", 20, "HIGH")["source"] == "template"


def _install_fake_anthropic(monkeypatch, behaviour):
    """Replace the anthropic library with a fake so tests never call the network."""
    captured = {}

    class FakeMessages:
        def create(self, **kwargs):
            captured.update(kwargs)
            return behaviour()

    class FakeClient:
        def __init__(self, **kwargs):
            captured["client_args"] = kwargs
            self.messages = FakeMessages()

    fake = types.ModuleType("anthropic")
    fake.Anthropic = FakeClient
    monkeypatch.setitem(sys.modules, "anthropic", fake)
    return captured


def test_key_set_uses_claude(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    block = types.SimpleNamespace(type="text", text="Hi Emeka, how is the cake?  ")
    captured = _install_fake_anthropic(monkeypatch, lambda: types.SimpleNamespace(content=[block]))
    result = ai.generate_followup("Emeka Okafor", "wedding cake", 28, "HIGH")
    assert result == {"message": "Hi Emeka, how is the cake?", "source": "claude", "tone": "friendly"}
    assert captured["max_tokens"] == 300


def test_only_minimal_data_is_sent_to_the_ai(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    block = types.SimpleNamespace(type="text", text="ok")
    captured = _install_fake_anthropic(monkeypatch, lambda: types.SimpleNamespace(content=[block]))
    ai.generate_followup("Emeka Okafor", "wedding cake", 28, "HIGH")
    sent = captured["messages"][0]["content"]
    assert "Emeka" in sent and "wedding cake" in sent and "28" in sent
    assert "Okafor" not in sent  # surname stays private


def test_ai_failure_falls_back_to_template(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    def boom():
        raise RuntimeError("network down")

    _install_fake_anthropic(monkeypatch, boom)
    result = ai.generate_followup("Emeka", "cake", 20, "HIGH")
    assert result["source"] == "template"


def test_empty_ai_reply_falls_back(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    _install_fake_anthropic(monkeypatch, lambda: types.SimpleNamespace(content=[]))
    assert ai.generate_followup("Emeka", "cake", 20, "HIGH")["source"] == "template"


# ------------------------------------------------------------------ tones
def test_each_tone_has_its_own_template():
    friendly = ai.template_message("Emeka Okafor", "wedding cake", 28, "HIGH", "friendly")
    formal = ai.template_message("Emeka Okafor", "wedding cake", 28, "HIGH", "formal")
    pidgin = ai.template_message("Emeka Okafor", "wedding cake", 28, "HIGH", "pidgin")
    assert len({friendly, formal, pidgin}) == 3
    assert formal.startswith("Good day Emeka")
    assert "how you dey" in pidgin
    for text in (friendly, formal, pidgin):
        assert "wedding cake" in text and "Okafor" not in text


def test_unknown_tone_falls_back_to_friendly():
    assert ai.clean_tone("shouting") == "friendly"
    result = ai.generate_followup("Emeka", "cake", 20, "HIGH", "shouting")
    assert result["tone"] == "friendly"


def test_tone_reaches_the_ai_prompt(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    block = types.SimpleNamespace(type="text", text="How you dey Emeka?")
    captured = _install_fake_anthropic(monkeypatch, lambda: types.SimpleNamespace(content=[block]))
    result = ai.generate_followup("Emeka Okafor", "cake", 20, "HIGH", "pidgin")
    assert result["tone"] == "pidgin" and result["source"] == "claude"
    assert "Pidgin" in captured["system"]


# --------------------------------------------------------------- briefing
ITEMS = [
    {"first_name": "Emeka", "request": "Wedding cake order", "days": 28},
    {"first_name": "Ibrahim", "request": "Bulk fabric purchase", "days": 20},
]


def test_template_briefing_names_the_most_urgent_customer():
    text = ai.template_briefing(ITEMS)
    assert "2 customers need a follow-up" in text
    assert "Start with Emeka" in text and "28 days" in text
    assert "Then Ibrahim" in text


def test_template_briefing_when_nobody_needs_attention():
    assert "Nobody needs a follow-up" in ai.template_briefing([])


def test_briefing_without_key_uses_template(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ai.generate_briefing(ITEMS)["source"] == "template"


def test_briefing_with_key_uses_claude_and_sends_only_safe_facts(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    block = types.SimpleNamespace(type="text", text="Call Emeka first.")
    captured = _install_fake_anthropic(monkeypatch, lambda: types.SimpleNamespace(content=[block]))
    result = ai.generate_briefing(ITEMS)
    assert result == {"text": "Call Emeka first.", "source": "claude"}
    sent = captured["messages"][0]["content"]
    assert "Emeka" in sent and "28 days" in sent
    assert "risk" not in captured["system"].lower().replace("never describe a customer as a risk", "")


def test_briefing_ai_failure_falls_back(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    def boom():
        raise RuntimeError("down")

    _install_fake_anthropic(monkeypatch, boom)
    assert ai.generate_briefing(ITEMS)["source"] == "template"


def test_briefing_with_no_customers_never_calls_the_ai(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    def boom():
        raise AssertionError("AI should not be called")

    _install_fake_anthropic(monkeypatch, boom)
    assert ai.generate_briefing([])["source"] == "template"
