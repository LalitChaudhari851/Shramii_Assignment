"""PostgreSQL is authoritative. MongoDB receives idempotent copies through an outbox."""
import os
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pymongo import MongoClient

from .fixtures import BOOKED, NAMES, TECHS, WAIT

ROOT = Path(__file__).parents[1]
SQL = (ROOT / "schedule.sql").read_text(encoding="utf8")


def tomorrow():
    return (datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1))


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=5)


def initialize():
    day = tomorrow()
    with connect() as db:
        db.execute((ROOT / "schema.sql").read_text(encoding="utf8"))
        for table, items in [("customers", enumerate(NAMES)), ("technicians", TECHS.items())]:
            for i, name in items:
                db.execute(f"INSERT INTO {table}(id,name) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                           (i, name))
        for cid, (tech, slot) in BOOKED.items():
            db.execute("INSERT INTO visits VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                       (day, cid, tech, slot))
        for pos, (cid, slot) in enumerate(WAIT.items(), 1):
            db.execute("INSERT INTO waiting_list VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                       (day, cid, slot, pos))
        return {r["id"] for r in db.execute("SELECT id FROM customers WHERE do_not_call")}


def save(rows, publish=True):
    """Replace only the simulated day's dispatch plan. Retain historical call events."""
    day, batch = tomorrow(), uuid4().hex
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(70421)")
        if publish:
            db.execute("DELETE FROM schedule WHERE day=%s", (day,))
        for i, r in enumerate(rows):
            cid = r["customer"]
            eid = f"{batch}-{i:02}"
            if r.get("suppress") and publish:
                db.execute("UPDATE customers SET do_not_call=true WHERE id=%s", (cid,))
            if r["transcript"]:
                response = "\n".join(filter(None, [r.get("text"), r.get("question")]))
                db.execute("""INSERT INTO call_responses
                    (event_id,day,customer_id,key_pressed,response,outcome,reason)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                           (eid, day, cid, r.get("key"), response, r["code"], r["reason"]))
            if publish and r["code"] != "cancelled":
                tech, start = r.get("slot") or BOOKED[cid]
                db.execute("INSERT INTO schedule VALUES (%s,%s,%s,%s,%s,%s,%s)",
                           (day, tech, start, cid, r["code"], r["human"], r["reason"]))
            doc = dict(r, _id=eid, batch=batch, day=str(day), name=NAMES[cid],
                       kind="plan" if publish else "test")
            db.execute("INSERT INTO audit_outbox VALUES (%s,%s)", (eid, Jsonb(doc)))
    return batch


def sync(batch=None):
    # MongoDB replace by fixed event ID makes replays safe after partial outages.
    with MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000) as client:
        col = client.repair.calls
        with connect() as db:
            for row in db.execute("SELECT * FROM audit_outbox FOR UPDATE"):
                col.replace_one({"_id": row["event_id"]}, row["payload"], upsert=True)
                db.execute("DELETE FROM audit_outbox WHERE event_id=%s", (row["event_id"],))
            if batch:
                query = {"batch": batch, "human": True}
                return dict(schedule=db.execute(SQL).fetchall(),
                            human=list(col.find(query).sort("_id", 1)),
                            example=col.find_one({"batch": batch, "customer": 1}),
                            batch=batch)
