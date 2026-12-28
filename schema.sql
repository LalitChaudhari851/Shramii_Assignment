CREATE TABLE IF NOT EXISTS customers (
  id integer PRIMARY KEY, name text NOT NULL, do_not_call boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS technicians (
  id integer PRIMARY KEY, name text NOT NULL
);
CREATE TABLE IF NOT EXISTS visits (
  day date, customer_id integer REFERENCES customers, tech_id integer REFERENCES technicians,
  start_at time NOT NULL, PRIMARY KEY(day, customer_id), UNIQUE(day, tech_id, start_at)
);
CREATE TABLE IF NOT EXISTS waiting_list (
  day date, customer_id integer REFERENCES customers, preferred time NOT NULL,
  position integer NOT NULL, PRIMARY KEY(day, customer_id), UNIQUE(day, position)
);
CREATE TABLE IF NOT EXISTS call_responses (
  event_id text PRIMARY KEY, day date NOT NULL, customer_id integer REFERENCES customers,
  key_pressed text, response text NOT NULL, outcome text NOT NULL, reason text NOT NULL,
  recorded_at timestamptz DEFAULT now()
);
-- A hold blocks capacity but does not appear on a technician's dispatch list.
CREATE TABLE IF NOT EXISTS schedule (
  day date NOT NULL, tech_id integer REFERENCES technicians,
  start_at time NOT NULL CHECK (start_at IN ('09:00','11:00','14:00','16:00')),
  customer_id integer NOT NULL REFERENCES customers, outcome text NOT NULL,
  hold boolean NOT NULL, reason text NOT NULL,
  PRIMARY KEY(day, tech_id, start_at), UNIQUE(day, customer_id)
);
CREATE TABLE IF NOT EXISTS audit_outbox (
  event_id text PRIMARY KEY, payload jsonb NOT NULL
);
