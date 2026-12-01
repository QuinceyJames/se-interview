"""User frustration evaluation.

For every traveller message traced in Phoenix, an LLM judge decides whether it expresses
frustration with what the assistant did before it. The result is attached to the LLM span
that received the message, as the annotation `user_frustration`, and rolled up to the
session as `session_frustration`.

Method
1. Read the LLM spans from Phoenix and keep, for each turn, the first model call: the one
   whose input ends with the traveller's new message. Its recorded input messages already
   hold the whole conversation so far, so nothing has to be rebuilt.
2. Split that input into the conversation before the message (traveller and assistant text,
   with tool calls shown compactly and tool payloads removed) and the message itself. A
   first message has nothing to react to, so it is not judged.
3. Judge it with a custom Phoenix ClassificationEvaluator. It receives the earlier
   conversation and the traveller's latest message separately. Its rubric follows the
   structure of Phoenix's built-in User Friction prompt, narrowed to frustration: negative
   emotion about the assistant's behaviour. Calm corrections and retries are excluded, and
   ambiguous cases default to not_frustrated.
4. Log `frustrated` (score 1) or `not_frustrated` (score 0), with the judge's explanation, on
   each judged span and on its trace (one trace per turn). A session is `frustrated` if any of its
   turns is.

Spans that already have a `user_frustration` label are skipped, so earlier results stay fixed and
a re-run only judges new traffic.

Run it with Phoenix running and traces in the project, either from the command line
(`poetry run python scripts/evaluate_frustration.py`) or through the API (`POST /evaluate`).
"""

import os
import re

import pandas as pd
from dotenv import load_dotenv
from phoenix.client import Client
from phoenix.client.types.spans import SpanQuery
from phoenix.evals import LLM, ClassificationEvaluator

load_dotenv()

PROJECT = os.getenv("PHOENIX_PROJECT_NAME", "travel-assistant")
JUDGE_MODEL = "openai/gpt-4o-mini"  # a smaller, cheaper model than the agent's, through OpenRouter

FRUSTRATION_PROMPT = """You are labelling whether the latest user message in a conversation with a travel assistant expresses frustration with the assistant.

FRUSTRATED: the message expresses negative emotion about the assistant's behaviour, such as annoyance, impatience, disappointment, sarcasm, or giving up on the assistant ("this is useless", "forget it", "I'll do it myself").

NOT_FRUSTRATED: everything else, including:
- A calm correction or clarification ("I'm flying from Toronto", "I meant the 11th")
- A calm retry or request to check again, with no negative emotion
- Answers to the assistant's questions, follow-ups, new requests, thanks

Judge only what the message expresses. Corrections and retries are not frustration unless they also carry negative emotion. If unsure, choose not_frustrated.

<conversation_before_user_message>
{conversation}
</conversation_before_user_message>

<latest_user_message>
{user_message}
</latest_user_message>

Answer frustrated or not_frustrated."""


def render(message: dict) -> str | None:
    """One readable line for a recorded message; None for system prompts and tool payloads."""
    role, content = message.get("message.role"), message.get("message.content")
    if role == "user":
        return f"User: {content}"
    if role == "assistant" and content:
        return f"Assistant: {content}"
    if role == "assistant":  # a tool call with no text
        names = re.findall(
            r"tool_call\.function\.name['\"]?\s*:\s*['\"]([\w-]+)", str(message.get("message.tool_calls"))
        )
        return f"Assistant: [called {', '.join(names) or 'a tool'}]"
    return None


def load_turns(client: Client) -> pd.DataFrame:
    """One row per traveller message: the first model call of each turn."""
    spans = client.spans.get_spans_dataframe(
        # A failed call has no reply for the traveller to react to.
        query=SpanQuery().where("span_kind == 'LLM' and status_code != 'ERROR'"),
        project_name=PROJECT,
        limit=10000,
        timeout=60,
    )
    columns = ["span_id", "trace_id", "session_id", "turn", "conversation", "user_message"]
    if spans.empty:  # no traffic in the project yet
        return pd.DataFrame(columns=columns)
    rows = []
    for span_id, trace_id, session_id, messages in zip(
        spans["context.span_id"],
        spans["context.trace_id"],
        spans["attributes.session.id"],
        spans["attributes.llm.input_messages"],
        strict=True,
    ):
        messages = list(messages) if isinstance(messages, (list, tuple)) else []
        if not messages or messages[-1].get("message.role") != "user":
            continue  # a later call in the same turn: its input ends with a tool result
        rows.append(
            {
                "span_id": span_id,
                "trace_id": trace_id,
                "session_id": session_id,
                "turn": sum(m.get("message.role") == "user" for m in messages),
                "conversation": "\n".join(line for line in map(render, messages[:-1]) if line),
                "user_message": messages[-1].get("message.content"),
            }
        )
    return pd.DataFrame(rows, columns=columns).sort_values(["session_id", "turn"]).reset_index(drop=True)


