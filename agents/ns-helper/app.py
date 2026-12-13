"""ns-helper: a read-only helper agent for one team namespace.

It answers questions such as "what is failing in my namespace?" using two tools that
read pods and Warning events through the pod's own ServiceAccount. It can read only
the namespace it runs in.

The model is any OpenAI-compatible endpoint (llama.cpp today, the gateway later):
change LLM_BASE_URL, nothing else.
"""
import os
from functools import lru_cache

from fastapi import FastAPI, HTTPException
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

NAMESPACE = os.getenv("POD_NAMESPACE", "default")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://llm-cpu.ai-inference.svc.cluster.local:8000/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen3-4b")
LLM_API_KEY = os.getenv("LLM_API_KEY", "not-needed")
GIT_SHA = os.getenv("GIT_SHA", "dev")
MAX_PODS = int(os.getenv("MAX_PODS", "25"))
MAX_EVENTS = int(os.getenv("MAX_EVENTS", "10"))

# Kept short on purpose: the model has 8K of context per conversation.
SYSTEM_PROMPT = (
    f"You are a Kubernetes helper for the namespace '{NAMESPACE}'. "
    "Use the tools to look at the namespace before you answer; never guess. "
    "Answer in at most five short lines. Name the affected pod and the reason. "
    "If nothing is wrong, say so. You can only read; you cannot change anything."
)


@lru_cache
def _core():
    """Kubernetes API client, created on first use with the pod's ServiceAccount."""
    from kubernetes import client, config

    config.load_incluster_config()
    return client.CoreV1Api()


@tool
def list_pods() -> str:
    """List the pods in the team namespace with phase, ready containers, restarts and failure reason."""
    try:
        pods = _core().list_namespaced_pod(NAMESPACE, limit=MAX_PODS).items
    except Exception as exc:  # the model should see the error, not a stack trace
        return f"ERROR: could not list pods: {type(exc).__name__}: {exc}"[:400]
    if not pods:
        return f"No pods in namespace {NAMESPACE}."
    lines = []
    for pod in pods:
        statuses = pod.status.container_statuses or []
        ready = sum(1 for c in statuses if c.ready)
        restarts = sum(c.restart_count for c in statuses)
        reason = ""
        for c in statuses:
            if c.state and c.state.waiting and c.state.waiting.reason:
                reason = c.state.waiting.reason
            elif c.state and c.state.terminated and c.state.terminated.reason:
                reason = c.state.terminated.reason
        line = (
            f"{pod.metadata.name} phase={pod.status.phase} "
            f"ready={ready}/{len(pod.spec.containers)} restarts={restarts}"
        )
        lines.append(line + (f" reason={reason}" if reason else ""))
    return "\n".join(lines)


@tool
def recent_warnings() -> str:
    """List the most recent Warning events in the team namespace: which object, the reason and the message."""
    try:
        events = _core().list_namespaced_event(
            NAMESPACE, field_selector="type=Warning", limit=200
        ).items
    except Exception as exc:
        return f"ERROR: could not list events: {type(exc).__name__}: {exc}"[:400]
    if not events:
        return f"No Warning events in namespace {NAMESPACE}."
    events.sort(
        key=lambda e: e.last_timestamp or e.event_time or e.metadata.creation_timestamp,
        reverse=True,
    )
    lines = []
    for e in events[:MAX_EVENTS]:
        obj = e.involved_object
        message = (e.message or "").replace("\n", " ")[:160]
        lines.append(f"{obj.kind}/{obj.name} {e.reason}: {message} (x{e.count or 1})")
    return "\n".join(lines)


TOOLS = [list_pods, recent_warnings]


@lru_cache
def _agent():
    model = ChatOpenAI(
        model=LLM_MODEL,
        base_url=LLM_BASE_URL,
        api_key=LLM_API_KEY,
        temperature=0,
        timeout=300,  # CPU inference is slow; first turn can take tens of seconds
        max_retries=1,
    )
    return create_agent(model, tools=TOOLS, system_prompt=SYSTEM_PROMPT)


def run_agent(question: str) -> dict:
    """Run one question through the agent loop and return the answer and the tools it used."""
    result = _agent().invoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"recursion_limit": 10},  # hard stop if the model keeps calling tools
    )
    messages = result["messages"]
    answer = messages[-1].content
    if not isinstance(answer, str):
        answer = str(answer)
    tools_used = [m.name for m in messages if getattr(m, "type", "") == "tool"]
    return {"answer": answer, "tools_used": tools_used}


api = FastAPI(title="ns-helper")


class Ask(BaseModel):
    question: str


@api.get("/healthz")
def healthz() -> dict:
    return {
        "status": "ok",
        "agent": "ns-helper",
        "namespace": NAMESPACE,
        "model": LLM_MODEL,
        "version": GIT_SHA,
    }


@api.post("/invoke")
def invoke(body: Ask) -> dict:
    try:
        return run_agent(body.question)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"{type(exc).__name__}: {exc}"[:500])
