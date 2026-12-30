# Shramii Voice AI Agent

**Lalit Chaudhari · AI/ML internship assignment**

A text simulation of a repair confirmation call. Ten mock reservations, three technicians and four waiting customers. No telephone numbers, audio capture or live calls. The supplied run uses a local Qwen model through LangChain, a LangGraph workflow, PostgreSQL and MongoDB.

[Three-minute demo](docs/Shramii_Demo_Lalit_Chaudhari.mp4) · [LangSmith traces](#4-langsmith-traces) · [Interactive sample report](docs/example.html) · [Test results](docs/results.md) · [Integration design](docs/integration.pdf) · [10 JSONL examples](data/training.jsonl)

Download or clone this repository and open `docs/example.html` in a browser to inspect the recorded run. The report is self-contained and read-only. For a fresh run, follow the setup below.

Demo : https://drive.google.com/file/d/1J3vUZHEaRAvkrNcVGdXD9W5-ye772Y7b/view?usp=drive_link
## 1. Quick start

Use Python 3.12 and run commands from the repository root. Windows PowerShell instructions follow. For macOS or Linux, create the environment with `python3.12 -m venv .venv`, use `source .venv/bin/activate` and copy the example with `cp .env.example .env`.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python run.py preview
python run.py cases
python -m pytest -q
```

If PowerShell blocks environment activation, use `.\.venv\Scripts\python.exe` in place of `python` for each command. The default `rules` mode runs without a model or a key. Preview and cases are dry runs. The database test is skipped unless explicitly enabled. Use a model mode below to exercise LangChain inference.

## 2. Choose an inference mode

**Local model used for the recorded demo.** Install the optional dependency. A C++ toolchain and CMake may be needed if pip builds from source. The [Qwen2.5-0.5B-Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) weights are a separate download of about 491 MB. Keep them in the ignored local directory.

```powershell
python -m pip install -r requirements-local.txt
New-Item -ItemType Directory -Force local
curl.exe -fL "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf" -o local/qwen.gguf
```

Set these two lines in `.env` and run `python run.py preview`. On Unix use `mkdir -p local` and `curl` in the commands above.

```dotenv
MODEL_MODE=local
MODEL_PATH=local/qwen.gguf
```

**Groq alternative.** The example selects `openai/gpt-oss-20b` at `https://api.groq.com/openai/v1`. Set `MODEL_MODE=live` and put your Groq API key in `MODEL_KEY` in the ignored `.env` file. LangChain's ChatOpenAI adapter requests strict JSON schemas for GPT-OSS on Groq. Other hosted models use function calling. If changing providers, update the URL, model and key together. Only use mock inputs. Provider fees and data policies may apply. The recorded run used local inference. Never commit .env.

**How extraction works.** Hard rules catch opt-outs, obvious hazards and reversals. In local mode a LangChain prompt gives Qwen the customer’s words and a candidate parse. Grammar-constrained generation and a Pydantic parser enforce the schema. The hosted mode extracts directly. The code checks that problem and landmark occur in the input and that the time matches the independently parsed slot. Invalid or missing evidence results in review. The model cannot write to either database.

## 3. Run the full simulation

Install Docker with Compose v2 or supply URLs for two disposable databases. The Compose configuration binds to localhost and uses mock credentials. Use a clean, dedicated database because each run replaces the simulated schedule for tomorrow. Both services use named volumes.

```powershell
docker compose up -d --wait
python run.py demo
Start-Process .\local\report.html
```

The report has six views. Select a name under Call log to see the exact conversation. The SQL and MongoDB views display database reads. The report is regenerated on every successful demo. Open the file directly on other platforms.

- `python run.py custom --customer 1` replaces one scripted reply, then runs the full simulation. Enter 1, then “Fridge not cooling, near Lotus Park, 9 am”, then “What is the visit fee?” Try the Hindi example in the test results. A blank key simulates no answer. Enter any FAQ question separately for best results.
- `python run.py sync` replays outstanding audit documents after MongoDB recovers. Re-run the demo to create a new report.
- To run the real database test, set `$env:TEST_DB="1"` in PowerShell, then run `python -m pytest -q`. Use a fresh fixture database without prior opt-outs. On Unix run `TEST_DB=1 python -m pytest -q`.
- `docker compose down` stops the services and retains data. A customer who opts out stays suppressed across subsequent persisted runs. Independent test fixtures do not change consent.

## 4. LangSmith traces

- [Successful trace — 01-confirm-with-price](https://smith.langchain.com/public/efa1212f-bc94-4831-a844-a4f8ddd99212/r/01a2bdcf-602e-7f70-b192-503653ff6411?start_time=2026-12-28T18%3A00%3A14.125715Z). The agent extracts the visit details, retrieves the inspection fee from source P1 and confirms the booking.
- [Failed trace — 02-invalid-webhook-array](https://smith.langchain.com/public/d20cfd69-bd81-4576-b281-f93efd15ee45/r/01a2bdcf-962a-71b0-afd0-6e410da93635?start_time=2026-12-28T18%3A00%3A27.945665Z). The test sends an array as keypad input. The calling agent raises a `TypeError` before any booking is written.

Set a model mode first. In .env set `LANGSMITH_TRACING=true`, `LANGSMITH_PROJECT=shramii-visits` and your own `LANGSMITH_API_KEY`. Run `python run.py traces`. No database is needed. On Windows you can run `.\.venv\Scripts\python.exe run.py traces` directly from this folder. The command checks network name resolution and reads back the two completed runs from LangSmith. If verification fails, check the project before retrying.

The printed URLs open private runs. Open each in [LangSmith](https://smith.langchain.com/), inspect the mock inputs and outputs, then use Share to create separate reviewer links. Test both links in a signed-out browser. The command never makes a trace public. Set `LANGSMITH_TRACING=false` to stop tracing later CLI simulations. Tests disable tracing automatically.

The trace command sends individual run requests to LangSmith to avoid multipart ingestion errors. Wait for two verified private URLs. A confirmation failure stops the pair and identifies the failing step. If the service returns HTTP 429, wait for its rate limit to reset before retrying. A manual review or a missing FAQ source does not count as the successful trace.

| Root run | Expected result |
| --- | --- |
| 01-confirm-with-price | Key 1, structured details, price source P1, confirmed |
| 02-invalid-webhook-array | Deliberate malformed webhook test. The calling node raises TypeError for an array instead of a string. No booking is written. |

A wrong digit such as 7 is a handled business outcome. The negative integration test demonstrates an actual graph error. With tracing disabled, the command writes only a local summary to `local/run-summary.json`. The [recorded example](docs/local-run-summary.json) includes both the successful and failed runs.

## 5. Workflow and decisions

![LangGraph flow](docs/flow.svg)

- **Calling** records 1, 2, 3, silence and wrong keys. 1 and 3 lead to detail collection. Key 2 cancels immediately. Uncertain calls enter review.
- **Detail** extracts problem, landmark, slot and intent. The optional knowledge node retrieves by curated Hindi and English aliases over [five short entries](data/faq.json). In model mode the LLM selects a supporting source or abstains. The answer quotes the verified entry to keep prices exact. A repair total is outside the list. Missing or conflicting evidence triggers a handoff.
- **Decision** protects the ten original reservations first. Each two-hour window has three positions, one per technician. Process calls in fixture order. A successful move releases the original position. A cancellation releases it immediately. A human case reserves its original slot but cannot be dispatched. The handoff node sets priority and the report lists the queue. It does not contact an external operator.
- **Day planner** offers only released original slots to the first eligible waiting customer with prior acceptance. The four mock customers have already specified an acceptable window. Other untouched capacity is available for moves. Tomorrow uses Asia/Kolkata.
- **Trade-offs**. This is a sequential replay with a single-day snapshot. Rules cover the supported times and common phrasings, not unrestricted speech. The small model can misclassify text. Lexical retrieval can miss paraphrases. The integration page describes authenticated webhooks, retries and concurrency for a real deployment.

## 6. Storage and queries

PostgreSQL owns the relational records and atomic dispatch plan. Customers, technicians, visits, waiting-list order, call responses and schedule require joins and constraints. The key (day, tech_id, start_at) prevents slot collisions, including holds. The second unique key prevents assigning a customer twice. A PostgreSQL transaction serializes replacement, and a failed insert rolls it back. [Schema](schema.sql) · [Schedule query](schedule.sql).

```powershell
docker compose exec postgres psql -U postgres -d repair -c "\dt"
Get-Content -Raw schedule.sql | docker compose exec -T postgres psql -U postgres -d repair
docker compose exec mongo mongosh repair
```

MongoDB keeps variable-length transcripts with optional extraction, source, decision and priority together. Open the MongoDB tab for the exact batch ID. In mongosh run the following commands, substituting the ID printed after “Plan saved”.

```javascript
const batch = "PASTE_BATCH_ID"
db.calls.findOne({batch, customer: 1})
db.calls.find({batch, human: true}, {name: 1, code: 1, priority: 1, _id: 0})
```

An outbox row commits with each PostgreSQL event. A worker in the CLI upserts the MongoDB copy using the event ID and clears the row only after success. Replaying the same event is safe. Fresh demo invocations intentionally create distinct batches. Test calls use a separate batch and cannot overwrite dispatch or opt-out state.
