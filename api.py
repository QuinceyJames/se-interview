import os
import uuid

from dotenv import load_dotenv
from fastapi import FastAPI
from langchain_core.messages import HumanMessage
from openinference.instrumentation import using_attributes
from phoenix.otel import register
from pydantic import BaseModel

load_dotenv()

# Send traces to Phoenix (http://localhost:6006 by default). auto_instrument=True finds the
# installed OpenInference instrumentor for LangChain, which also covers LangGraph, and turns
# every graph step, model call and tool call into a span.
tracer_provider = register(project_name=os.getenv("PHOENIX_PROJECT_NAME", "travel-assistant"), auto_instrument=True)
tracer = tracer_provider.get_tracer(__name__)

from agent import build_agent  # noqa: E402  (imported after tracing is set up)

agent = build_agent()

app = FastAPI(
    title="LangGraph Agent API",
    description="A simple API for interacting with a LangGraph agent that can search the web",
    version="0.1.0",
)


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None  # omit to start a new conversation
    user_id: str | None = None


class ChatResponse(BaseModel):
    response: str
    session_id: str  # send this back to continue the conversation


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    """Send a message to the agent and get a response. Reuse session_id to continue a conversation."""
    session_id = request.session_id or str(uuid.uuid4())
    # Every span created inside this block is tagged with session.id and user.id, so Phoenix
    # groups the conversation's traces into one session.
    with using_attributes(session_id=session_id, user_id=request.user_id or "anonymous"):
        # One readable top-level span per turn: its input is the traveller's message and its
        # output is the reply, so sessions read like a chat and evaluations get clean inputs.
        with tracer.start_as_current_span("chat_turn", openinference_span_kind="agent") as span:
            span.set_input(request.message)
            result = agent.invoke(
                {"messages": [HumanMessage(content=request.message)]},  # only the new message
                config={"configurable": {"thread_id": session_id}},  # memory: same id, same conversation
            )
            reply = result["messages"][-1].content
            span.set_output(reply)
    return ChatResponse(response=reply, session_id=session_id)


@app.get("/health")
def health():
    """Health check endpoint."""
    return {"status": "ok"}
