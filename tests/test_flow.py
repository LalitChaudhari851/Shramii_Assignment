import json
import pytest

from agent import language
from agent.fixtures import CASES, CALLS
from agent.flow import call, plan
from agent.store import ROOT


@pytest.mark.parametrize("cid,key,text,question,expected", CASES)
def test_required(cid, key, text, question, expected):
    r = call(cid, key, text, question)
    assert r["code"] == expected and r["human"] and not r["slot"]
    assert r["suppress"] == (expected == "opt_out")
    assert (r["priority"] == "urgent") == (expected == "urgent")
    assert r["transcript"] and r["reason"]


def test_schedule():
    rows = plan()
    slots = [r["slot"] for r in rows if r.get("slot")]
    assert len(slots) == len(set(slots)) == 7
    assert rows[6]["slot"] == (2, "16:00")
    assert [r["customer"] for r in rows if r["code"] == "waitlist"] == [10, 11]
    assert rows[10]["slot"] == (1, "11:00")
    assert rows[11]["slot"] == (1, "14:00")
    assert rows[3]["code"] == "cancelled"
    assert sum(r["human"] for r in rows) == 4


def test_suppression_and_no_double_contact():
    r = plan(suppressed={0})[0]
    assert not r["transcript"] and r["suppress"]


def test_grounding():
    assert language.faq("What is the inspection fee?", False)["id"] == "P1"
    assert language.faq("जाँच शुल्क कितना है?", False)["id"] == "P1"
    assert language.faq("Can I pay by UPI?", False)["id"] == "F1"
    assert not language.faq("How much will the repair cost?", False)
    assert not language.faq("Is the visit fee the total?", False)
    assert not language.faq("What is my warranty?", False)
    assert call(0, "1", "How much will the repair cost?")["code"] == "unknown"
    assert call(0, "1", "What is the visit fee?")["source"] == "P1"


def test_samples():
    examples = (ROOT / "data/training.jsonl").read_text(encoding="utf8").splitlines()
    assert len(examples) == 10
    for example in examples:
        obj = json.loads(example)
        expected = language.Details.model_validate(obj["output"])
        assert language.extract(obj["input"], False) == expected


def test_fail_closed(monkeypatch):
    def error(*args):
        raise TimeoutError
    monkeypatch.setattr(language, "ask", error)
    r = call(0, *CALLS[0], live=True)
    assert r["human"] and r["code"] == "model_error"


def test_bad_webhook():
    with pytest.raises(TypeError, match="keypad"):
        call(0, ["1"])


def test_safety_and_opt_out():
    r = call(0, "1", "Smoke in the machine", "Do not call me again")
    assert r["priority"] == "urgent" and r["suppress"]


@pytest.mark.parametrize("text", ["There is smoke, do not call me again",
                                  "मुझे फोन मत करना, मशीन में जलने की गंध है"])
def test_same_message_safety_and_opt_out(text):
    r = call(0, "1", text)
    assert r["code"] == "urgent" and r["priority"] == "urgent"
    assert r["suppress"] and r["human"] and r["slot"] is None
    assert "Do not call" in r["reason"]


@pytest.mark.parametrize("time", ["9:00 pm", "09:00 P.M.", "11:00pm", "9 am or 9:30 am"])
def test_unsupported_or_conflicting_time(time):
    r = call(0, "1", "Fan noisy, near Park, " + time)
    assert r["code"] == "unclear" and r["human"] and r["slot"] is None


@pytest.mark.parametrize("time,expected", [("9:00 am", "09:00"), ("2:00 pm", "14:00"),
                                          ("16:00", "16:00"), ("सुबह ९ बजे", "09:00")])
def test_clock_formats(time, expected):
    assert language.parse_slot(time) == expected


@pytest.mark.parametrize("reply", ["I am not home", "I'm not at home", "I won't be home"])
def test_withdrawal_despite_complete_details(reply):
    r = call(0, "1", "Fan noisy, near Park, 9 am, " + reply)
    assert r["code"] == "unavailable" and r["human"] and r["slot"] is None


def test_missing_and_ambiguous():
    for text in ["Fan noisy, 9 am", "Washer leaking, near Hall, 9 am or 11 am", "Fan, near Hall, 9:30"]:
        assert call(0, "1", text)["code"] == "unclear"
