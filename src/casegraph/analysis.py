"""Shared full-case entry point: local coordinator by default, explicit rules/Claude alternatives."""
from __future__ import annotations

import os
import time
from datetime import date
from pathlib import Path

from casegraph.llm import LLMClient, LLMUnavailable, load_env


class _LocalDeadline:
    def __init__(self, client):
        self.client = client
        self.expires = time.monotonic() + float(os.environ.get("CASEGRAPH_LOCAL_CASE_TIMEOUT", "120"))

    def __getattr__(self, name):
        return getattr(self.client, name)

    def _check(self):
        if time.monotonic() >= self.expires:
            raise LLMUnavailable("Local case time budget exceeded; continue with deterministic rules")

    def tool_turn(self, *args, **kwargs):
        self._check()
        return self.client.tool_turn(*args, **kwargs)

    def json_call(self, *args, **kwargs):
        self._check()
        return self.client.json_call(*args, **kwargs)


def default_engine() -> str:
    load_env()
    if os.environ.get("CASEGRAPH_LLM_MODE") == "off":
        return "rules"
    engine = os.environ.get("CASEGRAPH_ANALYSIS_ENGINE", "local")
    if engine not in {"local", "rules", "claude"}:
        raise ValueError("CASEGRAPH_ANALYSIS_ENGINE must be local, rules or claude")
    return engine


def run_analysis(case: dict, engine: str | None = None, client=None, emit=None):
    from casegraph import privacy
    from casegraph.coordinator import coordinate
    from casegraph.extract.incremental import extract_cached_case
    from casegraph.pipeline import Options, run_case
    engine = engine or default_engine()
    if engine not in {"rules", "local", "claude"}:
        raise ValueError("engine must be local, rules or claude")
    folder, day = Path(case["docs_dir"]), date.fromisoformat(case["case_date"])
    if engine == "rules":
        return run_case(case["case_id"], folder, day, Options(system="B3"),
                        extractions=extract_cached_case(case["case_id"], folder), emit=emit)
    if engine == "claude":
        allowed, why = privacy.llm_allowed(case)
        if not allowed:
            raise ValueError(why)
    client = client or LLMClient(mode="local" if engine == "local" else "live")
    if engine == "local" and client.mode != "local":
        raise ValueError("Local analysis requires a local client; no external fallback is permitted")
    if engine == "local":
        client = _LocalDeadline(client)
    stream: list[dict] = []                          # the run in the order it happened, also kept for the replay

    def send(event):
        stream.append(event)
        if emit:
            emit(event)

    def forward(step):
        step = dict(step)
        for e in step.pop("_events", []):            # the agents behind the tool, before the tool's own line
            send(e if isinstance(e, dict) else dict(e))
        for activity in step.get("assistant_activity", []):
            send({"t": 0, "agent": {"extraction": "extract", "investigator": "investigate", "critic": "criticize", "reporter": "report"}[activity["assistant"]],
                  "kind": "assistant_call", "text": assistant_text(activity), "data": activity})
        send({"t": 0, "agent": "coordinate", "kind": "tool", "text": step["observation"], "data": step})
    out = coordinate(case["case_id"], folder, day, case=case, policy="llm", client=client,
                     ai_reader=True, specialists=True, emit=forward)
    result = out.pop("_result")
    if result is None or out["final"] is None:
        # Empty/damaged files must produce an explicit incomplete result, never a clear outcome.
        result = run_case(case["case_id"], folder, day, Options(system="B3"))
        result.routing = "request_evidence"
    else:
        result.routing = out["final"]["routing"]
    result.report["reading"] = out["reading"]
    result.report["orchestration"] = out
    result.llm = {"mode": client.mode, "model": client.model,
                  "calls": client.usage.calls + client.usage.replayed,
                  "live_calls": client.usage.calls, "replayed_calls": client.usage.replayed,
                  "coordinator_live_calls": client.usage.calls - sum(a["model_calls"] for a in out["assistant_activity"]),
                  "coordinator_replayed_calls": client.usage.replayed - sum(a["replayed_calls"] for a in out["assistant_activity"]),
                  "input_tokens": client.usage.input_tokens, "output_tokens": client.usage.output_tokens}
    if stream:                                       # the replay shows the same interleaved story as the live run
        result.events = stream + [{"t": 0, "agent": "intake", "kind": "done", "text": "Analiza coordonată s-a încheiat",
                                   "data": {"routing": result.routing}}]
    return result


ASSISTANT_RO = {"extraction": "citire", "investigator": "investigator", "critic": "critic", "reporter": "raportor"}


def assistant_text(activity: dict) -> str:
    """One line for the activity feed instead of the raw record (the record stays in the event's data)."""
    status = {"returned": "a răspuns", "no_model_response": "nu a primit răspuns de la model",
              "error": f"a eșuat ({activity.get('error')})"}.get(activity.get("status"), activity.get("status"))
    calls = activity.get("model_calls", 0) + activity.get("replayed_calls", 0)
    return f"Asistentul de {ASSISTANT_RO.get(activity['assistant'], activity['assistant'])} {status} · {activity.get('model') or 'fără model'} · {calls} apeluri"
