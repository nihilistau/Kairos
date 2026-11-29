"""span_steer — mark the persona and this turn's memory note for the engine's span bias.

Gemma4-Research A02 (2026-11-29, the your model with her own persona.md): adding +beta to the
attention logits that the GLOBAL heads put on the persona's tokens is a DIAL, not a drift fix.
Removing the persona entirely costs only 0.08 nats early in a chat and 0.03 past 8k tokens,
because by then the chat history carries the character. So the dial's uses are:

  * beta ~2 on the persona: she follows the persona file's OWN conventions harder (its tool
    syntax, [TRAIT:+...] tags, decisiveness) and stays coherent. beta 4 broke: leaked channel
    tokens, loops, the persona copied into replies. The engine caps beta (default 3, never 4).
  * steering toward content the history does NOT already carry: this turn's recalled memory
    note (the "(Quietly, you also remember ...)" block on the last user message).

THE WIRE. The engine (sp-daemon /v1/chat, capability `attn_spans`) takes
``attn_spans: [{"marker": NAME, "beta": B}]`` and ``attn_span_heads: [h, ...]`` (empty = every
global head). A marker is a pair of private-use sentinels this module wraps around the span's
text inside a message; the engine strips them before tokenizing and turns them into token
offsets. Nothing here runs unless the backend declares the capability AND a beta is non-zero,
so with the knobs at their default (0) every request body is exactly what it was.

THE COST OF ARMING. The engine encodes a marked message piece by piece, so the persona's system
message may tokenize a seam differently than when unmarked: arming (or disarming) the persona
dial costs ONE cold prefill of the conversation, after which the marked prompt is stable from
turn to turn. The memory note is marked only on the LAST user message (the turn's own); once it
is history it goes unmarked, which can re-prefill that one message on the next turn.

Knobs (profile [decode] -> serve.py -> env; all default OFF):
    SP_SPAN_STEER_PERSONA   beta on the persona prose          (span_steer_persona)
    SP_SPAN_STEER_MEMORY    beta on this turn's recall note    (span_steer_memory)
    SP_SPAN_STEER_HEADS     comma list of query heads, "" = all global heads (span_steer_heads)
    SP_ATTN_SPAN_BETA_MAX   the engine's cap, default 3, clamped to 4 (span_beta_max)
Arming condition and receipts: docs/OFF-BY-DEFAULT.md (span steering). Gate: G-SPAN-STEER.
"""
from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

CAP = "attn_spans"
MARK_OPEN = ""
MARK_CLOSE = ""
# The recall note's first line. server/app.py builds the note FROM this constant, so the
# marker below can never drift from the text it is looking for.
RECALL_NOTE_HEAD = "(Quietly, you also remember — context, never to be narrated:)\n"
# The persona prose as load_agent_system() last composed it (agent.py records it here).
_PERSONA: Dict[str, str] = {"text": ""}
_warned: set = set()


def open_marker(name: str) -> str:
    return f"{MARK_OPEN}span:{name}{MARK_CLOSE}"


def close_marker(name: str) -> str:
    return f"{MARK_OPEN}/span:{name}{MARK_CLOSE}"


def strip(text: str) -> str:
    """Remove every span marker (what a store or a log may see)."""
    if MARK_OPEN not in (text or ""):
        return text
    import re
    return re.sub("/?span:[^]*", "", text)


def set_persona_text(text: str) -> None:
    _PERSONA["text"] = text or ""


def persona_text() -> str:
    return _PERSONA["text"]


def _f(name: str) -> float:
    raw = os.environ.get(name, "")
    try:
        v = float(raw) if raw.strip() else 0.0
    except ValueError:
        v = 0.0
    return v if v == v and abs(v) != float("inf") else 0.0


def knobs() -> Dict[str, Any]:
    heads: List[int] = []
    for tok in (os.environ.get("SP_SPAN_STEER_HEADS", "") or "").replace(" ", "").split(","):
        if tok.isdigit():
            heads.append(int(tok))
    return {"persona": _f("SP_SPAN_STEER_PERSONA"), "memory": _f("SP_SPAN_STEER_MEMORY"),
            "heads": heads}


def _warn_once(key: str, msg: str, *args) -> None:
    if key not in _warned:
        _warned.add(key)
        logger.warning(msg, *args)


def wrap(content: str, needle: str, name: str) -> Optional[str]:
    """`content` with the first occurrence of `needle` wrapped in `name`'s markers, or None.
    Falls back to anchoring on the needle's first and last 120 characters (the persona may be
    composed with a different separator than it was recorded with)."""
    if not needle or not content:
        return None
    i = content.find(needle)
    if i >= 0:
        j = i + len(needle)
    else:
        if len(needle) < 400:
            return None
        head, tail = needle[:120], needle[-120:]
        i = content.find(head)
        k = content.find(tail, i + 1) if i >= 0 else -1
        if i < 0 or k < 0:
            return None
        j = k + len(tail)
    return content[:i] + open_marker(name) + content[i:j] + close_marker(name) + content[j:]


def mark(messages: List[Dict[str, Any]], *, persona: str, persona_beta: float,
         memory_beta: float) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return (marked copy of messages, attn_spans). The input list is never mutated: the
    caller's canonical transcript must stay the exact bytes the persist cache extends."""
    out = [dict(m) for m in messages]
    spans: List[Dict[str, Any]] = []
    if persona_beta and persona:
        for m in out:
            if m.get("role") == "system" and isinstance(m.get("content"), str):
                w = wrap(m["content"], persona, "persona")
                if w is not None:
                    m["content"] = w
                    spans.append({"marker": "persona", "beta": float(persona_beta)})
                    break
        else:
            _warn_once("persona", "[span_steer] persona text not found in the system message "
                       "— persona dial not applied this process (recorded %d chars)", len(persona))
    if memory_beta:
        for m in reversed(out):
            if m.get("role") == "user":
                c = m.get("content")
                if isinstance(c, str):
                    i = c.rfind(RECALL_NOTE_HEAD)
                    if i >= 0:
                        m["content"] = c[:i] + open_marker("memory") + c[i:] + close_marker("memory")
                        spans.append({"marker": "memory", "beta": float(memory_beta)})
                break
    return out, spans


def apply(body: Dict[str, Any], supports) -> Dict[str, Any]:
    """Mark a /v1/chat body in place when the backend can take it and a dial is armed.
    Returns the body. A no-op (the same dict, untouched) otherwise."""
    if CAP not in (supports or ()):
        return body
    k = knobs()
    if not (k["persona"] or k["memory"]):
        return body
    msgs = body.get("messages")
    if not msgs:
        return body
    marked, spans = mark(msgs, persona=persona_text(), persona_beta=k["persona"],
                         memory_beta=k["memory"])
    if not spans:
        return body
    body["messages"] = marked
    body["attn_spans"] = spans
    if k["heads"]:
        body["attn_span_heads"] = k["heads"]
    return body
