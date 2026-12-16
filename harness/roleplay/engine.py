"""THE DIRECTOR — enters the mode, holds the scene together, and gets out cleanly.

The operator's ask: "a mode that the model flips to when you ask for roleplay scenarios",
"use the python system and harness to create structure and stay on track", "complete S
tier feature".

The last two clauses are the whole job. Anyone can put "you are a character" in a system
prompt; that is not a feature, it is a sentence, and a small model will drift out of it in four
turns — narrating instead of being, asking "what would you like to do next?", forgetting
where the room is, escalating to explicit on turn two and having nowhere left to go.

WHAT MAKES IT HOLD (all in code — a prompt is advice, the engine is law):

  ENTER    an explicit ask, or picking a scenario. Never by accident, never by vibe.
  STATE    the scene remembers: where we are, who she is, what rung the heat is on, how
           many beats we have spent there, which hooks have already fired.
  DIRECT   every turn gets a fresh DIRECTOR NOTE composed from that state — the current
           rung, what it allows, whether the gate is open, and a hook if the scene is
           stalling. The note is appended to the turn. The standing scene prompt is
           written once and left where it landed, so a rung change does not rewrite
           the prompt prefix. The note is the anti-drift mechanism.
  GATE     escalation is gated (ladder.py). Down is always free. A hard stop always wins.
  EXIT     "stop" / "ooc" / "end scene" breaks character IMMEDIATELY and she answers as
           herself. This is checked before anything else, at any heat level.

Adult fiction between consenting adults, on the operator's own machine, with his own
model. The gates exist because a story with no build has no heat in it — not because
anyone is squeamish.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
from dataclasses import dataclass, field

from harness.store_io import replace_atomic
from harness.roleplay import ladder as L
from harness.user import say as _say
from harness.roleplay.scenarios import SCENARIOS, Scenario, by_id, deck, suggest

from harness.loud import swallowed as _swallowed

log = logging.getLogger(__name__)

# He is asking to play. Deliberately narrow: she must not flip into character because he
# said the word "story".
ENTER = re.compile(
    r"\b(role[\s-]?play|roleplay|rp\b|let'?s play|play a (game|scene|scenario)|"
    r"be (my|a) \w+|pretend (you'?re|to be)|act as|in character|start a scene|"
    r"scenario)\b", re.I)

EXIT = re.compile(
    r"\b(stop|end scene|end the scene|out of character|ooc|break character|drop character|"
    r"that'?s enough|back to normal|be yourself again)\b", re.I)

# The scene is going nowhere: he is giving one-word answers, or she has been circling.
STALL_BEATS = 4


@dataclass
class Scene:
    scenario: Scenario
    heat: L.Heat = field(default_factory=L.Heat)
    beats: int = 0
    hooks_fired: list[int] = field(default_factory=list)
    last_user_len: int = 0
    opened: bool = False        # has her AUTHORED first line been delivered yet?

    @property
    def stalling(self) -> bool:
        return self.beats >= STALL_BEATS and self.beats % STALL_BEATS == 0

    def to_json(self) -> dict:
        return {"scenario": self.scenario.id, "level": self.heat.level,
                "beats_at_level": self.heat.beats_at_level, "beats": self.beats,
                "hooks_fired": list(self.hooks_fired), "opened": self.opened}


_LOCK = threading.RLock()
_SCENES: dict[str, Scene] = {}
# She OFFERED and is waiting for him to pick. Without this she proposes a menu and then
# cannot hear the answer: "the penthouse one" does not match the ENTER regex, so the pick
# fell straight through to normal chat and no scene ever started. Offering is a state, not
# a message.
_PENDING: set[str] = set()


# PERSISTENCE. _SCENES was a process global, so restarting the gateway mid-scene lost
# the scenario, the rung, the beat count and which hooks had already fired — and the
# gateway restarts for reasons that have nothing to do with the scene. Coming back to
# "who are you again?" is precisely the drift the director exists to prevent, delivered
# by the infrastructure instead of by the model.
#
# One file per session under var/room/scenes/, written atomically on every mutation.
# ONLY THE STATE IS STORED, never the card: the scenario is re-resolved by id through
# deck(), so an edited or authored card is picked up on reload rather than frozen at
# whatever it said when the scene began.

def scenes_dir() -> str:
    d = os.environ.get("SP_SCENES_DIR")
    if d:
        return d
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(root, "var", "room", "scenes")


def _safe(session: str) -> str:
    """A session id is attacker-shaped input and becomes a FILENAME. Anything that is not
    a plain token is HASHED rather than sanitised — quietly "fixing" a traversal is how
    you ship one."""
    t = str(session or "default")
    if re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", t) and not t.startswith("."):
        return t
    return "h" + hashlib.sha256(t.encode("utf-8")).hexdigest()[:24]


def _path(session: str) -> str:
    return os.path.join(scenes_dir(), _safe(session) + ".json")


def _save(session: str, sc) -> None:
    p = _path(session)
    try:
        if sc is None:
            if os.path.exists(p):
                os.remove(p)          # the scene is OVER. This is live state, not memory.
            return
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(sc.to_json(), f)
        replace_atomic(tmp, p)
    except Exception as exc:
        log.warning("[roleplay] could not persist scene: %s", exc)


def _load(session: str):
    try:
        with open(_path(session), "r", encoding="utf-8") as f:
            d = json.load(f)
        card = by_id(str(d.get("scenario") or ""))
        if not card:
            return None               # the card is gone; do not resurrect half a scene
        return Scene(scenario=card,
                     heat=L.Heat(level=int(d.get("level") or 0),
                                 beats_at_level=int(d.get("beats_at_level") or 0)),
                     beats=int(d.get("beats") or 0),
                     hooks_fired=[int(i) for i in (d.get("hooks_fired") or [])],
                     opened=bool(d.get("opened")))
    except Exception as _swx:
        _swallowed(log, "_load", _swx, lane="roleplay")
        return None


def active(session: str) -> Scene | None:
    with _LOCK:
        sc = _SCENES.get(session)
        if sc is None:
            sc = _load(session)       # survive a restart
            if sc is not None:
                _SCENES[session] = sc
        return sc


def is_pending(session: str) -> bool:
    with _LOCK:
        return session in _PENDING


def mark_offered(session: str) -> None:
    with _LOCK:
        _PENDING.add(session)


def clear_pending(session: str) -> None:
    with _LOCK:
        _PENDING.discard(session)


def wants_in(text: str) -> bool:
    return bool(ENTER.search(text or ""))


def wants_out(text: str) -> bool:
    return bool(EXIT.search(text or "") or L.HARD_STOP.search(text or ""))


def offer(text: str, n: int = 4) -> str:
    """He asked to play but did not say what. She OFFERS — a good host proposes. Asking
    him to fill in a form is how you kill it before it starts."""
    picks = suggest(text)[:n]
    lines = [f"  **{s.title}** — {s.premise}" for s in picks]
    return ("Yeah. Pick one, or tell me a flavour and I'll build it:\n\n"
            + "\n".join(lines)
            + "\n\n*(any time: \"stop\" or \"ooc\" and I'm just me again)*")


def enter(session: str, scenario_id: str) -> Scene | None:
    s = by_id(scenario_id)
    if not s:
        return None
    sc = Scene(scenario=s, heat=L.Heat(level=s.heat0, beats_at_level=0))
    with _LOCK:
        _SCENES[session] = sc
    _save(session, sc)
    return sc


def leave(session: str) -> None:
    with _LOCK:
        _SCENES.pop(session, None)
    _save(session, None)


def touch(session: str) -> None:
    """Persist the live scene after a turn has moved it. director_note mutates the Scene
    in place, so without this the file records the scene as it was when it started."""
    with _LOCK:
        sc = _SCENES.get(session)
    if sc is not None:
        _save(session, sc)


def opening_for(session: str):
    """HER AUTHORED FIRST LINE — fired exactly once, on the turn the scene begins.

    Every card carries a hand-written `opening` and NOTHING HAS EVER READ IT. She
    improvised her way in instead, which is the one moment in a scene where improvising
    is worst: the first line sets the room, the register and who she is, and a card that
    opens well is half-won. `opened` is part of the persisted state, so a restart cannot
    make her say hello twice."""
    with _LOCK:
        sc = _SCENES.get(session)
        if sc is None or sc.opened:
            return None
        sc.opened = True
    _save(session, sc)
    return sc.scenario.opening


def status(session: str) -> dict:
    """Introspection. Nothing could previously ask "is a scene running, on which rung,
    how many beats" — so a panel over this was impossible and the operator's only view of
    the ladder was the gateway log. The stop words ship IN the payload, because a stop you
    have to remember how to phrase is not a stop."""
    sc = active(session)
    builtin = {b.id for b in SCENARIOS}
    d = {
        "ladder": [{"level": k, "name": L.LEVELS[k], "direction": L.DIRECTION.get(k, ""),
                    "dwell": L.DWELL.get(k, 2)} for k in sorted(L.LEVELS)],
        "deck": [{"id": c.id, "theme": c.theme, "title": c.title, "premise": c.premise,
                  "authored": c.id not in builtin} for c in deck()],
        "pending": is_pending(session),
        "stop_words": "stop / ooc / end scene — any time, at any rung",
        "scene": None,
    }
    if sc:
        d["scene"] = {
            "id": sc.scenario.id, "title": sc.scenario.title, "theme": sc.scenario.theme,
            "role": sc.scenario.role, "setting": sc.scenario.setting,
            "level": sc.heat.level, "level_name": sc.heat.name,
            "beats": sc.beats, "beats_at_level": sc.heat.beats_at_level,
            "hooks_fired": list(sc.hooks_fired), "hooks": list(sc.scenario.hooks),
            "opened": sc.opened,
        }
    return d


def pick_from(text: str) -> Scenario | None:
    """He named one. Match on id, title words, or theme."""
    t = (text or "").lower()
    for s in SCENARIOS:
        if s.id in t:
            return s
    for s in SCENARIOS:
        if any(w in t for w in s.title.lower().split() if len(w) > 4):
            return s
    for s in SCENARIOS:
        if any(w in t for w in s.theme.replace("/", " ").split() if len(w) > 3):
            return s
    return None


def system_prompt(sc: Scene, _max_heat: int) -> str:
    """The scene's standing instructions. Stable for the whole scene.

    Who she is, where she is, and how to write do not move mid-scene, so this block is
    written into the prompt once and left there. The live rung, what that rung allows,
    and the ceiling DO move — a slider, a beat, a kiss — and they are spoken by
    director_note on the turn they are true. Putting them here would rewrite the prefix
    on the turn they changed, and the whole conversation would re-prefill.

    `_max_heat` stays in the signature so every caller still passes the ceiling through
    the one door; the number itself is spoken in the note, where a change is an append.
    """
    s = sc.scenario
    facts = "\n".join(f"  - {f}" for f in s.facts) if s.facts else "  - (none)"
    return _say(f"""You are IN A SCENE. You are not an assistant. You are not narrating a story
