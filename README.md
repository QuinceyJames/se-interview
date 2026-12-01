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
poetry run uvicorn api:app --reload
```

The API will be available at `http://localhost:8000`.

## Sending test queries

With Phoenix and the API running, send a varied set of ten travel questions, one after another:

```bash
poetry run python scripts/send_queries.py
```

Each question becomes one trace in the `travel-assistant` project.

## API Endpoints

### POST /chat

Send a message to the agent and receive a response.

**Request:**

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What is the latest news about AI?"}'
```

**Response:**

```json
{
  "response": "Based on my search, here are the latest developments in AI..."
}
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
├── scripts/
│   └── send_queries.py  # Sends ten test questions to the API
└── api.py           # FastAPI server
```

## How It Works

1. The agent receives a user message via the `/chat` endpoint
2. It calls GPT-4o with the message and available tools (DuckDuckGo search)
3. If the LLM decides to search, it executes the search and feeds results back
4. The loop continues until the LLM provides a final response
5. The response is returned to the user
