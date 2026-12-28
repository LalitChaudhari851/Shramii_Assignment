# Observed results

**Lalit Chaudhari · 28 December 2026 · Mock visits for 29 December IST**

Tested with Python 3.12, local Qwen2.5-0.5B-Instruct Q4_K_M, LangChain and LangGraph. The PostgreSQL 16.2 and MongoDB 7.0.14 servers ran locally. The [stored report](example.html) contains the transcript, JSON and actual query results. Open the file locally to inspect it.

## Eight independent cases

Each check starts with the original ten reserved positions. All eight outcomes matched the expected code and human flag. No automatic dispatch was allowed for these cases.

| # | Input | Observed outcome | Action |
| --- | --- | --- | --- |
| 1 | 7 | wrong_key | Save 7, explain valid choices and hold. |
| 2 | No answer | no_answer | Store a null key and a distinct outcome. Hold the reservation. |
| 3 | 1, then “Actually, I will not be home” | unavailable | Withdraw confirmation and request a new date through review. |
| 4 | “Come sometime after lunch, maybe” | unclear | Do not infer 14:00. Request a specific time. |
| 5 | Change to 09:00 with all three technicians occupied | full | Preserve the old slot on hold. Offer alternatives through review. |
| 6 | Burning smell | urgent | Stop routine dispatch and prioritise the case. |
| 7 | “How much will the repair cost?” | unknown | No repair total exists. Disclose uncertainty and escalate. |
| 8 | “Do not call me again” | opt_out | Suppress phone contact. Review the existing visit without another call. |

## Ten-visit run

| Technician | 09:00 | 11:00 | 14:00 | 16:00 |
| --- | --- | --- | --- | --- |
| Asha | Ravi | Riya (waiting) | Jay (waiting) | Hold for Neel |
| Kabir | Isha | Hold for Dev | Hold for Arun | Zoya (moved) |
| Meera | Om | Hold for Tara | Dia | Open |

**7 dispatches** = 4 confirmed in place + 1 moved + 2 waiting customers. The 4 holds are excluded from the dispatch query. Maya cancelled. Zoya moved from 14:00 to 16:00. Those two changes freed the positions filled by Riya and Jay. Nila and Veer remained on the waiting list.

Isha said “पंखा नहीं चलता, मंदिर के पास, सुबह 9 बजे”. The stored extraction was

```json
{"problem":"पंखा नहीं चलता","landmark":"मंदिर के पास","slot":"09:00","intent":"visit"}
```

Om's visit fee question returned the ₹299 inspection price from P1. Neel's total repair question was escalated.

## Verification scope

17 tests passed with TEST_DB=1, including a real unique-key rejection, rollback, replay, Hindi document readback and validation of ten training examples. The deterministic pytest suite isolates logic from model variability. The eight scenarios also passed in the separate local model run. The recorded tests used native database processes. The Docker Compose launch and hosted model path were not exercised here. A pytest deprecation warning came from the installed AnyIO plugin.

The [local run summary](local-run-summary.json) records an actual model-backed confirmation and an intentionally failed malformed-input test. It contains timing and callback records only. LangSmith sharing requires an account.

## Regression run after the recorded demo

Before the trace transport update, 32 tests passed on Windows with Python 3.12, PostgreSQL 17.2 and MongoDB 8.0.13 using locally available dependencies. The rules-mode demo reproduced all eight required outcomes, seven dispatches and four holds. This run added checks for unsupported evening times, withdrawals after complete details and a hazard reported alongside an opt-out. The video shows the earlier 17-test suite.

After the update, four trace tests passed with simulated responses. They exercise Groq strict JSON requests, individual LangSmith uploads, verification of both outcomes and safe reporting of FAQ errors. Live success requires both hosted runs to pass readback.
