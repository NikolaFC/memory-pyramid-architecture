"""Deterministic, offline lexical recall for memory-pyramid records.

The public API is the pure function :func:`rank`.  A record is eligible when
its ``scope`` exactly equals the requested scope, its date is not after
``as_of``, and its text lexically matches at least one query term.

Scoring rules
-------------
* Query terms are unique, case-folded Unicode word tokens.  CJK runs are kept
  as phrases: a CJK query term matches when it occurs inside a CJK text token.
  Non-CJK query terms must equal a whole text token.  Relevance is the fraction
  of unique query terms matched.
* Each confirmation must be an ISO date on or after the record date; dates
  after ``as_of`` are ignored and omitted from returned copies.  Duplicate
  dates are deduplicated and count once.  Age is measured in whole days from
  the most recent valid confirmation (or from the record date when there is
  none).
* Unpinned records have a base half-life of 30 days.  Each unique valid
  confirmation doubles the half-life, capped at 240 days (30, 60, 120, then
  240 days).
* ``retention`` is ``0.5 ** (age_days / half_life_days)``.  ``score`` is
  ``relevance * retention``.  An unpinned record is dormant and omitted when
  its retention is strictly below 0.15, regardless of its lexical score.
* Matching pinned records are protected: their retention is 1.0 (they neither
  decay nor become dormant), so their score is their lexical relevance.
  Pinning does not bypass scope isolation or lexical matching.  ``pinned``
  must be a boolean when present.
* Records dated after ``as_of`` are skipped.  Results are fresh shallow copies
  with float ``score`` and ``retention`` fields, ordered by descending score;
  equal scores preserve input order.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any, Dict, List, Mapping, Sequence, Tuple

HALF_LIFE_DAYS = 30.0
MAX_HALF_LIFE_DAYS = 240.0
DORMANCY_THRESHOLD = 0.15

_ISO_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_WORD_RE = re.compile(r"[^\W_]+")
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")


def _parse_iso_date(value: Any, label: str) -> date:
    """Parse a strict ``YYYY-MM-DD`` calendar date."""
    if not isinstance(value, str) or not _ISO_DATE_RE.fullmatch(value):
        raise ValueError(f"{label} must be an ISO date string in YYYY-MM-DD format")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{label} is not a valid calendar date: {value!r}") from exc


def _tokens(text: str) -> List[str]:
    """Return normalized word tokens while keeping CJK runs as phrases."""
    normalized = unicodedata.normalize("NFKC", text).casefold()
    tokens: List[str] = []
    for word in _WORD_RE.findall(normalized):
        cursor = 0
        for match in _CJK_RE.finditer(word):
            if match.start() > cursor:
                tokens.append(word[cursor : match.start()])
            tokens.append(match.group(0))
            cursor = match.end()
        if cursor < len(word):
            tokens.append(word[cursor:])
    return tokens


def _relevance(query_tokens: Sequence[str], text: str) -> float:
    """Return the fraction of unique query terms present in ``text``."""
    text_tokens = _tokens(text)
    non_cjk = set(text_tokens)
    cjk = [token for token in text_tokens if _CJK_RE.fullmatch(token)]
    matched = 0
    for term in query_tokens:
        if _CJK_RE.fullmatch(term):
            if any(term in token for token in cjk):
                matched += 1
        elif term in non_cjk:
            matched += 1
    return matched / len(query_tokens)


def _valid_confirmations(
    confirmations: Sequence[Any], created_on: date, as_of: date
) -> List[date]:
    """Validate, deduplicate and retain confirmations visible at ``as_of``."""
    valid = set()
    for value in confirmations:
        confirmed_on = _parse_iso_date(value, "confirmation date")
        if confirmed_on < created_on:
            raise ValueError("confirmation date cannot be earlier than record date")
        if confirmed_on <= as_of:
            valid.add(confirmed_on)
    return sorted(valid)


def _half_life_days(valid_confirmations: int) -> float:
    """Double the 30-day half-life once per unique confirmation, up to 240 days."""
    # 30 * 2**3 is already the 240-day cap, so larger counts need no more work.
    doublings = min(valid_confirmations, 3)
    return min(MAX_HALF_LIFE_DAYS, HALF_LIFE_DAYS * (2 ** doublings))


def rank(
    records: Sequence[Mapping[str, Any]],
    query: str,
    as_of: str,
    scope: str,
) -> List[Dict[str, Any]]:
    """Rank matching records in one scope as of an ISO calendar date.

    ``records`` is not mutated.  Each result is a shallow copy of its source
    record with ``score`` and ``retention`` added or replaced by floats.
    """
    if not isinstance(query, str):
        raise TypeError("query must be a string")
    as_of_date = _parse_iso_date(as_of, "as_of")
    query_tokens = list(dict.fromkeys(_tokens(query)))
    if not query_tokens:
        return []

    ranked: List[Tuple[float, int, Dict[str, Any]]] = []
    for index, record in enumerate(records):
        if not isinstance(record, Mapping):
            raise TypeError("each record must be a mapping")
        # Exact, case-sensitive equality; missing scope is never a match.
        if "scope" not in record or record["scope"] != scope:
            continue

        record_date = _parse_iso_date(record.get("date"), "record date")
        if record_date > as_of_date:
            continue

        text = record.get("text")
        if not isinstance(text, str):
            raise ValueError("record text must be a string")

        raw_pinned = record.get("pinned", False)
        if not isinstance(raw_pinned, bool):
            raise ValueError("pinned must be a boolean")
        pinned = raw_pinned

        valid_dates: List[date] = []
        if "confirmations" in record:
            raw_confirmations = record["confirmations"]
            if not isinstance(raw_confirmations, (list, tuple)):
                raise ValueError("confirmations must be a list of ISO date strings")
            valid_dates = _valid_confirmations(
                raw_confirmations, record_date, as_of_date
            )

        relevance = _relevance(query_tokens, text)
        if relevance == 0.0:
            continue

        if pinned:
            retention = 1.0
        else:
            latest_activity = valid_dates[-1] if valid_dates else record_date
            age_days = (as_of_date - latest_activity).days
            half_life = _half_life_days(len(valid_dates))
            retention = 0.5 ** (age_days / half_life)

        score = relevance * retention
        if not pinned and retention < DORMANCY_THRESHOLD:
            continue

        result = dict(record)
        result["score"] = float(score)
        result["retention"] = float(retention)
        if "confirmations" in record:
            result["confirmations"] = [value.isoformat() for value in valid_dates]
        ranked.append((score, index, result))

    ranked.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in ranked]


__all__ = [
    "DORMANCY_THRESHOLD",
    "HALF_LIFE_DAYS",
    "MAX_HALF_LIFE_DAYS",
    "rank",
]
