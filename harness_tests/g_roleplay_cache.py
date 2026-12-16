"""G-ROLEPLAY-CACHE — a scene turn extends the prompt the previous turn committed.

THE FAILURE. Roleplay is on by default. On the room's path `msgs` is the canonical
transcript, the bytes the KV cache was built from. Every scene turn used to delete
every `_rp` row and write a fresh scene prompt at index 0 with the live heat inside
it (`THE PHYSICAL THREAD — currently: {rung}`), then a new director note before the
last message.

A heat change rewrote the front of the conversation. Deleting the previous note
diverged the prompt at that note, and everything after it was re-prefilled. That is
the telemetry-note failure (2026-08-28, twelve tokens, a full re-prefill) one lane
over. Stripping was the fix for stacked prompts, and it was the bug.

WHAT HOLDS NOW. The standing block is appended once and left there. It names no
rung. The rung, the ceiling, and the director's guidance are a new row each turn,
before the latest message. Consecutive scene prompts start with the previous one,
same objects, including across a heat change and a ceiling change. Rows come out
only at a boundary: stop, the feature switched off, a different scene.

Drives `_roleplay_pre_turn` — the door both chat paths call — over one list that
grows the way `_session_transcript` grows the canonical one: append his turn, inject,
append her reply.

Offline. No GPU, no daemon.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _gate import check, finish, sandbox, utf8_stdout  # noqa: E402

utf8_stdout()
sandbox("g_roleplay_cache")
os.environ.setdefault("SP_DAEMON_URL", "http://127.0.0.1:9")
os.environ.pop("SP_GATEWAY_PREWARM", None)
os.environ["CUDA_VISIBLE_DEVICES"] = ""

import harness.server.app as app  # noqa: E402
from harness.roleplay import engine as rp  # noqa: E402
from harness.tuning import registry as tune  # noqa: E402

SID = "rp-cache"


def extends(later, earlier) -> bool:
    """`later` starts with `earlier`, the same row objects. A rebuild of equal text fails."""
    return (len(later) > len(earlier)
            and all(a is b for a, b in zip(earlier, later)))


def turn(msgs, user):
    msgs.append({"role": "user", "content": user})
    body = {"session_id": SID}
    offer = app._roleplay_pre_turn(body, msgs)
    snap = list(msgs)
    return offer, body, snap


print("G-ROLEPLAY-CACHE — scene turns extend the committed prompt\n")

check("roleplay is on, so this is the path the room takes",
      bool(tune.get("roleplay.enabled")))

rp.enter(SID, "penthouse")
scene = rp.active(SID)
check("a scene is up", scene is not None and scene.scenario.id == "penthouse")

# What the previous ordinary turn committed. The scene block must land behind it.
msgs = [
    {"role": "user", "content": "hey"},
    {"role": "assistant", "content": "hey you"},
]
base = list(msgs)

offer, body, p1 = turn(msgs, "kiss me")
msgs.append({"role": "assistant", "content": "She stays where she is."})
check("the first scene turn is a model turn, not a canned line", offer is None)
check("tools are off inside the scene", body.get("tools") is False)
check("scene start extends the transcript already committed", extends(p1, base))
check("the scene block is not spliced in at the front",
      p1[0].get("content") == "hey" and p1[0].get("_rp") is None
      and p1[2].get("_rp") == "scene" and p1[-2].get("_rp") == "beat"
      and p1[-1].get("content") == "kiss me")
standing = p1[2]
check("the standing block names the room and no live rung",
      "Lola" in standing["content"] and "88th floor" in standing["content"]
      and "currently:" not in standing["content"]
      and "NONE" not in standing["content"] and "LIGHT_TOUCH" not in standing["content"])
check("this beat still carries the rung and the guidance",
      "currently: NONE" in p1[-2]["content"] and "Not yet" in p1[-2]["content"]
      and "Ceiling for this scene:" in p1[-2]["content"])
check("the ladder has not moved yet (the dwell holds)",
      rp.active(SID).heat.name == "none", rp.active(SID).heat.name)

offer, body, p2 = turn(msgs, "kiss me and come closer")
check("the heat moved", rp.active(SID).heat.name == "light_touch",
      rp.active(SID).heat.name)
check("the next prompt starts with the previous one, same rows",
      extends(p2, p1))
check("the standing block is the same object, not a fresh copy",
      standing is p2[2] and standing["content"] == p1[2]["content"])
check("the new rung is on this turn's beat",
      p2[-1]["content"] == "kiss me and come closer"
      and p2[-2].get("_rp") == "beat"
      and "currently: LIGHT_TOUCH" in p2[-2]["content"]
      and "Move to" in p2[-2]["content"])
check("the earlier beat still says the rung it was spoken at",
      "currently: NONE" in p1[-2]["content"]
      and "LIGHT_TOUCH" not in p1[-2]["content"])
check("the standing block did not pick up the new rung",
      "LIGHT_TOUCH" not in standing["content"] and "currently:" not in standing["content"])

msgs.append({"role": "assistant", "content": "She lets the distance close."})
tune.set_many({"roleplay.max_heat": 2})
offer, body, p3 = turn(msgs, "I take the seat and look out at the city for a while")
check("a ceiling change is still an append", extends(p3, p2))
check("the standing block is untouched by the slider", standing is p3[2])
check("the new ceiling is on this beat",
      "Ceiling for this scene: kiss." in p3[-2]["content"]
      and "currently: LIGHT_TOUCH" in p3[-2]["content"])
check("the previous beat keeps the ceiling it was spoken under",
      "Ceiling for this scene: depraved." in p2[-2]["content"])

# Feature off is a boundary: the framing leaves, the scene itself does not.
msgs.append({"role": "assistant", "content": "She watches the rain."})
tune.set_many({"roleplay.enabled": False})
msgs.append({"role": "user", "content": "I sit with her and watch the rain"})
spoken = [m for m in msgs if not m.get("_rp")]
body_off = {"session_id": SID}
offer = app._roleplay_pre_turn(body_off, msgs)
check("switching roleplay off does not run the scene", offer is None)
check("...and takes the framing out", not any(m.get("_rp") for m in msgs))
check("...without disturbing the lines already said",
      len(msgs) == len(spoken) and all(a is b for a, b in zip(spoken, msgs)))
check("...and the scene is still there for when it comes back on",
      rp.active(SID) is not None and rp.active(SID).heat.name == "light_touch")
p_off = list(msgs)

msgs.append({"role": "assistant", "content": "She is just herself for a moment."})
tune.set_many({"roleplay.enabled": True})
offer, body, p_on = turn(msgs, "I keep watching the rain fall on the glass")
check("switching it back on extends the turn that cleared the framing",
      extends(p_on, p_off))
check("the block is appended again, behind what was already said",
      p_on[0].get("content") == "hey"
      and any(m.get("_rp") == "scene" and "Lola" in m["content"] for m in p_on)
      and p_on[-2].get("_rp") == "beat"
      and "currently: LIGHT_TOUCH" in p_on[-2]["content"])
check("tools are off again once the scene is back on the prompt",
      body.get("tools") is False)

msgs.append({"role": "assistant", "content": "She lets the quiet stand."})
offer, body, p_stop = turn(msgs, "stop")
check("stop answers as herself", offer is None)
check("stop is the boundary that clears the framing",
      not any(m.get("_rp") for m in p_stop)
      and not any("IN A SCENE" in (m.get("content") or "") for m in p_stop))
check("stop ends the scene", rp.active(SID) is None)
check("what was actually said is still there, in order",
      [m.get("content") for m in p_stop if m.get("role") == "user"][:2] == ["hey", "kiss me"])

# A different scene must not inherit the previous one's block. The opening is canned;
# the following model turn is where the new block lands, behind that opening.
offer, body, p_pick = turn(msgs, "let's roleplay the station")
_now = rp.active(SID)
check("naming another scene returns her opening, not a model paraphrase",
      _now is not None and offer == _now.scenario.opening,
      (offer or "")[:80])
check("the pick turn does not carry the old scene",
      not any(m.get("_rp") for m in p_pick))
msgs.append({"role": "assistant", "content": offer})
after_opening = list(msgs)
# No stop-word in this line: "wait" would end the scene before the block is written.
offer, body, p_new = turn(msgs, "I look around the relay and listen for her")
check("the new scene's first model turn extends the opening",
      extends(p_new, after_opening))
check("the new block is this scene, appended once",
      sum(1 for m in p_new if m.get("_rp") == "scene") == 1
      and any(m.get("_rp") == "scene" and "Rhea" in m["content"] for m in p_new)
      and not any(m.get("_rp") == "scene" and "Lola" in (m.get("content") or "") for m in p_new))
check("she still hears the rung on the new scene's beat",
      p_new[-2].get("_rp") == "beat" and "currently:" in p_new[-2]["content"])

rp.leave(SID)
finish("G-ROLEPLAY-CACHE")
