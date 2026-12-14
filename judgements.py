"""Our judgement on individual cases, in one file: judgements.json.

Every entry explains a case (why it does not pass, or why a finding is accepted) and may override
specific finding kinds:

    "cases": {
      "<case>": {"kind": "<one of KINDS>", "note": "<why, in plain words>", "accept": ["<finding kind>", ...]}
    }

- kind and note explain the case (formerly baseline-notes.json): a confirmed Docling limit, a
  deliberate Docling choice (DOCLING-CHOICES.md), an expectation we fixed, an open question, or an
  accepted finding.
- accept (optional) is an override: the checker drops findings of those kinds for this case only and
  says so in the case's reasons ("accepted <kind>: <note>"). An accepted kind that did not occur is
  reported as "acceptance unused", so an override never outlives the behaviour it was written for.
"""

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).parent
FILE = ROOT / "judgements.json"

KINDS = {
    "docling-limit": "Confirmed Docling limit",
    "docling-choice": "Deliberate Docling choice (DOCLING-CHOICES.md)",
    "expectation-fixed": "Expectation or generator fixed",
    "accepted": "Accepted: Docling's output is faithful to the source; the finding is overridden",
    "open": "Open: needs a decision",
}


@lru_cache(maxsize=None)
def cases(path: Path = FILE) -> dict[str, dict]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("cases", {})


def accepted(case: str) -> dict[str, str]:
    """Finding kinds overridden for this case, each with the note that justifies it."""
    entry = cases().get(case, {})
    return {kind: entry.get("note", "") for kind in entry.get("accept", [])}
