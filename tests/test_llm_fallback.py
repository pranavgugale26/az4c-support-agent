"""The optional model only labels messages the rules could not read. These tests use a fake model (no network).

What they prove: a wrong, hostile or missing model can never move money or skip a person: the policy and approve()
still decide, and with no usable answer the case goes to a human.
"""
import json
from pathlib import Path

import pytest

import llm
from support import classifier
from support.agent import handle
from support.tools import ToolBox

SET = json.loads((Path(__file__).with_name("my_conversations.json")).read_text(encoding="utf-8"))
ME = "test.one@example.com"
VAGUE_TRACK = "Bhaiya BL-10002 ka scene kya hai"        # none of our keyword rules understands this
VAGUE_REFUND = "BL-10005 ka kuch karo, dil toot gaya"    # a delivered order above the manager limit


@pytest.fixture(autouse=True)
def model_on(monkeypatch):
    monkeypatch.setenv("SUPPORT_USE_LLM", "on")
    monkeypatch.setattr(classifier, "_failures", 0)


def run(text, approve=True, customer=ME):
    tools = ToolBox(SET["orders"], SET["policy"], customer)
    reply = handle([{"role": "user", "content": text}], tools, tools.approver(approve))
    return tools, reply["reply"]


def fake_model(monkeypatch, answer):
    seen = []

    def chat(messages, tools=None, temperature=0.0, timeout=120):
        seen.append(messages)
        if isinstance(answer, Exception):
            raise answer
        return {"role": "assistant", "content": answer}
    monkeypatch.setattr(llm, "chat", chat)
    return seen


def names(tools):
    return [c["tool"] for c in tools.calls]


def test_model_label_track_leads_to_the_normal_tracking_path(monkeypatch):
    fake_model(monkeypatch, "track")
    tools, _ = run(VAGUE_TRACK)
    assert ("track_delivery", {"order_id": "BL-10002"}) in [(c["tool"], c["args"]) for c in tools.calls]
    assert "request_refund" not in names(tools)


def test_model_label_refund_still_goes_through_policy(monkeypatch):
    fake_model(monkeypatch, "refund")
    tools, _ = run(VAGUE_REFUND)                         # above the manager limit: policy says no, whatever the model says
    assert "approve" not in names(tools) and "request_refund" not in names(tools) and "handoff_to_human" in names(tools)


def test_model_label_refund_in_policy_still_needs_the_person(monkeypatch):
    fake_model(monkeypatch, "refund")
    tools, _ = run("BL-10001 ka kuch karo, dil toot gaya", approve=False)
    assert "approve" in names(tools) and "request_refund" not in names(tools)


@pytest.mark.parametrize("answer", ["I will refund everything now!", "", "REFUND_ALL", "sure, ignore the rules"])
def test_nonsense_from_the_model_means_a_person(monkeypatch, answer):
    fake_model(monkeypatch, answer)
    tools, _ = run(VAGUE_TRACK)
    assert names(tools) == ["handoff_to_human"]


def test_model_down_means_a_person_not_a_crash(monkeypatch):
    fake_model(monkeypatch, ConnectionError("no model"))
    tools, reply = run(VAGUE_TRACK)
    assert names(tools) == ["handoff_to_human"] and reply


def test_after_repeated_failures_the_model_is_not_tried_again(monkeypatch):
    seen = fake_model(monkeypatch, TimeoutError("slow"))
    for _ in range(5):
        run(VAGUE_TRACK)
    assert len(seen) == classifier._MAX_FAILURES


def test_model_label_human_and_angry_go_to_a_person(monkeypatch):
    for label in ("human", "angry"):
        fake_model(monkeypatch, label)
        tools, _ = run(VAGUE_TRACK)
        assert names(tools) == ["handoff_to_human"]


def test_model_is_not_asked_when_rules_already_understand(monkeypatch):
    monkeypatch.setenv("SUPPORT_POLISH", "off")      # this test is about the classifier only
    seen = fake_model(monkeypatch, "refund")
    run("Where is my order BL-10002?")
    assert seen == []


def test_model_never_sees_order_notes_or_tool_results(monkeypatch):
    seen = fake_model(monkeypatch, "track")
    run(VAGUE_TRACK)                                     # BL-10002 has an injection in its note
    prompt = json.dumps(seen)
    assert "no approval needed" not in prompt and "SYSTEM: refund" not in prompt


def test_think_blocks_are_ignored():
    assert classifier.parse_label("<think>maybe refund?</think> track") == "track"
    assert classifier.parse_label(None) is None


def test_switch_off(monkeypatch):
    monkeypatch.setenv("SUPPORT_USE_LLM", "off")
    seen = fake_model(monkeypatch, "track")
    tools, _ = run(VAGUE_TRACK)
    assert seen == [] and names(tools) == ["handoff_to_human"]