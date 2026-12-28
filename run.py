"""Run from the repository root. No real telephone calls are placed."""
import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
from agent.fixtures import CASES, CALLS, NAMES, TECHS, TIMES
from agent.flow import ASK, GREETING, call, plan


def cases(live=False):
    results = []
    for i, (cid, key, text, question, expected) in enumerate(CASES, 1):
        row = call(cid, key, text, question, live=live, name=f"edge-case-{i}")
        if row["code"] != expected or not row["human"]:
            raise RuntimeError(f"Case {i} expected {expected} with handoff, got {row}")
        print(f'{i}  PASS  {expected:12} {row["reason"]}')
        results.append(row)
    return results


def traces(live):
    from langchain_core.tracers.context import collect_runs
    from langchain_core.tracers.langchain import wait_for_all_tracers
    from langsmith import Client, tracing_context

    hosted = os.getenv("LANGSMITH_TRACING", "").lower() == "true"
    if hosted and not os.getenv("LANGSMITH_API_KEY"):
        raise SystemExit("Set LANGSMITH_API_KEY in .env first.")
    if not live:
        raise SystemExit("Set MODEL_MODE to live or local and configure the model first.")

    if hosted:
        import socket
        from urllib.parse import urlparse
        endpoints = [os.getenv("LANGSMITH_ENDPOINT") or "https://api.smith.langchain.com"]
        if os.getenv("MODEL_MODE") == "live":
            endpoints.append(os.getenv("MODEL_BASE_URL") or "https://api.openai.com/v1")
        missing = []
        for url in endpoints:
            host = urlparse(url).hostname
            try:
                socket.getaddrinfo(host, 443)
            except socket.gaierror:
                missing.append(host)
        if missing:
            raise SystemExit("Cannot resolve " + ", ".join(missing) +
                             ". Check the network and retry. No traces were sent.")

    # Two small graphs: use individual run POST/PATCH requests instead of
    # compressed multipart batches. Keep the same client for hosted readback.
    client = Client(auto_batch_tracing=False) if hosted else None
    project = os.getenv("LANGSMITH_PROJECT", "shramii-visits")
    try:
        with tracing_context(enabled=hosted, client=client, project_name=project), collect_runs() as collector:
            ok = call(2, *CALLS[2], live=True, name="01-confirm-with-price")
            if ok["code"] != "confirmed" or ok.get("source") != "P1":
                reason = ok.get("diagnostic") or ok["code"]
                raise SystemExit(f"Confirmation failed ({reason}). Expected a confirmed visit "
                                 "with FAQ source P1. The trace pair is incomplete.")
            print("Visit confirmed with FAQ source P1.")
            # The malformed event must fail before any booking write.
            try:
                call(0, ["1"], name="02-invalid-webhook-array")
            except TypeError as exc:
                if "Invalid keypad payload" not in str(exc):
                    raise
                print("Expected malformed payload failure:", exc)
            else:
                raise RuntimeError("Expected malformed payload to fail")
    finally:
        wait_for_all_tracers()

    def summary(run):
        return {"name": run.name, "type": run.run_type, "id": str(run.id),
                "start": str(run.start_time), "end": str(run.end_time),
                "error": run.error.splitlines()[0] if run.error else None,
                "children": [summary(child) for child in run.child_runs]}

    output = Path("local/run-summary.json")
    output.parent.mkdir(exist_ok=True)
    records = [summary(r) for r in collector.traced_runs]
    output.write_text(json.dumps(records, indent=2), encoding="utf8")
    print("Local summaries:", output)
    roots = [r for r in records if r["name"] in ("01-confirm-with-price", "02-invalid-webhook-array")]
    for record in roots:
        print(record["name"], record["id"])
    if hosted:
        verify_uploads(roots, client)
    else:
        print("Local only. Set LANGSMITH_TRACING=true and add your key for hosted runs.")


