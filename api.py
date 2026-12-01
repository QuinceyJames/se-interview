import os
import uuid

from dotenv import load_dotenv
from fastapi import FastAPI
from langchain_core.messages import HumanMessage
from openinference.instrumentation import suppress_tracing, using_attributes
from phoenix.otel import register
from pydantic import BaseModel

load_dotenv()

# Send traces to Phoenix (http://localhost:6006 by default). auto_instrument=True finds the
# installed OpenInference instrumentor for LangChain, which also covers LangGraph, and turns
# every graph step, model call and tool call into a span.
tracer_provider = register(project_name=os.getenv("PHOENIX_PROJECT_NAME", "travel-assistant"), auto_instrument=True)

from agent import build_agent  # noqa: E402  (imported after tracing is set up)
from frustration import evaluate_new_turns  # noqa: E402

agent = build_agent()

app = FastAPI(
    title="Travel Assistant API",
    description="A LangGraph travel assistant that searches flights and the web, traced with Arize Phoenix",
    version="0.1.0",
)


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None  # omit to start a new conversation
    user_id: str | None = None


class ChatResponse(BaseModel):
    response: str
    session_id: str  # send this back to continue the conversation


def reply(message: str, session_id: str, user_id: str | None) -> str:
    """Run one traveller message through the agent within a conversation and return the reply."""
    # Every span created inside this block is tagged with session.id and user.id, so Phoenix
    # groups the conversation's traces into one session.
    with using_attributes(session_id=session_id, user_id=user_id or "anonymous"):
        result = agent.invoke(
            {"messages": [HumanMessage(content=message)]},  # only the new message
            config={"configurable": {"thread_id": session_id}},  # memory: same id, same conversation
        )
    return result["messages"][-1].content


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    """Send a message to the agent and get a response. Reuse session_id to continue a conversation."""
    session_id = request.session_id or str(uuid.uuid4())
    return ChatResponse(response=reply(request.message, session_id, request.user_id), session_id=session_id)


class ConversationRequest(BaseModel):
    messages: list[str]  # traveller messages, sent in order within one conversation
    session_id: str | None = None  # omit to start a new conversation
    user_id: str | None = None


class Exchange(BaseModel):
    message: str
    response: str


class ConversationResponse(BaseModel):
    session_id: str
    exchanges: list[Exchange]


@app.post("/conversation", response_model=ConversationResponse)
def conversation(request: ConversationRequest):
    """Send several messages in order within one conversation; each becomes its own trace."""
    session_id = request.session_id or str(uuid.uuid4())
    exchanges = [Exchange(message=m, response=reply(m, session_id, request.user_id)) for m in request.messages]
    return ConversationResponse(session_id=session_id, exchanges=exchanges)


@app.post("/evaluate")
def evaluate():
    """Run the user frustration judge on every traveller message in Phoenix that has no label yet.

    A convenience for demos: the same code runs as scripts/evaluate_frustration.py. In production
    this would be a scheduled job or an online evaluation, not part of the assistant's API.
    """
    # The judge's own model calls are not part of the assistant, so keep them out of its traces.
    with suppress_tracing():
        return evaluate_new_turns()


@app.get("/health")
def health():
    """Health check endpoint."""
    return {"status": "ok"}