def existing_labels(client: Client, span_ids: list[str]) -> pd.DataFrame:
    """user_frustration labels already attached to these spans, one row per span."""
    if not span_ids:
        return pd.DataFrame(columns=["span_id", "label", "score"])
    found = client.spans.get_span_annotations_dataframe(
        span_ids=span_ids, project_identifier=PROJECT, include_annotation_names=["user_frustration"]
    )
    if found.empty:
        return pd.DataFrame(columns=["span_id", "label", "score"])
    return pd.DataFrame(
        {
            "span_id": found.index,
            "label": found["result.label"].values,
            "score": found["result.score"].values,
        }
    ).drop_duplicates("span_id")


def evaluate_new_turns() -> dict:
    """Judge every turn without a label yet; return a summary and the new results."""
    client = Client()  # Phoenix at http://localhost:6006 by default
    turns = load_turns(client)
    judgeable = turns[turns.turn > 1]  # a first message has no assistant behaviour to react to
    already = existing_labels(client, list(judgeable.span_id))
    to_judge = judgeable[~judgeable.span_id.isin(already.span_id)]  # only spans without a label yet
    if to_judge.empty:
        return {
            "already_judged": len(already),
            "newly_judged": 0,
            "newly_frustrated": 0,
            "sessions_updated": 0,
            "results": [],
        }

    openrouter = {"api_key": os.getenv("OPENROUTER_API_KEY"), "base_url": "https://openrouter.ai/api/v1"}
    judge = ClassificationEvaluator(
        name="user_frustration",
        llm=LLM(provider="openai", model=JUDGE_MODEL, sync_client_kwargs=openrouter, async_client_kwargs=openrouter),
        prompt_template=FRUSTRATION_PROMPT,
        choices={"frustrated": 1.0, "not_frustrated": 0.0},
        temperature=0.0,
        max_tokens=400,
    )

    results = []
    for row in to_judge.itertuples():
        score = judge.evaluate(
            {
                "conversation": row.conversation,
                "user_message": row.user_message,
            }
        )[0]
        results.append(
            {"span_id": row.span_id, "label": score.label, "score": score.score, "explanation": score.explanation}
        )
    results = to_judge.merge(pd.DataFrame(results), on="span_id")

    # Attach one annotation to each newly judged span.
    client.spans.log_span_annotations_dataframe(
        dataframe=results.set_index("span_id")[["label", "score", "explanation"]],
        annotation_name="user_frustration",
        annotator_kind="LLM",
        sync=True,
    )

    # Attach the same result to the turn's trace (each trace is one turn), so it also shows in the
    # Traces tab, which displays trace-level annotations rather than those on inner spans.
    client.traces.log_trace_annotations_dataframe(
        dataframe=results.set_index("trace_id")[["label", "score", "explanation"]],
        annotation_name="user_frustration",
        annotator_kind="LLM",
        sync=True,
    )

    # Roll up the sessions that gained new labels, counting their earlier labels too:
    # a session is frustrated if any of its turns is.
    all_labels = pd.concat([results[["span_id", "score"]], already[["span_id", "score"]]])
    labelled = judgeable.merge(all_labels, on="span_id")
    labelled = labelled[labelled.session_id.isin(results.session_id)]
    sessions = labelled.groupby("session_id").agg(
        score=("score", "max"), turns=("score", "size"), frustrated_turns=("score", "sum")
    )
    sessions["label"] = sessions["score"].map({1.0: "frustrated", 0.0: "not_frustrated"})
    sessions["explanation"] = [
        f"{int(s.frustrated_turns)} of {int(s.turns)} judged turns frustrated" for s in sessions.itertuples()
    ]
    client.sessions.log_session_annotations_dataframe(
        dataframe=sessions[["label", "score", "explanation"]],
        annotation_name="session_frustration",
        annotator_kind="LLM",
        sync=True,
    )

    return {
        "already_judged": len(already),
        "newly_judged": len(results),
        "newly_frustrated": int(results.score.sum()),
        "sessions_updated": len(sessions),
        "results": results[["session_id", "turn", "user_message", "label", "explanation"]].to_dict("records"),
    }
