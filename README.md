# Travel Assistant: a LangGraph agent traced and evaluated with Arize Phoenix

A travel assistant built on the starter LangGraph agent. It searches flights and the web, remembers the
conversation, and is instrumented end to end with [Arize Phoenix](https://arize.com/docs/phoenix). Every
conversation is traced, every traveller reply is checked for frustration by an LLM judge, and frustrated
moments are collected into a Phoenix dataset.

## What was added to the starter

| Area | Change |
|---|---|
| Model access | GPT-4o through OpenRouter's OpenAI-compatible API |
| New tool | `search_flights`: typed input, structured output, errors returned as data |
| Prompt | A travel system prompt that includes today's date |
| Robustness | Tool failures come back to the model as results; model calls retry on rate limits |
| Memory | Multi-turn conversations with a LangGraph checkpointer |
| Observability | OpenInference auto-instrumentation to Phoenix, with sessions and users |
| Evaluation | A user frustration evaluation attached to each turn's span, rolled up to sessions |
| Dataset | `frustrated-interactions`, built in Phoenix from the evaluation results |

## Architecture

```
POST /chat {message, session_id?, user_id?}   or   POST /conversation {messages[], ...}
     │   (every span tagged with session.id and user.id)
     ▼
LangGraph:  START ─► llm_call ──tool calls?──► tool_node ─┐
                       ▲            │ no                  │
                       │            ▼                     │
                       │           END                    │
                       └──────────────────────────────────┘
                     (MemorySaver checkpointer, thread_id = session_id)

Tools:  search_flights     offline flight inventory: typed, structured, deterministic
        duckduckgo_search  general travel information from the web
```

- **`llm_call`** sends the system prompt, the conversation so far and the tool schemas to GPT-4o. The model
  either answers or asks for one or more tool calls.
- **`tool_node`** runs each requested tool and returns the result to the model as a `ToolMessage`.
- **`should_continue`** loops back to the model after tools run, and ends when the model answers without
  a tool call.

## Tools

| Tool | Use | Output |
|---|---|---|
| `duckduckgo_search` | General, current travel information from the web | Text snippets |
| `search_flights` (`flights.py`) | Flight options, times and prices between two airports on a date | Structured JSON |

### `search_flights` design decisions

- **Typed input.** A Pydantic schema (`FlightSearchInput`) defines `origin` and `destination` (IATA codes),
  `departure_date` (YYYY-MM-DD) and an optional `max_price_usd`. LangChain turns it into the JSON schema
  the model sees with every call, so field descriptions guide how the model fills them in.
- **Structured output.** Every call returns a `FlightSearchResult`: a `status` of `ok`, `no_results` or
  `error`, the `query` that ran, `offers` sorted by price, and an `error_code` and `message` on failure.
- **Errors as data.** Unknown airports, invalid or past dates, and routes with no flights come back as
  results the model can explain (`UNKNOWN_AIRPORT` lists the supported airports) instead of exceptions.
  `tool_node` does the same for any tool that raises, so one failed tool call no longer fails the request.
- **Offline, deterministic inventory.** Eight airports and sixteen routes with realistic flying times,
  seeded by the search, so the same search always returns the same flights. Demos and evaluations are
  reproducible without a flight API key, and the tool's contract matches a real integration's.
- **Today's date in the prompt.** Early traces showed the model searching for "October 2023" exchange
  rates. The system prompt now states today's date, so relative dates such as "next Friday" resolve.

## Observability

- **Instrumentation.** `api.py` calls `phoenix.otel.register(project_name=..., auto_instrument=True)`
  (project `travel-assistant`, or `PHOENIX_PROJECT_NAME`) before the agent is built. That enables the OpenInference LangChain
  instrumentor, which records every LangGraph step, LLM call and tool call as an OpenTelemetry span.
  The agent code is unchanged by it.
- **OpenTelemetry and OpenInference.** OpenTelemetry is the open standard for recording and sending
  traces (sent here over OTLP to Phoenix). OpenInference is Arize's open-source set of conventions on
  top of it for AI applications: span kinds such as LLM, TOOL and AGENT, and attributes such as prompts,
  tool calls and token counts.
- **Traces and spans.** A trace is one request, here one turn of a conversation. A span is one timed step
  inside it: a graph step, a model call or a tool call. Spans nest into a tree.
- **Sessions and users.** Each request runs inside OpenInference's `using_attributes`, which tags every
  span with `session.id` and `user.id`, so Phoenix groups a conversation's traces into one session. The
  same id is the LangGraph `thread_id`, so a session in Phoenix always shows the history the model saw.

## Evaluation methodology

**Question.** Did the traveller's message express frustration with what the assistant did before it?

**Unit.** One traveller message, judged on the first model call of its turn: the `ChatOpenAI` span whose
input ends with that message. Phoenix's User Friction docs point to LLM spans "that preserve multi-turn
conversation history", and this span's recorded input messages already hold the whole conversation, so
nothing is rebuilt and no custom span is needed. Frustration is a reaction, so the message is judged
together with what came before it (traveller and assistant text, tool calls shown compactly, tool
payloads removed). A first message has nothing to react to and is not judged, as Phoenix's docs
recommend for session-based evaluation.

**Judge.** A custom Phoenix `ClassificationEvaluator` running `gpt-4o-mini` (through OpenRouter) at
temperature 0. It receives the earlier conversation and the latest message as separate inputs, so it
cannot confuse turns.

**Rubric.** Phoenix ships a built-in `UserFrictionEvaluator`, which flags corrections, retries,
frustration and challenges as one label. The brief asks for frustration specifically, so the rubric
follows the built-in prompt's structure but narrows it:
- `frustrated`: negative emotion about the assistant's behaviour, such as annoyance, impatience,
  disappointment, sarcasm or giving up ("this is useless", "forget it").
- `not_frustrated`: everything else, explicitly including calm corrections ("I'm flying from Toronto")
  and calm retries.
- When unsure, the judge chooses `not_frustrated`, the same tie-break as Arize's built-in prompt.

A first version without the rubric labelled a calm correction as frustrated; the explicit exclusions
fixed that.

**Results attached to spans.** Each judged `ChatOpenAI` span gets the annotation `user_frustration`:
label `frustrated` or `not_frustrated`, score 1 or 0, and the judge's explanation. Each session gets
`session_frustration`, which is `frustrated` if any of its turns is.

The same label is also attached to the turn's trace (one trace per turn), so it shows in the Traces tab's
`trace annotations` column and can be filtered there with
`trace_annotations['user_frustration'].label == 'frustrated'`.

**Re-runs.** Spans that already have a `user_frustration` label are skipped, so earlier results stay fixed
and a re-run judges only new traffic.

**Results on the scripted conversations.** 7 of 15 judged turns and 4 of 8 sessions were frustrated.
Every frustrated session traces back to an assistant limitation: no flights on a route, an unsupported
airport, no booking capability, and no live exchange rates.

**Limits.**
- The traveller turns are scripted, so the run tests the agent's behaviour, not real users' phrasing.
- `not_frustrated` does not mean satisfied: a traveller who quietly leaves is never flagged.
- The judge is a model and can be wrong, and borderline messages can flip between runs. Its labels should
  be checked against human labels on a sample (Phoenix supports human annotations on the same spans)
  before the numbers are trusted.
- Because the label sits on a model-call span, each dataset example carries the full conversation and
  the tool definitions, so examples can be replayed in the Playground or used in experiments.

## Setup

Requirements: Python 3.11 to 3.14, [Poetry](https://python-poetry.org/docs/#installation), and an
[OpenRouter](https://openrouter.ai/) API key.

```bash
poetry install
cp .env.example .env    # then set OPENROUTER_API_KEY
```

### Run Phoenix

```bash
uvx arize-phoenix serve
# or: docker run -p 6006:6006 -p 4317:4317 arizephoenix/phoenix:latest
```

Open http://localhost:6006. Traces go to the `travel-assistant` project. To use another project, set
`PHOENIX_PROJECT_NAME` in `.env` and restart the API; the frustration judge reads the same variable, so
labels go to the same project. `PHOENIX_COLLECTOR_ENDPOINT` changes where traces are sent.

### Run the API

```bash
poetry run uvicorn api:app
```

Do not use `--reload` during a demo: conversation memory is in-process and is lost on restart.

## Reproduce the traces, evaluation and dataset

```bash
# 1. Send traffic (each question or turn becomes one trace)
poetry run python scripts/send_queries.py                # ten varied single questions
poetry run python scripts/send_queries.py flights        # flight search questions
poetry run python scripts/send_queries.py conversations  # eight multi-turn conversations, one session each

# 2. Frustration evaluation, attached to the spans and sessions (or POST /evaluate)
poetry run python scripts/evaluate_frustration.py

# 3. Export the spans with the Phoenix CLI (annotations included)
mkdir -p exports && npx -y @arizeai/phoenix-cli span list exports/spans.json \
  --endpoint http://localhost:6006 --project travel-assistant --limit 5000 --include-annotations
```

`exports/spans.json` in this repository is the export from the run described above (the conversations
in `send_queries.py`). It predates the trace-level labels, so its annotations are on the spans.

### Running a conversation live

`demo.http` holds the live demo, one request per conversation, each testing something different:

| # | Tests |
|---|---|
| 1 | A missing departure city, then a correction |
| 2 | A missing date |
| 3 | An ambiguous relative date ("next Friday"), then a correction |
| 4 | A date without a year |
| 5 | An airport outside the inventory, with pushback |
| 6 | A route with no flights, a retry, then giving up |
| 7 | A budget the inventory can't meet |
| 8 | A request the agent can't fulfil (booking) |
| 9 | Live data with no tool for it (currency) |
| 10 | A happy path with a follow-up that relies on memory |
| 11 | General travel questions answered by web search |
| 12 | Runs the frustration judge (`POST /evaluate`) |

In WebStorm, PyCharm or IntelliJ IDEA, press the run button beside a request. Each conversation uses its
own user id, prefixed with its number (for example `1-missing-origin`).

### Create the dataset of frustrated interactions (Phoenix UI)

1. Open the `travel-assistant` project, **Spans** tab.
2. Filter with `annotations['user_frustration'].label == 'frustrated'`.
3. Select the rows and **Add to dataset**, creating `frustrated-interactions`.

### Testing a fix (Phoenix Prompt Playground)

Open the model call that caused a problem, for example the `ChatOpenAI` span where the agent assumed a
New York departure for a traveller who never gave one, and open it in the **Playground** (Span Replay).
The replay includes the conversation and both tool definitions. Use **Compare** to run the original
system prompt (A) against a changed one (B), for example adding "If the traveller hasn't said where
they're flying from, ask for the departure city before searching. Never assume one." The Playground
needs a model provider: add OpenRouter under **Settings → AI Providers → Custom Providers** (SDK
`OpenAI`, base URL `https://openrouter.ai/api/v1`).

## API

### POST /chat

Omit `session_id` to start a conversation; the response returns one to send back with the next message.
`user_id` is optional.

```bash
curl -X POST http://localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"message": "Find me a flight to Lisbon next Friday", "user_id": "demo"}'
# {"response": "...", "session_id": "3f2b6c1e-..."}

curl -X POST http://localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"message": "From Toronto", "session_id": "3f2b6c1e-...", "user_id": "demo"}'
```

### POST /conversation

Sends several messages in order within one conversation and returns every reply. Each message is still
its own trace in Phoenix, in one session.

```bash
curl -X POST http://localhost:8000/conversation -H "Content-Type: application/json" \
  -d '{"messages": ["Find me a flight to Lisbon next Friday", "From Toronto"], "user_id": "demo"}'
# {"session_id": "...", "exchanges": [{"message": "...", "response": "..."}, ...]}
```

### POST /evaluate

Runs the user frustration judge on every traveller message in Phoenix that has no label yet and returns
a summary with each new label and explanation. It is a demo convenience; the same code runs as
`scripts/evaluate_frustration.py`, and in production this would be a scheduled job or an online
evaluation rather than part of the assistant's API.

### GET /health

```bash
curl http://localhost:8000/health
```

## Project structure

```
se-interview/
├── agent.py                     LangGraph graph, system prompt, tool node, memory
├── flights.py                   search_flights: schema, inventory, structured results
├── api.py                       FastAPI app (/chat, /conversation, /evaluate), Phoenix registration, sessions
├── frustration.py               the user frustration judge: rubric, reading spans, logging labels
├── scripts/
│   ├── send_queries.py          single questions, flight questions and multi-turn conversations
│   └── evaluate_frustration.py  runs the judge from the command line
├── demo.http                    live demo requests, in order (JetBrains HTTP Client)
├── exports/spans.json           span export from the Phoenix CLI
├── pyproject.toml, poetry.lock  dependencies
├── poetry.toml                  keeps the virtual environment in .venv
└── .env.example                 OPENROUTER_API_KEY, PHOENIX_PROJECT_NAME
```

## Known limitations

- `MemorySaver` keeps conversations in the server process: they are lost on restart and not shared
  between servers. Production would use a database-backed checkpointer (for example Postgres) with a
  retention policy, since conversations are personal data.
- Prompts and replies are recorded in full. Before production, mask personal data with OpenInference's
  trace configuration or redact before export.
- Spans are exported one at a time (simple span processor), which keeps them in order for a demo.
  Production would use batch export.
- `tool_node` passes exception text to the model. Production would return only expected, safe error
  codes and let unexpected errors fail loudly.
- OpenRouter new accounts are limited to 20 requests per minute per model; the client retries with
  backoff and the scripts pause between messages.
