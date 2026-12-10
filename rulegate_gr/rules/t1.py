"""T1 — a chatbot must disclose that the visitor talks to an AI (AI Act 50(1), 50(5)).

Art. 50(1): providers of AI systems intended to interact directly with
natural persons design them so the persons are informed they interact with
an AI system, "unless this is obvious from the point of view of a natural
person who is reasonably well-informed, observant and circumspect".
Art. 50(5): the information is provided "at the latest at the time of the
first interaction or exposure".

The scanner never opens a closed chat launcher, so it can only judge what is
visible: a launcher alone is not yet an interaction.

  chat widget, AI/bot disclosure visible at the widget or in its frame    -> PASS
  no chat widget at all                                                   -> PASS
  OPEN conversation UI (input field / readable frame) that is clearly a
      bot (bot vendor / 'chatbot', 'assistant') and nothing says AI/bot    -> FAIL (blocker)
  ... but with an implicit indication only ("AI" inside a name, mAIgov)  -> WARN (the 50(1)
                                                                             "obvious" exception is a human call)
  closed launcher of a bot, no disclosure yet                             -> WARN (open it and check)
  generic chat widget (could be a human agent), no disclosure             -> WARN (needs review)
"""

from __future__ import annotations

from ..models import FAIL, PASS, WARN, Finding


def check(ctx) -> tuple[str, list[Finding]]:
    chat = ctx.chat
    widgets, vendors = chat["widgets"], chat["vendors"]
    if not widgets and not vendors:
        return PASS, [Finding("Δεν εντοπίστηκε chat/chatbot widget", {})]

    disclosed = chat["frames_disclosed"] or any(w["disclosed"] for w in widgets)
    bot_vendors = [v for v in vendors if v["kind"] == "bot"]
    botty = bool(bot_vendors) or any(w["botty"] for w in widgets)
    opened = any(w.get("open") for w in widgets)
    implicit = any(w.get("implicit") for w in widgets)
    detail = {
        "widgets": [{k: w.get(k) for k in ("tag", "hint", "text", "botty", "disclosed", "implicit", "open", "in_iframe")} for w in widgets],
        "vendors": vendors,
        "open": opened,
        "implicit": implicit,
    }
    names = ", ".join(sorted({v["vendor"] for v in vendors})) or ", ".join(w["hint"][:40] for w in widgets[:2])

    if disclosed:
        return PASS, [Finding(f"Chat widget ({names}) με ορατή ένδειξη AI/bot", detail)]
    if botty and opened and implicit:
        return WARN, [Finding(
            f"Chatbot ({names}) με ανοιχτό παράθυρο συνομιλίας και μόνο έμμεση ένδειξη («AI» μέσα στο όνομα): αν αυτό "
            "είναι «προφανές για ευλόγως ενημερωμένο πρόσωπο» (άρθρο 50(1)) κρίνεται από άνθρωπο, όχι από τον κώδικα", detail)]
    if botty and opened:
        return FAIL, [Finding(
            f"Chatbot ({names}) με ανοιχτό παράθυρο συνομιλίας χωρίς καμία ένδειξη ότι ο επισκέπτης συνομιλεί με σύστημα AI",
            detail)]
    if botty:
        return WARN, [Finding(
            f"Chatbot ({names}) ως κλειστό launcher χωρίς ένδειξη AI: η ενημέρωση οφείλεται το αργότερο στην πρώτη "
            "αλληλεπίδραση (άρθρο 50(5)); άνοιξε το chat και έλεγξε", detail)]
    return WARN, [Finding(
        f"Chat widget ({names}): δεν φαίνεται ένδειξη AI όσο το chat είναι κλειστό, ούτε αν απαντά άνθρωπος ή bot· "
        "άνοιξε το chat και έλεγξε",
        detail)]
