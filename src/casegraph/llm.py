"""LLM access with three modes (CASEGRAPH_LLM_MODE):

  live    call the Claude API and record every response under replay/
  replay  serve recorded responses by request hash; no network (demo/offline)
  off     no LLM; callers fall back to deterministic code

Document text is always sent as untrusted data inside a delimited block. The
model has no tools that change state: it returns JSON that code validates.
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
        self.model = model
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
        if path.exists() and self.mode == "live":          # never pay twice for the same request
            self.usage.replayed += 1
            return json.loads(path.read_text())["output"]
        if self.mode == "replay":
            if not path.exists():
                raise LLMUnavailable(f"no recorded response for request {key}")
            self.usage.replayed += 1
            return json.loads(path.read_text())["output"]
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
