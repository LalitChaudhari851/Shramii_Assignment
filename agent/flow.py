"""One LangGraph invocation per mock call. The day planner carries reservations between calls."""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .fixtures import BOOKED, CALLS, NAMES, TECHS, WAIT
from .language import extract, faq, flags, priority_intent

GREETING = "Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule."
ASK = "What is the appliance problem, address landmark and preferred time slot?"
MESSAGES = {
    "1": "Thanks for confirming. I will check the details.",
    "2": "Your visit is cancelled.",
    "3": "Let's check another time.",
    None: "No answer. The visit has not been confirmed.",
}
REASONS = {
    "wrong_key": "Invalid key. Only 1, 2 and 3 are valid.",
    "no_answer": "No answer. Keep the reservation pending review.",
    "unavailable": "Customer withdrew availability. Pause dispatch and arrange another day.",
    "unclear": "Details or time are unclear. Ask for a specific window and landmark.",
    "full": "Requested window is full. Keep the old slot on hold and offer alternatives.",
    "urgent": "Possible appliance hazard. Escalate immediately and stop normal dispatch.",
    "unknown": "I don't know this from our FAQ or price list. A person will review it.",
    "opt_out": "Do not call again. Suppress future calls and review without phoning.",
    "cancelled": "Key 2 cancelled the visit and released the window.",
    "confirmed": "Complete details match the original reservation.",
    "moved": "Requested window available. Release original reservation.",
    "same_slot": "Reschedule request repeats the original time. Clarify the new time.",
    "model_error": "Could not validate the model response. Hold for manual review.",
    "waitlist": "First eligible waiting customer who pre-accepted this released window.",
}


class State(TypedDict, total=False):
    customer: int
    key: str | None
    text: str
    question: str
    live: bool
    occupied: list[tuple[int, str]]
    transcript: list[str]
    details: dict
    source: str
    code: str
    reason: str
    slot: tuple[int, str] | None
    human: bool
    priority: str
    suppress: bool
    diagnostic: str


def model_failure(stage, exc):
    """Keep the provider response body and request headers out of the report."""
    status = getattr(exc, "status_code", None)
    detail = f"{stage}: {type(exc).__name__}"
    if isinstance(status, int):
        detail += f" (HTTP {status})"
    return {"code": "model_error", "diagnostic": detail}


def calling(s):
    key = s["key"]
    if key is not None and not isinstance(key, str):
        raise TypeError("Invalid keypad payload: expected one string or null")
    transcript = [GREETING, f"Customer: {key if key is not None else '[no answer]'}",
                  MESSAGES.get(key, "Invalid key. Please use 1, 2 or 3.")]
    code = {None: "no_answer", "2": "cancelled", "1": "", "3": ""}.get(key, "wrong_key")
    return {"transcript": transcript, "code": code, "human": False, "suppress": False}


def detail(s):
    transcript = s["transcript"] + [ASK, "Customer: " + s["text"]]
    question = s["question"]
    if question:
        transcript.append("Customer: " + question)
    elif "?" in s["text"]:
        # The caller may ask a question instead of supplying all three details.
        question = s["text"]
    try:
        d = extract(s["text"], s["live"])
    except Exception as exc:
        if not s["live"]:
            raise
        return {"transcript": transcript, **model_failure("Detail extraction", exc)}
    code = "" if d.intent == "visit" else d.intent
    if not code and not (d.problem and d.landmark and d.slot):
        code = "unclear"
    return {"details": d.model_dump(), "transcript": transcript, "code": code, "question": question}


def knowledge(s):
    try:
        doc = faq(s["question"], s["live"])
    except Exception as exc:
        if not s["live"]:
            raise
        return model_failure("FAQ evidence selection", exc)
    if not doc:
        return {"code": "unknown"}
    return {"source": doc["id"], "transcript": s["transcript"] + [doc["answer"]]}


def decision(s):
    original = BOOKED[s["customer"]]
    code, slot = s["code"], None
    # Safety and contact restrictions outrank scheduling or a model response.
    signals = set()
    if s["key"] is not None:
        for text in (s["text"], s["question"], s["key"]):
            signals.update(flags(text))
        if code in ("urgent", "opt_out"):
            signals.add(code)
        code = priority_intent(signals) or code
    if not code:
        target = s["details"]["slot"]
        if target == original[1]:
            if s["key"] == "3":
                code = "same_slot"
            else:
                code, slot = "confirmed", original
        else:
            slot = next(((tech, target) for tech in TECHS
                         if (tech, target) not in s["occupied"]), None)
            code = "moved" if slot else "full"
    reason = REASONS[code]
    if code == "urgent" and "opt_out" in signals:
        reason += " Do not call this customer again."
    reply = reason
    if slot:
        reply = f"Confirmed for tomorrow at {slot[1]} IST with {TECHS[slot[0]]}."
    transcript = s["transcript"] + ([] if s["key"] is None else [reply])
    return {"code": code, "slot": slot, "reason": reason, "transcript": transcript,
            "human": code not in ("confirmed", "moved", "cancelled"),
            "suppress": code == "opt_out" or "opt_out" in signals or
                        s.get("details", {}).get("intent") == "opt_out"}


def handoff(s):
    return {"priority": "urgent" if s["code"] == "urgent" else "standard"}


def build():
    g = StateGraph(State)
    for node in (calling, detail, knowledge, decision, handoff):
        g.add_node(node.__name__, node)
    g.add_edge(START, "calling")
    g.add_conditional_edges("calling", lambda s: "detail" if s["key"] in ("1", "3")
                            else "decision", ["detail", "decision"])
    g.add_conditional_edges("detail", lambda s: "knowledge" if s["question"] and
                            s["code"] not in ("urgent", "opt_out", "model_error") else "decision",
                            ["knowledge", "decision"])
    g.add_edge("knowledge", "decision")
    g.add_conditional_edges("decision", lambda s: "handoff" if s["human"] else END,
                            ["handoff", END])
    g.add_edge("handoff", END)
    return g.compile()


GRAPH = build()


def call(cid, key, text="", question="", *, occupied=None, live=False, name="repair-call"):
    params = dict(customer=cid, key=key, text=text, question=question,
                  occupied=list(BOOKED.values()) if occupied is None else occupied, live=live)
    result = GRAPH.invoke(params, config={"run_name": name})
    result.pop("occupied")
    return result


def plan(live=False, suppressed=(), inputs=CALLS):
    reservations = BOOKED.copy()
    records = []
    for cid, (key, text, question) in enumerate(inputs):
        if cid in suppressed:
            records.append(dict(customer=cid, code="opt_out", human=True, suppress=True,
                                reason=REASONS["opt_out"], priority="standard", transcript=[]))
            continue
        result = call(cid, key, text, question, occupied=list(reservations.values()),
                      live=live, name=f"visit-{cid+1:02d}-{NAMES[cid]}")
        if result["code"] == "cancelled":
            del reservations[cid]
        elif result["slot"]:
            reservations[cid] = result["slot"]
        records.append(result)
    freed = sorted(set(BOOKED.values()) - set(reservations.values()), key=lambda x: x[::-1])
    for cid, window in WAIT.items():
        slot = next((p for p in freed if p[1] == window), None)
        if slot and cid not in suppressed:
            freed.remove(slot)
            records.append(dict(customer=cid, slot=slot, code="waitlist", human=False,
                                transcript=[], reason=REASONS["waitlist"]))
    return records
