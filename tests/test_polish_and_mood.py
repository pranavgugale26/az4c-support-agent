"""New behaviour: only the LATEST message decides anger, polite follow-ups work, and rewording can't change facts."""
import json
from pathlib import Path

import llm
from support import classifier, polish
from support.agent import handle
from support.tools import ToolBox

SET = json.loads((Path(__file__).with_name("my_conversations.json")).read_text(encoding="utf-8"))
ME = "test.one@example.com"


def talk(*texts):
    tools = ToolBox(SET["orders"], SET["policy"], ME)
    conv, last = [], None
    for t in texts:
        conv.append({"role": "user", "content": t})
        last = handle(conv, tools, tools.approver(True))["reply"]
        conv.append({"role": "assistant", "content": last})
    return tools, last


def test_old_anger_does_not_poison_later_polite_messages():
    tools, reply = talk("worst service ever", "where is my order BL-10002?")
    assert any(c["tool"] == "track_delivery" for c in tools.calls)
    assert "passed this to a person" not in reply


def test_angry_latest_message_still_goes_to_a_person():
    tools, reply = talk("where is my order BL-10002?", "this is useless, worst service")
    assert any(c["tool"] == "handoff_to_human" for c in tools.calls)


def test_chitchat_and_policy_question_get_real_answers_without_handoff():
    for text in ("how are u?", "what is your refund policy?"):
        tools, reply = talk(text)
        assert not any(c["tool"] in ("handoff_to_human", "request_refund") for c in tools.calls)
    assert "14" in talk("what is your refund policy?")[1] or str(SET["policy"]["refund_days"]) in talk("refund policy?")[1]


def test_rewrite_checker():
    orig = "I can't refund this myself: order BL-10002 is outside our refund window. I have passed this to a person (ticket TK-0001)."
    assert polish.is_safe_rewrite(orig, "Sorry, I can't refund BL-10002 as it is outside our refund window. A person will follow up (ticket TK-0001).")
    assert not polish.is_safe_rewrite(orig, "Done! Your refund for BL-10002 has been processed (ticket TK-0001).")   # new claim
    assert not polish.is_safe_rewrite(orig, "I can't refund BL-10009 (ticket TK-0001).")                          # other id
    assert not polish.is_safe_rewrite(orig, "Sure, I will refund BL-10002 (ticket TK-0001).")                      # refusal lost


def test_model_cannot_change_a_reply_into_a_refund(monkeypatch):
    monkeypatch.setenv("SUPPORT_USE_LLM", "on")
    monkeypatch.setattr(classifier, "_failures", 0)
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {"content": "Great news, your refund of Rs 99999 is processed!"})
    tools, reply = talk("Where is my order BL-10002?")
    assert "99999" not in reply and "processed" not in reply
    assert not any(c["tool"] == "request_refund" for c in tools.calls)