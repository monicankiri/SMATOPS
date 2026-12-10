"""
The AI layer. Two jobs:

  1. generate_followup(): writes a follow-up message for one customer, in the
     tone the owner picks (friendly, formal, or Nigerian Pidgin).
  2. generate_briefing(): reads the list of customers who need attention and
     writes a short "who to contact first, and why" summary for the owner.

How it works
  * If an ANTHROPIC_API_KEY is set, we ask Claude.
  * If there is no key, or the request fails for any reason, we fall back to
    a ready-made template. The app never breaks because the AI is down.
  * Every result says where it came from ("claude" or "template"), so the
    screen can be honest about it.

Privacy (NDPR): only a customer's FIRST NAME, what they bought, and how many
days have passed are sent to the AI service. Phone numbers, emails, surnames
and notes never leave the app.
"""
import os

import risk

DEFAULT_MODEL = "claude-sonnet-5-5"

TONES = {
    "friendly": "warm, friendly and natural, in clear everyday English",
    "formal": "polite and professional, in clear formal English",
    "pidgin": "friendly Nigerian Pidgin English that is respectful and easy to read",
}
DEFAULT_TONE = "friendly"

LEVEL_WORDS = {risk.HIGH: "has gone quiet", risk.MEDIUM: "is going quiet", risk.HEALTHY: "is active"}

MESSAGE_PROMPT = (
    "You write short follow-up messages for small business owners in Nigeria "
    "who want to win back customers they have not spoken to in a while. "
    "Write one message the owner can send on WhatsApp or SMS. Rules: at most "
    "60 words; mention the customer's first name and what they bought or asked "
    "about; never invent discounts, prices, deadlines or promises; ask one "
    "simple, friendly question; end with the placeholder [Your name]. "
    "Return only the message text, nothing else. Tone and language: {tone}."
)

BRIEFING_PROMPT = (
    "You help a small business owner in Nigeria decide who to contact today. "
    "You are given customers who have gone quiet, with how many days it has "
    "been and what they bought. Write a morning briefing of 2 to 3 short "
    "sentences in plain, friendly English (at most 60 words). Say who to "
    "contact first and why, using only the facts given. Never invent facts, "
    "and never describe a customer as a risk. Return only the briefing."
)


def first_name(full_name):
    parts = (full_name or "").split()
    return parts[0] if parts else "there"


def clean_tone(tone):
    return tone if tone in TONES else DEFAULT_TONE


def _lower_first(text):
    """'Wedding cake order' -> 'wedding cake order' (but leave 'iPhone' / 'POS' alone)."""
    if len(text) > 1 and text[0].isupper() and text[1].islower():
        return text[0].lower() + text[1:]
    return text


def template_message(name, request_text, days, level, tone=DEFAULT_TONE):
    """The no-AI fallback. Plain, polite, and always available."""
    who = first_name(name)
    about = f" about your {_lower_first(request_text)}" if request_text else ""
    urgent = level == risk.HIGH
    tone = clean_tone(tone)
    if tone == "formal":
        if urgent:
            return (
                f"Good day {who}. It has been some time since we last spoke{about}. "
                "I hope you are well. Please let us know if there is anything we "
                "can assist you with. We would be glad to serve you again. [Your name]"
            )
        return (
            f"Good day {who}, I am following up{about}. "
            "Please let us know if you need anything. [Your name]"
        )
    if tone == "pidgin":
        if urgent:
            return (
                f"Hello {who}, how you dey? E don tey wey we last talk{about}. "
                "Wetin you need from us? We wan serve you again. [Your name]"
            )
        return (
            f"Hello {who}, how you dey? I just wan check on you{about}. "
            "Make you tell us if you need anything. [Your name]"
        )
    if urgent:
        return (
            f"Hello {who}, it has been a while since we last spoke{about}. "
            "I hope you are doing well. Is there anything you need from us, "
            "or anything we can do better? We would love to serve you again. "
            "[Your name]"
        )
    return (
        f"Hello {who}, just checking in{about}. "
        "How has everything been going? Let me know if there is anything "
        "you need. [Your name]"
    )


def template_briefing(items):
    """The no-AI fallback briefing, built from the same facts."""
    if not items:
        return "Nobody needs a follow-up today. Every customer has been in touch this week."
    first = items[0]
    about = f" ({_lower_first(first['request'])})" if first.get("request") else ""
    text = (
        f"{len(items)} customer{'s' if len(items) != 1 else ''} "
        f"{'needs' if len(items) == 1 else 'need'} a follow-up. "
        f"Start with {first['first_name']}{about}, quiet for {first['days']} days."
    )
    if len(items) > 1:
        text += f" Then {items[1]['first_name']}, quiet for {items[1]['days']} days."
    return text


def _client():
    import anthropic  # imported here so the app still runs if it is not installed

    return anthropic.Anthropic(
        api_key=os.environ["ANTHROPIC_API_KEY"], timeout=20.0, max_retries=1
    )


def _call(system, user_text, max_tokens):
    response = _client().messages.create(
        model=os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL),
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user_text}],
    )
    text = "".join(b.text for b in response.content if getattr(b, "type", "") == "text")
    return text.strip()


def _ask_claude(name, request_text, days, level, tone):
    details = (
        f"Customer first name: {first_name(name)}\n"
        f"What they bought or asked for: {request_text or 'not recorded'}\n"
        f"Days since last contact: {days}\n"
        f"Status: this customer {LEVEL_WORDS[level]}"
    )
    return _call(MESSAGE_PROMPT.format(tone=TONES[tone]), details, 300)


def generate_followup(name, request_text, days, level, tone=DEFAULT_TONE):
    """Return {"message": str, "source": "claude" | "template", "tone": str}."""
    tone = clean_tone(tone)
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            text = _ask_claude(name, request_text, days, level, tone)
            if text:
                return {"message": text, "source": "claude", "tone": tone}
        except Exception:
            pass  # fall through to the template
    return {
        "message": template_message(name, request_text, days, level, tone),
        "source": "template",
        "tone": tone,
    }


def generate_briefing(items):
    """`items`: list of {"first_name", "request", "days"}, most urgent first.

    Returns {"text": str, "source": "claude" | "template"}.
    """
    items = items[:5]
    if items and os.environ.get("ANTHROPIC_API_KEY"):
        try:
            lines = [
                f"- {i['first_name']}: {i.get('request') or 'request not recorded'}, "
                f"{i['days']} days quiet"
                for i in items
            ]
            text = _call(BRIEFING_PROMPT, "Customers who need attention:\n" + "\n".join(lines), 200)
            if text:
                return {"text": text, "source": "claude"}
        except Exception:
            pass
    return {"text": template_briefing(items), "source": "template"}