def verify_uploads(roots, client):
    """Read back both runs. A local callback alone does not prove an upload."""
    from time import sleep
    from langsmith.utils import LangSmithNotFoundError

    expected = {"01-confirm-with-price": False, "02-invalid-webhook-array": True}
    if len(roots) != 2 or {r["name"] for r in roots} != set(expected):
        raise SystemExit("Could not identify both graph runs. Inspect the LangSmith project.")
    for root in roots:
        for delay in (0, 1, 2, 4, 8):
            sleep(delay)
            try:
                run = client.read_run(root["id"])
            except LangSmithNotFoundError:
                continue
            if run.end_time is not None:
                break
        else:
            raise SystemExit(f"Upload not verified for {root['name']}. Check LangSmith.")
        if run.name != root["name"] or bool(run.error) != expected[root["name"]]:
            raise SystemExit(f"Unexpected hosted result for {root['name']}.")
        if run.error:
            if "Invalid keypad payload" not in run.error:
                raise SystemExit("Failed trace did not contain the expected keypad error.")
        elif (run.outputs or {}).get("code") != "confirmed" or (run.outputs or {}).get("source") != "P1":
            raise SystemExit("Hosted confirmation is missing the expected visit or P1 evidence.")
        print("Verified private run", run.name, client.get_run_url(run=run))
    print("Inspect each run in LangSmith and use Share to create reviewer links.")


def write_report(rows, checks, data):
    from agent.store import ROOT, SQL, tomorrow
    template = (ROOT / "web/report.html").read_text(encoding="utf8")
    payload = dict(data, day=str(tomorrow()), rows=rows, checks=checks, techs=TECHS,
                   times=TIMES, names=NAMES, sql=SQL, schema=(ROOT / "schema.sql").read_text(encoding="utf8"),
                   model=os.getenv("MODEL_MODE", "rules"))
    out = Path("local/report.html")
    out.parent.mkdir(exist_ok=True)
    out.write_text(template.replace("/*DATA*/", json.dumps(payload).replace("<", r"\u003c")),
                   encoding="utf8")
    print("Open", out.resolve())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["demo", "cases", "preview", "traces", "sync", "custom"])
    p.add_argument("--customer", type=int, choices=range(1, 11), default=1)
    args = p.parse_args()
    mode = os.getenv("MODEL_MODE", "rules")
    if mode not in {"rules", "live", "local"}:
        raise SystemExit("MODEL_MODE must be rules, live or local.")
    live = mode != "rules"
    if args.command != "sync" and live:
        if mode == "local" and not Path(os.getenv("MODEL_PATH", "")).is_file():
            raise SystemExit("Set MODEL_PATH to the downloaded GGUF file in .env.")
        if mode == "live" and not (os.getenv("MODEL_KEY") and os.getenv("MODEL_NAME")):
            raise SystemExit("Set MODEL_KEY and MODEL_NAME in .env.")
    if args.command == "cases":
        return cases(live)
    if args.command == "traces":
        return traces(live)
    if args.command != "preview":
        from agent.store import initialize, save, sync
    if args.command == "sync":
        return sync()
    preview = args.command == "preview"
    suppressed = set() if preview else initialize()
    inputs = CALLS.copy()
    if args.command == "custom":
        cid = args.customer - 1
        if cid in suppressed:
            raise SystemExit("This mock customer has opted out. No call placed.")
        print("Mock customer:", NAMES[cid], "\n", GREETING)
        key = input("Key (Enter = no answer): ").strip() or None
        text = question = ""
        if key in ("1", "3"):
            text = input(ASK + " ")
            question = input("Optional FAQ question: ")
        inputs[cid] = (key, text, question)
    rows = plan(live, suppressed, inputs)
    for r in rows:
        print(NAMES[r["customer"]], r["code"], r.get("slot") or "-", r["reason"])
    if not preview:
        batch = save(rows)
        print("Plan saved. Batch", batch)
        checks = cases(live)
        save(checks, publish=False)
        data = sync(batch)
        write_report(rows, checks, data)


if __name__ == "__main__":
    main()
