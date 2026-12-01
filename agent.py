import json
import operator
import os
from datetime import date
from typing import Annotated, Literal

from dotenv import load_dotenv
from langchain_community.tools import DuckDuckGoSearchRun
from langchain_core.messages import AnyMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from flights import search_flights

load_dotenv()

search_tool = DuckDuckGoSearchRun()
tools = [search_tool, search_flights]
tools_by_name = {tool.name: tool for tool in tools}

model = ChatOpenAI(
    model="gpt-4o",
    temperature=0,
    max_tokens=1024,
    max_retries=6,  # back off and retry on rate limits (429) and transient errors
    api_key=os.getenv("OPENROUTER_API_KEY"),
    base_url="https://openrouter.ai/api/v1",
)
model_with_tools = model.bind_tools(tools)


class MessagesState(TypedDict):
    messages: Annotated[list[AnyMessage], operator.add]


def system_prompt() -> str:
    """Built on every call so the date is always today's."""
    today = date.today()
    return (
        "You are a helpful travel assistant. "
        f"Today is {today.strftime('%A')} {today.isoformat()}; use it to resolve relative dates "
        "such as 'next Friday'. "
        "Use the search_flights tool for flight options, times and prices. "
        "Use the web search tool for other current information."
    )


def llm_call(state: MessagesState) -> dict:
    """Call the LLM with the current messages and available tools."""
    return {"messages": [model_with_tools.invoke([SystemMessage(content=system_prompt())] + state["messages"])]}


def tool_node(state: MessagesState) -> dict:
    """Execute tool calls from the last message. Failures go back to the model as results."""
    result = []
    for tool_call in state["messages"][-1].tool_calls:
        tool = tools_by_name.get(tool_call["name"])
        if tool is None:
            observation = {
                "status": "error",
                "error_code": "UNKNOWN_TOOL",
                "message": f"There is no tool named {tool_call['name']}.",
            }
        else:
            try:
                observation = tool.invoke(tool_call["args"])
            except Exception as exc:
                observation = {"status": "error", "error_code": type(exc).__name__, "message": str(exc)}
        # A ToolMessage's content must be text, so structured results are sent as JSON.
        content = observation if isinstance(observation, str) else json.dumps(observation)
        result.append(ToolMessage(content=content, tool_call_id=tool_call["id"], name=tool_call["name"]))
    return {"messages": result}


def should_continue(state: MessagesState) -> Literal["tool_node", "__end__"]:
    """Determine whether to continue to tool execution or end."""
    last_message = state["messages"][-1]
    if last_message.tool_calls:
        return "tool_node"
    return END


def build_agent():
    graph_builder = StateGraph(MessagesState)

    graph_builder.add_node("llm_call", llm_call)
    graph_builder.add_node("tool_node", tool_node)

    graph_builder.add_edge(START, "llm_call")
    graph_builder.add_conditional_edges("llm_call", should_continue, ["tool_node", END])
    graph_builder.add_edge("tool_node", "llm_call")

    # The checkpointer saves each conversation's messages under its thread_id, so a later
    # request with the same thread_id continues the conversation instead of starting over.
    agent = graph_builder.compile(checkpointer=MemorySaver())
    return agent
