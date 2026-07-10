# Retail Data Analysis Chat Agent

A CLI chat agent that answers retail-analytics questions against BigQuery's
`bigquery-public-data.thelook_ecommerce` dataset. Built on LangGraph 1.x with
Gemini as the LLM. Users ask business questions in natural language ("Who are
our top 5 customers by total spend?"); the agent retrieves similar past
analyses, generates BigQuery SQL, validates and executes it with hard PII and
cost guards, and produces an executive-tone report. It also manages a personal
library of saved reports with an explicit-confirmation delete flow.

Full high-level design is in [ARCHITECTURE.md](ARCHITECTURE.md).

## What the prototype implements

Per the PRD in [test_task.md](test_task.md), the prototype fully implements the
three requirements chosen from the "at least 2" ask, plus three more in a lite
form.

| PRD requirement | Where implemented | Where tested |
|---|---|---|
| Generate & run SQL, create report | [agent/graph.py](agent/graph.py), [agent/executor.py](agent/executor.py) | [tests/test_graph_analysis.py](tests/test_graph_analysis.py) |
| **R1 Hybrid intelligence** (few-shot trios, lite) | [agent/golden.py](agent/golden.py), [agent/prompts.py](agent/prompts.py) | [tests/test_golden.py](tests/test_golden.py), [tests/test_graph_analysis.py](tests/test_graph_analysis.py) |
| **R2 Safety & PII masking** | [agent/sql_policy.py](agent/sql_policy.py), [agent/pii.py](agent/pii.py), graph wiring | [tests/test_sql_policy.py](tests/test_sql_policy.py), [tests/test_pii.py](tests/test_pii.py), [tests/test_graph_analysis.py](tests/test_graph_analysis.py) |
| **R3 High-stakes oversight** | [agent/reports.py](agent/reports.py), `manage_delete` node | [tests/test_reports.py](tests/test_reports.py), [tests/test_graph_delete.py](tests/test_graph_delete.py) |
| **R5 Resilience & self-healing** | [agent/executor.py](agent/executor.py), repair loop, [agent/llm.py](agent/llm.py) fallbacks, CLI catch-all | [tests/test_executor.py](tests/test_executor.py), [tests/test_graph_selfheal.py](tests/test_graph_selfheal.py) |
| **R7 Observability** (lite) | [agent/tracing.py](agent/tracing.py), events in every node | [tests/test_tracing.py](tests/test_tracing.py) |
| **R8 Agility** (lite) | [prompts/persona.yaml](prompts/persona.yaml) hot-reload | [tests/test_prompts.py](tests/test_prompts.py) |

## Setup

Prerequisites:
- Python 3.11+
- A GCP account (used only for billing context — the dataset is public)
- Gemini API key from https://aistudio.google.com/apikey

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
gcloud auth application-default login
cp .env.example .env   # then fill in GOOGLE_API_KEY and GOOGLE_CLOUD_PROJECT
```

## Run

```bash
python -m agent.cli --user manager_a
```

Run again as `--user manager_b` to see report ownership isolation — reports
saved by one user are invisible to another, and delete requests only target
the caller's own rows.

### Alternative: run with Docker

```bash
docker build -t retail-data-agent .
docker run -it --rm \
  --env-file .env \
  -v ~/.config/gcloud:/root/.config/gcloud:ro \
  -v retail-agent-data:/data \
  retail-data-agent --user manager_a
```

- The gcloud mount provides BigQuery Application Default Credentials created
  earlier by `gcloud auth application-default login` on the host.
- The named `retail-agent-data` volume persists saved reports, checkpoints,
  and traces between runs.
- To hot-edit the persona without rebuilding, add
  `-v "$(pwd)/prompts:/app/prompts:ro"`.

## Example session

_A live transcript will be pasted here after the smoke run (Task 16). The
tests in [tests/test_graph_analysis.py](tests/test_graph_analysis.py),
[tests/test_graph_selfheal.py](tests/test_graph_selfheal.py), and
[tests/test_graph_delete.py](tests/test_graph_delete.py) exercise every path
end-to-end against scripted LLM and BigQuery responses._

## How it works

Each user turn traverses a LangGraph state machine:

1. **route** classifies the message (analysis / schema / delete_reports / other),
   with a deterministic short-circuit to `delete_reports` when the message
   contains both "delete" and "report(s)" — destructive-op routing never
   depends on LLM judgement.
2. **retrieve** finds up to `k=3` similar past analyses ("golden trios":
   question + SQL + analyst framing) via a lexical Jaccard score over
   [golden/*.json](golden/).
3. **generate_sql** prompts Gemini with the schema, the trios as few-shot
   examples, and any repair feedback from a prior attempt.
4. **validate** parses the SQL with sqlglot and rejects it if it is not a
   single SELECT, references a disallowed table, mentions a PII column, uses
   `SELECT *`, or leaves LIMIT unspecified. A LIMIT is injected when missing.
5. **execute** runs the SQL via BigQuery with a bytes-billed cap and a
   timeout. Results are masked (PII columns dropped, in-cell emails/phones
   scrubbed) *before* they enter the state machine.
6. **write_report** re-loads [prompts/persona.yaml](prompts/persona.yaml)
   from disk on every turn (edit and see the next turn respect it) and asks
   Gemini to write the report from the masked rows.

Any BigQuery error or policy violation loops back to `generate_sql` with the
error message as feedback, up to `MAX_REPAIR_ATTEMPTS=2` extra attempts. On
give-up, the agent returns a graceful message rather than crashing.

Every turn writes one JSONL line per node decision to `traces/YYYYMMDD.jsonl`
under a single `trace_id`. Grep a `trace_id` to see exactly what the agent
did and why.

## Safety model

Four layers, all deterministic — none depend on prompt instructions:

| Layer | What it does | Where |
|---|---|---|
| 0 (production only) | GCP IAM restricts the service account to `bigquery.jobUser` on the dataset — the credential physically can't touch anything else | ARCHITECTURE §5-R2 |
| 1 pre-execution | sqlglot AST guard: SELECT only, allowlisted tables, PII column blocklist, no `SELECT *`, LIMIT enforced | [agent/sql_policy.py](agent/sql_policy.py) |
| 2 post-execution | Drop PII columns from the DataFrame, scrub emails/phones inside free-text cells — happens before the report LLM sees the data | [agent/pii.py](agent/pii.py) |
| 3 output gate | Regex scrub of the final message text — catches anything the report LLM might have echoed from a jailbroken prompt | [agent/pii.py](agent/pii.py) |

Destructive report-management follows three rules:
- Ownership is in every SQL WHERE clause; no code path can touch another
  user's rows.
- The user must type the exact phrase `delete <n> report(s)` to confirm —
  "yes" or "ok" cancels.
- Deletes are soft (`deleted_at` timestamp) and logged to an `audit_log`
  table, restorable for 30 days.

## Testing

Everything is offline. No test calls any network service — all LLM and
BigQuery interactions are behind dependency-injected fakes.

```bash
pytest
```

The three graph test files cover:
- [tests/test_graph_analysis.py](tests/test_graph_analysis.py) — the happy
  paths (analysis, schema Q, out-of-scope) and the PII-defense-in-depth
  guarantee (a jailbroken report LLM cannot leak an email that slipped past
  layer 1).
- [tests/test_graph_selfheal.py](tests/test_graph_selfheal.py) — R5: one
  repair on BigQuery error, policy-violation repair without executing,
  bounded give-up after `MAX_REPAIR_ATTEMPTS`, empty-result single retry
  then honest "no data" report.
- [tests/test_graph_delete.py](tests/test_graph_delete.py) — R3: preview
  with owner-scoped titles, strict confirmation phrase, ownership isolation,
  cancel path, no-matches short-circuit.

## Production design

This is the vertical slice of the design in [ARCHITECTURE.md](ARCHITECTURE.md).
Every prototype stand-in has a documented production replacement behind the
same interface: SQLite → Cloud SQL for the reports library and LangGraph
checkpoints, local JSON files → GCS + BigQuery `VECTOR_SEARCH` for the golden
trios, JSONL files → LangSmith for tracing, `.env` → Secret Manager for
credentials. See §8 of the architecture doc for the full mapping table.
