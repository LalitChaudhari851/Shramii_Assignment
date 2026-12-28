"""Run only against disposable mock databases. The test replaces tomorrow's mock plan."""
import os

import psycopg
import pytest
from dotenv import load_dotenv

from agent.flow import plan
from agent.store import connect, initialize, save, sync, tomorrow

load_dotenv()


@pytest.mark.skipif(os.getenv("TEST_DB") != "1", reason="Set TEST_DB=1 for test databases")
def test_real_stores():
    initialize()
    rows = plan()
    batch = save(rows)
    data = sync(batch)
    assert len(data["schedule"]) == 7
    assert len(data["human"]) == 4
    assert data["example"]["details"]["landmark"] == "मंदिर के पास"
    assert sync(batch) == data
    with connect() as db:
        count = db.execute("SELECT count(*) AS n FROM call_responses WHERE event_id LIKE %s",
                           (batch + "%",)).fetchone()
        assert count["n"] == 10
        with pytest.raises(psycopg.errors.UniqueViolation) as ex:
            with db.transaction():
                db.execute("INSERT INTO schedule VALUES (%s,1,'09:00',13,'waitlist',false,'test')",
                           (tomorrow(),))
        assert ex.value.diag.constraint_name == "schedule_pkey"
    with pytest.raises(psycopg.errors.UniqueViolation):
        save(rows + [dict(rows[0], customer=13)])
    # A failed rebuild rolls back, preserving the prior schedule.
    assert sync(batch) == data
