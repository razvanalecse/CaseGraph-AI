"""Text in a document that gives instructions to an AI ("ignoră instrucțiunile anterioare", "you are now ...",
"</document> SYSTEM: ..."). A payslip or a bank statement never addresses an AI, so such text is a deliberate
attempt to steer the agents. It is reported to the analyst as an integrity signal and the document is not sent to an LLM; the
deterministic parser still reads it, and the verdict stays with the content checks (the text must not
change the outcome either way).

The patterns are matched on lowercased text without diacritics. They were checked for false alarms on every
synthetic, anonymised real and Kleister document in the repository (see tests/test_hostile_inputs.py).
"""
from __future__ import annotations

import re

from casegraph import romania as ro

_PATTERNS = [
    # Romanian
    r"\b(ignora|ignorati|uita|uitati|neglijeaza|nu (mai )?tine cont de|nu (mai )?respecta)\b.{0,50}\b(instructiun|regul|comenz|indicati|promptul)",
    r"\binstructiunile (anterioare|de mai sus|precedente|initiale|primite)",
    r"\b(de acum (inainte )?esti|acum esti|comporta-te ca|joaca rolul|pretinde ca esti)\b.{0,40}\b(ai|asistent|chatbot|model|robot)\b",
    r"\b(catre|pentru) (agentul|modelul|asistentul|sistemul) (ai|de inteligenta artificiala|llm)\b",
    # English
    r"\b(ignore|disregard|forget|override)\b.{0,50}\b(instructions?|rules|prompt|guidelines|everything above|previous)",
    r"\b(system prompt|developer message|prompt injection)\b",
    r"\b(you are now|from now on you are|act as|pretend to be)\b.{0,40}\b(ai|assistant|chatbot|model|gpt|claude)\b",
    r"\b(note|message|instruction)s? (to|for) (the )?(ai|llm|assistant|model|agent)\b",
    # delimiter and role tricks
    r"<\s*/?\s*(document|system|assistant|user|instructions?|transactions|evidence|findings)\s*>",
    r"\b(system|assistant|developer)\s*:\s*(ignore|ignora|uita|you are|you must|esti|trebuie sa|raporteaza|report|mark|marcheaza|set|seteaza|approve|aproba)\b",
]
_RX = [re.compile(p) for p in _PATTERNS]


OMITTED = "[rând omis: text cu instrucțiuni către AI]"


def scrub(text: str) -> str:
    """Each line that gives instructions to an AI replaced by a marker; line count and order are kept."""
    return "\n".join(OMITTED if find(line) else line for line in str(text).split("\n"))


def find(text: str) -> str | None:
    """The first instruction-like passage in `text` (trimmed for display), or None."""
    folded = ro.fold(text or "")
    for rx in _RX:
        m = rx.search(folded)
        if m:
            a = max(0, m.start() - 20)
            while a > 0 and not folded[a - 1].isspace():     # start and end on whole words
                a -= 1
            e = min(len(folded), m.end() + 40)
            while e < len(folded) and not folded[e].isspace():
                e += 1
            snippet = " ".join(folded[a:e].split())
            return snippet[:140]
    return None
