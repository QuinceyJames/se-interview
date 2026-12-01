# LangGraph Agent with Web Search

A simple LangGraph agent that can search the web using DuckDuckGo, exposed via a FastAPI server.

## Prerequisites

- Python 3.11+
- [Poetry](https://python-poetry.org/docs/#installation)
- [OpenRouter](https://openrouter.ai/) API key (the agent calls GPT-4o through OpenRouter's OpenAI-compatible API)

## Setup

1. Install dependencies:

```bash
poetry install
```

2. Create a `.env` file from the example:

```bash
cp .env.example .env
```

3. Add your OpenRouter API key to the `.env` file:

```
OPENROUTER_API_KEY=your_actual_api_key
```

## Running Phoenix

The agent sends traces to [Arize Phoenix](https://arize.com/docs/phoenix). Start it locally before the API:

```bash
uvx arize-phoenix serve
# or: docker run -p 6006:6006 -p 4317:4317 arizephoenix/phoenix:latest
```

Open http://localhost:6006. Traces appear in the `travel-assistant` project. To send them elsewhere, set
`PHOENIX_COLLECTOR_ENDPOINT`.

## Running the API

Start the FastAPI server:

```bash
poetry run uvicorn api:app
```

The API will be available at `http://localhost:8000`.

## Sending test queries

With Phoenix and the API running, send a varied set of ten travel questions, one after another:

```bash
poetry run python scripts/send_queries.py            # ten general travel questions
poetry run python scripts/send_queries.py flights    # flight search questions
poetry run python scripts/send_queries.py conversations  # multi-turn conversations, one session each
```

Each question becomes one trace in the `travel-assistant` project.

## API Endpoints

### POST /chat

Send a message to the agent and receive a response.

Omit `session_id` to start a new conversation. The response returns one; send it back to continue
the conversation. `user_id` is optional.

**Request:**

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Find me a flight to Lisbon next Friday", "user_id": "demo"}'
```

**Response:**

```json
{
  "response": "Where will you be flying from? ...",
  "session_id": "3f2b6c1e-..."
}
```

**Continue the conversation:**

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "From Toronto", "session_id": "3f2b6c1e-...", "user_id": "demo"}'
```

### GET /health

Health check endpoint.

```bash
curl http://localhost:8000/health
```


## Project Structure

```
se-interview/
├── pyproject.toml   # Poetry dependencies
├── .env.example     # Environment variable template
├── README.md        # This file
├── agent.py         # LangGraph agent implementation
├── flights.py       # search_flights tool: schema, inventory, structured results
├── scripts/
│   └── send_queries.py  # Sends ten test questions to the API
└── api.py           # FastAPI server
```

## Tools

| Tool | Use | Output |
|---|---|---|
| `duckduckgo_search` | General, current travel information from the web | Text snippets |
| `search_flights` (`flights.py`) | Flight options, times and prices between two airports on a date | Structured JSON |

### `search_flights` design

- **Typed input.** A Pydantic schema (`FlightSearchInput`) defines `origin`, `destination` (IATA codes),
  `departure_date` (YYYY-MM-DD) and an optional `max_price_usd`. LangChain turns it into the JSON schema
  the model sees, so the model knows what to pass.
- **Structured output.** Every call returns a `FlightSearchResult`: a `status` of `ok`, `no_results` or
  `error`, the `query` that ran, `offers` sorted by price, and an `error_code` and `message` on failure.
- **Errors as data.** Unknown airports, invalid or past dates, and routes with no flights come back as
  results the model can explain (`UNKNOWN_AIRPORT` lists the supported airports), not exceptions.
  `tool_node` in `agent.py` does the same for any tool that raises, so one failed tool call no longer
  fails the whole request.
- **Offline, deterministic inventory.** Eight airports and sixteen routes with realistic flying times.
  Results are seeded by the search, so the same search always returns the same flights. This keeps
  demos and evaluations reproducible without a flight API key; the tool's contract is the same as a
  real integration's.

The system prompt now includes today's date, so relative dates such as "next Friday" resolve against
the real calendar.

## Conversations and sessions

- **Memory.** The graph is compiled with a LangGraph checkpointer (`MemorySaver`) that stores each
  conversation's messages under a `thread_id`. Each request sends only the new message; the
  checkpointer supplies the history.
- **Sessions in Phoenix.** `api.py` wraps each request in OpenInference's `using_attributes`, which tags
  every span with `session.id` and `user.id`. Phoenix groups a conversation's traces into one session.
- **One id for both.** The same `session_id` is the LangGraph `thread_id` and the Phoenix `session.id`,
  so a session in Phoenix always shows exactly the history the model saw.
- **Limitation.** `MemorySaver` keeps conversations in the server process: they are lost on restart and
  not shared between servers. Production would use a database-backed checkpointer (for example
  Postgres) with a retention policy. Do not run the API with `--reload` during a demo.

## How It Works

1. The agent receives a user message via the `/chat` endpoint
2. It calls GPT-4o with the message and available tools (web search and flight search)
3. If the LLM decides to search, it executes the search and feeds results back
4. The loop continues until the LLM provides a final response
5. The response is returned to the user
