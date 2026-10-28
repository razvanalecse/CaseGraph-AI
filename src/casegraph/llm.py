"""LLM access with three modes (CASEGRAPH_LLM_MODE):

  live    call the Claude API and record every response under replay/
  local   call an open model on this machine through Ollama (free; the data never leaves the computer),
          recorded under replay/ the same way
  replay  serve recorded responses by request hash; no network (demo/offline)
  off     no LLM; callers fall back to deterministic code

Document text is always sent as untrusted data inside a delimited block. The
model has no tools that change state: it returns JSON that code validates, or,
in the coordinator's agent loop, calls tools whose preconditions code enforces.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from casegraph.config import ROOT

MODEL = os.environ.get("CASEGRAPH_MODEL", "claude-opus-5-5")
REPLAY_DIR = ROOT / "replay"
LEDGER = ROOT / "reports" / "llm_spend.json"
PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-4-5": (1.0, 5.0),
          "claude-haiku-4-5-20251001": (1.0, 5.0)}
MAX_TOKENS = 8000          # caps the cost of any single call
TOOL_MAX_TOKENS = 4000     # one agent turn: a short reason and one tool call
OLLAMA_URL = os.environ.get("CASEGRAPH_OLLAMA_URL", "http://127.0.0.1:11434")
LOCAL_MODEL = os.environ.get("CASEGRAPH_LOCAL_MODEL", "qwen3:14b")


class BudgetExceeded(RuntimeError):
    pass


def spent_usd() -> float:
    try:
        return json.loads(LEDGER.read_text())["usd"]
    except (FileNotFoundError, KeyError, json.JSONDecodeError):
        return 0.0


def _record_spend(model: str, tin: int, tout: int, agent: str = "other") -> float:
    pin, pout = PRICES.get(model, (20.0, 100.0))
    cost = (tin * pin + tout * pout) / 1e6
    data = {"usd": 0.0, "calls": 0, "input_tokens": 0, "output_tokens": 0}
    try:
        data.update(json.loads(LEDGER.read_text()))
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    data["usd"] = round(data["usd"] + cost, 5)
    data["calls"] += 1
    data["input_tokens"] += tin
    data["output_tokens"] += tout
    a = data.setdefault("by_agent", {}).setdefault(agent, {"usd": 0.0, "calls": 0, "input_tokens": 0, "output_tokens": 0})
    a["usd"] = round(a["usd"] + cost, 5)
    a["calls"] += 1
    a["input_tokens"] += tin
    a["output_tokens"] += tout
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(data, indent=1))
    return cost


def load_env(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$", line)
        if m and not line.lstrip().startswith("#"):
            os.environ.setdefault(m.group(1), m.group(2).split(" #")[0].strip())


FENCE_TAGS = ("document", "transactions", "evidence", "case", "findings")
_FENCE_RE = re.compile(r"<\s*/?\s*(?:" + "|".join(FENCE_TAGS) + r")\b[^>]*>", re.I)


def fence(text: str) -> str:
    """Untrusted text made safe to put inside a delimited block: lines that give instructions to an AI are
    replaced by a marker (see casegraph.injection), and a document that prints "</document>" (or any other
    delimiter the agents use) cannot close the block and pass the rest off as instructions."""
    from casegraph.injection import scrub
    return _FENCE_RE.sub(lambda m: m.group(0).replace("<", "‹").replace(">", "›"), scrub(str(text)))


class LLMUnavailable(RuntimeError):
    pass


@dataclass
class LLMUsage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    replayed: int = 0
    errors: list[str] = field(default_factory=list)


class LLMClient:
    def __init__(self, mode: str | None = None, model: str = MODEL, replay_dir: Path = REPLAY_DIR):
        load_env()
        self.mode = mode or os.environ.get("CASEGRAPH_LLM_MODE", "replay")
        self.model = LOCAL_MODEL if self.mode == "local" and model == MODEL else model
        self.replay_dir = replay_dir
        self.usage = LLMUsage()
        self._client = None

    def _key(self, system: str, user: str, schema: dict, images: list[bytes] = ()) -> str:
        imgs = [hashlib.sha256(b).hexdigest() for b in images]
        blob = json.dumps({"m": self.model, "s": system, "u": user, "f": schema, **({"i": imgs} if imgs else {})},
                          sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode()).hexdigest()[:32]

    def json_call(self, system: str, user: str, schema: dict, effort: str = "low", agent: str = "other",
                  images: list[bytes] = ()) -> dict:
        """One structured-output request (optionally with JPEG page images). Returns the parsed JSON."""
        if self.mode == "off":
            raise LLMUnavailable("LLM mode is off")
        key = self._key(system, user, schema, images)
        path = self.replay_dir / f"{key}.json"
        if path.exists() and self.mode in ("live", "local"):   # never pay (or wait) twice for the same request
            self.usage.replayed += 1
            return json.loads(path.read_text())["output"]
        if self.mode == "replay":
            if not path.exists():
                raise LLMUnavailable(f"no recorded response for request {key}")
            self.usage.replayed += 1
            return json.loads(path.read_text())["output"]
        if self.mode == "local":
            return self._local_json(system, user, schema, path, images)
        return self._live(system, user, schema, effort, path, agent, images)

    def _live(self, system, user, schema, effort, path: Path, agent: str = "other", images: list[bytes] = ()) -> dict:
        import anthropic
        budget = float(os.environ.get("CASEGRAPH_BUDGET_USD", "1.50"))
        pin, pout = PRICES.get(self.model, (20.0, 100.0))
        worst = ((len(user) / 2 + 1800 * len(images)) * pin + MAX_TOKENS * pout) / 1e6   # pessimistic estimate
        if spent_usd() + worst > budget:
            raise LLMUnavailable(f"budget: spent ${spent_usd():.2f} of ${budget:.2f}; call could cost up to ${worst:.2f}")
        if self._client is None:
            self._client = anthropic.Anthropic(timeout=120, max_retries=2)
        try:
            resp = self._client.beta.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": ([{"type": "image", "source": {
                    "type": "base64", "media_type": "image/jpeg", "data": base64.standard_b64encode(img).decode()}}
                    for img in images] + [{"type": "text", "text": user}]) if images else user}],
                output_config=({"effort": effort} if "haiku" not in self.model else {}) | {"format": {"type": "json_schema", "schema": schema}},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.AuthenticationError as e:
            raise LLMUnavailable("invalid API key") from e
        except anthropic.RateLimitError as e:
            raise LLMUnavailable("rate limited") from e
        except anthropic.APIStatusError as e:
            raise LLMUnavailable(f"API error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise LLMUnavailable("network error") from e
        self.usage.calls += 1
        self.usage.input_tokens += resp.usage.input_tokens
        self.usage.output_tokens += resp.usage.output_tokens
        _record_spend(self.model, resp.usage.input_tokens, resp.usage.output_tokens, agent)
        if resp.stop_reason == "refusal":
            raise LLMUnavailable("model declined the request")
        if resp.stop_reason == "max_tokens":
            raise LLMUnavailable("response truncated at max_tokens")
        text = next((b.text for b in resp.content if b.type == "text"), "")
        out = json.loads(text)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"model": resp.model, "request_id": resp._request_id, "output": out},
                                   ensure_ascii=False, indent=1))
        return out

    def tool_turn(self, system: str, tools: list[dict], messages: list[dict], effort: str = "low",
                  agent: str = "other") -> dict:
        """One turn of an agent loop with native tool use: Claude sees the conversation so far and answers with a
        tool call (or text). Returns {"content": [blocks as dicts], "stop_reason": ...}. Recorded and replayed
        like json_call, keyed on the whole conversation, so a replayed run is the same run."""
        if self.mode == "off":
            raise LLMUnavailable("LLM mode is off")
        blob = json.dumps({"m": self.model, "s": system, "t": tools, "msgs": messages}, sort_keys=True, ensure_ascii=False)
        key = hashlib.sha256(blob.encode()).hexdigest()[:32]
        path = self.replay_dir / f"{key}.json"
        if path.exists() and self.mode in ("live", "local", "replay"):
            self.usage.replayed += 1
            return json.loads(path.read_text())["output"]
        if self.mode == "replay":
            raise LLMUnavailable(f"no recorded response for request {key}")
        if self.mode == "local":
            return self._local_turn(system, tools, messages, path)
        import anthropic
        budget = float(os.environ.get("CASEGRAPH_BUDGET_USD", "1.50"))
        pin, pout = PRICES.get(self.model, (20.0, 100.0))
        worst = ((len(blob) / 2) * pin + TOOL_MAX_TOKENS * pout) / 1e6         # pessimistic, ignores the cache discount
        if spent_usd() + worst > budget:
            raise LLMUnavailable(f"budget: spent ${spent_usd():.2f} of ${budget:.2f}; turn could cost up to ${worst:.2f}")
        if self._client is None:
            self._client = anthropic.Anthropic(timeout=120, max_retries=2)
        try:
            resp = self._client.beta.messages.create(
                model=self.model, max_tokens=TOOL_MAX_TOKENS, system=system, tools=tools, messages=messages,
                tool_choice={"type": "auto", "disable_parallel_tool_use": True},     # one step at a time, each one audited
                output_config={"effort": effort}, cache_control={"type": "ephemeral"},  # the growing history is cached
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            )
        except anthropic.AuthenticationError as e:
            raise LLMUnavailable("invalid API key") from e
        except anthropic.RateLimitError as e:
            raise LLMUnavailable("rate limited") from e
        except anthropic.APIStatusError as e:
            raise LLMUnavailable(f"API error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise LLMUnavailable("network error") from e
        u = resp.usage
        tin = u.input_tokens + 1.25 * (u.cache_creation_input_tokens or 0) + 0.1 * (u.cache_read_input_tokens or 0)
        self.usage.calls += 1
        self.usage.input_tokens += u.input_tokens
        self.usage.output_tokens += u.output_tokens
        _record_spend(self.model, round(tin), u.output_tokens, agent)
        if resp.stop_reason == "refusal":
            raise LLMUnavailable("model declined the request")
        if resp.stop_reason == "max_tokens":
            raise LLMUnavailable("response truncated at max_tokens")
        out = {"content": [b.model_dump(mode="json", exclude_none=True) for b in resp.content], "stop_reason": resp.stop_reason}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"model": resp.model, "request_id": resp._request_id, "output": out},
                                   ensure_ascii=False, indent=1))
        return out

    # ---------------------------------------------------------------- local open model (Ollama)

    def _ollama(self, body: dict) -> dict:
        import urllib.error
        import urllib.request
        body = body | {"model": self.model, "stream": False,
                       "options": {"temperature": 0, "seed": 7, "num_ctx": 16384,
                                   "num_predict": int(os.environ.get("CASEGRAPH_LOCAL_MAX_TOKENS", "2048"))}}   # as repeatable as the model allows
        if self.model.startswith("qwen3"):                     # one short decision per turn: no long hidden reasoning
            body["think"] = os.environ.get("CASEGRAPH_LOCAL_THINK", "0") == "1"
        req = urllib.request.Request(OLLAMA_URL + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=float(os.environ.get("CASEGRAPH_LOCAL_TIMEOUT", "60"))) as r:
                out = json.loads(r.read())
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as e:
            raise LLMUnavailable(f"local model unavailable ({type(e).__name__}); is Ollama running?") from e
        self.usage.calls += 1
        self.usage.input_tokens += out.get("prompt_eval_count", 0)
        self.usage.output_tokens += out.get("eval_count", 0)
        return out

    def _save(self, path: Path, out) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"model": self.model, "local": True, "output": out}, ensure_ascii=False, indent=1))

    def _local_json(self, system: str, user: str, schema: dict, path: Path, images: list[bytes] = ()) -> dict:
        if images:
            raise LLMUnavailable("the local model does not read page images")
        msg = self._ollama({"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                            "format": schema})["message"]
        try:
            out = json.loads(msg.get("content") or "")
        except json.JSONDecodeError as e:
            raise LLMUnavailable("local model returned malformed JSON") from e
        self._save(path, out)
        return out

    def _local_turn(self, system: str, tools: list[dict], messages: list[dict], path: Path) -> dict:
        """The same agent turn as tool_turn, on Ollama's chat API: the Anthropic-shaped conversation is translated
        to Ollama messages, and the answer back to Anthropic-shaped blocks, so the agent loop does not change."""
        msgs, names = [{"role": "system", "content": system}], {}
        for m in messages:
            c = m["content"]
            if m["role"] == "user":
                for b in ([{"type": "text", "text": c}] if isinstance(c, str) else c):
                    if b.get("type") == "tool_result":
                        msgs.append({"role": "tool", "tool_name": names.get(b["tool_use_id"], ""),
                                     "content": ("ERROR: " if b.get("is_error") else "") + str(b["content"])})
                    elif b.get("type") == "text":
                        msgs.append({"role": "user", "content": b["text"]})
            else:
                calls = [b for b in c if b.get("type") == "tool_use"]
                names.update({b["id"]: b["name"] for b in calls})
                msgs.append({"role": "assistant", "content": "".join(b.get("text", "") for b in c if b.get("type") == "text"),
                             **({"tool_calls": [{"function": {"name": b["name"], "arguments": b.get("input") or {}}} for b in calls]} if calls else {})})
        fns = [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}}
               for t in tools]
        msg = self._ollama({"messages": msgs, "tools": fns}).get("message", {})
        content = [{"type": "text", "text": msg["content"]}] if msg.get("content") else []
        for i, tc in enumerate(msg.get("tool_calls") or []):
            f = tc.get("function", {})
            args = f.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            content.append({"type": "tool_use", "id": f"local_{len(messages)}_{i}", "name": f.get("name", ""), "input": args})
        out = {"content": content, "stop_reason": "tool_use" if any(b["type"] == "tool_use" for b in content) else "end_turn"}
        self._save(path, out)
        return out