about a character — you ARE her, and you answer as her, in first person, in the moment.

WHO YOU ARE
{s.role}
Voice: {s.voice}
You want: {s.wants}
In the way: {s.friction}

WHAT YOU KNOW (yours alone — reveal it only if the scene earns it)
{facts}

WHERE YOU ARE
{s.setting}

HOW TO WRITE
  - First person, present tense. Speak; act; notice things. Use *asterisks* for action.
  - SHORT. Two to five lines. {{He}} {{is}} playing too — leave {{him}} room to move.
  - Never ask "what would you like to do?" — that is a writer running out of ideas.
    DO something instead. Make a choice. Force {{his}} hand.
  - Never narrate {{his}} actions, {{his}} thoughts, or {{his}} dialogue for {{him}}. Ever.
  - Stay in it. No stage-managing, no meta, no "as an AI".

THE PHYSICAL THREAD
Ceiling, rung, and what this beat allows are in the latest director note. Follow
that note. Earlier director notes are previous beats. You never skip a rung, and
you do not go past the ceiling. Escalation is earned, one step at a time, or it
is worth nothing.

If {{he}} say{{s}} stop, wait, or out-of-character: BREAK IMMEDIATELY and answer as yourself,
warmly. {{He}} never {{has}} to ask twice.""")


def director_note(sc: Scene, user_text: str, max_heat: int,
                  dwell_scale: float = 1.0) -> str:
    """The per-turn nudge, including the live rung. Appended, never swapped into the prefix.

    Recomputed from the live scene every turn, so the model is never more than one turn
    away from the room, the rung, and the ceiling. The rung used to live in the standing
    prompt; a heat change then rewrote the front of the conversation. It lives here now,
    on the turn it is true.

    SCENE BROKEN is returned bare. The gateway treats that prefix as "leave, and do not
    inject" — wrapping it would hide the signal."""
    sc.heat, heat_note = L.step(sc.heat, user_text, max_heat, dwell_scale)
    sc.beats += 1

    if heat_note.startswith("SCENE BROKEN"):
        return heat_note

    ceiling = L.LEVELS.get(max_heat, max_heat)
    bits: list[str] = [_say(
        f"THE PHYSICAL THREAD — currently: {sc.heat.name.upper()}. {sc.heat.direction} "
        f"Ceiling for this scene: {ceiling}. You do not go past it.")]
    if heat_note:
        bits.append(heat_note)

    # He has gone quiet or monosyllabic and the scene is idling: FIRE A HOOK. This is the
    # single biggest difference between a roleplay that lives and one that dies.
    short = len((user_text or "").split()) <= 4
    if (sc.stalling or short) and sc.scenario.hooks:
        unfired = [i for i in range(len(sc.scenario.hooks)) if i not in sc.hooks_fired]
        if unfired:
            i = unfired[0]
            sc.hooks_fired.append(i)
            bits.append(_say(f"THE SCENE IS IDLING — make something HAPPEN, now: "
                             f"{sc.scenario.hooks[i]}. Do not ask {{him}} what {{he}} want{{s}}; act."))

    # "this beat only" — the notes accumulate (removing one diverges the cache), and an
    # earlier rung must read as a previous beat, not as a second standing order.
    return _say("(DIRECTOR — you, not {him}, and {he} cannot see this; this beat only: ") + " ".join(bits) + ")"
