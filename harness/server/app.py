"""
SSE Gateway
==========

The harness's server side: an OpenAI-compatible HTTP gateway that wraps the
Kairos native daemon. External callers get the familiar
``POST /v1/chat/completions`` (streaming SSE or blocking); internally each
request is governed by the interceptor pipeline and forwarded to ``sp-daemon``.

This is the "custom server" half of replacing LMStudio: the daemon speaks
Kairos native ``/v1/chat``; this gateway speaks OpenAI so existing tools
(and the harness CLI) can talk to it unchanged.

A stdlib ``http.server`` gateway (the Flask twin was deleted 2026-08-24 — audit D1) so the
gateway runs with zero third-party deps.
"""

from __future__ import annotations

import contextvars as _contextvars
import dataclasses
import json
import subprocess
import logging
import os
import os as _o_sys
import sys

# The repo root, resolved from THIS file rather than from cwd. The first cut left it
# undefined; _system_profile() raised NameError and a bare `except Exception: pass`
# swallowed it, so the restart route reported 'restartable: false' with no reason
# anywhere. A relative glob had also been silently working only because the gateway
# happens to be launched from the repo root.
# (`state.ROOT_DIR` is the same value, and `panels.py` uses it. THIS one cannot: it is
# resolved here, above every harness import, precisely because it must not depend on one.)
_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import re
import threading
import time

from typing import Any, Dict, Iterator, Optional

# ── WHAT IS NEVER SPEECH ────────────────────────────────────────────────────────────
# The vocabulary and the discriminator now live at ONE place — stream_processor — and are
# applied inside the client, where daemon text enters the harness. See the long comment
# at `SPDaemonClient.chat_stream`: a private regex HERE was how the night narrative got
# "<channel|>" written into her permanent journal, because that lane never came through
# this file at all.
#
# The calls that remain below are not redundant copies of the rule; they are the lanes the
# client seam cannot reach, because those lanes consume RAW STREAM DELTAS (`chat_stream`
# yields each token unstripped and only strips the aggregate it returns). `_say` and the
# kairos continuation join deltas themselves, so they must strip themselves. The two
# blocking lanes strip idempotently over the client's own pass — cheap, and belt-and-braces
# on the thing that has now escaped five times.
# `strip_for_record` is the RECORD lane's whole-turn cleaner (day transcript, journal,
# restart seed); the display lane keeps marks so the room can draw chips. The previous
# spelling of this import carried `hold_partial_marker` and `strip_tags`, neither of
# which this file ever called (2026-08-24 audit, D2).
from harness.inference.stream_processor import (strip_control_surfaces,
                                                strip_for_record)

from harness.inference import InferenceConfig, get_client
from harness.observability import get_logger

logger = get_logger(__name__)
from harness.loud import swallowed as _swallowed
from harness import user as _usr
# ── THE GATEWAY'S LIVE STATE LIVES IN ONE MODULE (2026-09-01, Stage 1 of the split) ──
# Nine column-0 mutables were scattered through this file, read and written from request
# threads, worker threads and tickers. They are in `state.py` now; the underscored names
# below are ALIASES onto the same objects, so the twelve gates that poke
# `app._CHAT_SESSIONS` keep working. `state.LAST_TURN_AT` is the exception and must be
# reached through the module — it is a rebindable scalar, and an alias would snapshot it.
from harness.server import state as _state
from harness.control import room as _room


# ──── THE SAMPLER-DEFAULT SEAM (ADR-013) ─────────────────────────────────
# byteexact and eot_bias were each resolved in ONE of FOUR InferenceConfig
# builders here. /v1/chat honoured SP_GATEWAY_BYTEEXACT; _to_config and the
# OpenAI-compat agent path did not, so they left byteexact=None and the DAEMON's
# own default (ON, "exact for gates") won.
#
# On gemma4-MoE that is fatal and silent: the MoE FFN seam REFUSES byteexact (the
# integer islands cover the DENSE FFN only), so the daemon returned 200 with an
# empty stream in SIX MILLISECONDS and the console showed a blank reply. The model
# was fine — the same prompt sent daemon-direct with byteexact:false answers
# normally. Same shape for eot_bias: two builders defaulted it to 4.0, which on
# this model makes the FIRST sampled token a stop.
#
# One resolver, used by every builder. Explicit client value always wins.
def _bx_default(explicit):
    """byteexact: explicit > SP_GATEWAY_BYTEEXACT > daemon default (None)."""
    if explicit is not None:
        return explicit
    import os as _o
    v = _o.environ.get("SP_GATEWAY_BYTEEXACT")
    if v == "0":
        return False
    if v == "1":
        return True
    return None


def _knob_set(name: str):
    """The operator's OVERRIDE for a knob, or None if he has never touched it.

    Distinct from `_knob` on purpose. `_knob` answers "what is this dial reading",
    which includes the declared default; this answers "did he actually set it", and
    only that may be pushed onto a decode path that has been running on the daemon's
    own values. A declared default is a suggestion in a registry, not a measurement on
    this model."""
    try:
        from harness.tuning import registry as _tune
        return _tune._load().get(name)
    except Exception as _swx:
        _swallowed(logger, "_knob_set", _swx, lane="server")
        return None


def _knob(name: str, fallback):
    """A tuning value, or the fallback if the registry cannot answer.

    Never raises and never blocks a turn: a knob that fails to resolve must cost her the
    setting, not the reply. Read per-turn on purpose — the whole point of the registry is
    that the next turn obeys a change with no restart.
    """
    try:
        from harness.tuning import registry as _tune
        v = _tune.get(name)
        return fallback if v is None else v
    except Exception as _swx:
        _swallowed(logger, "_knob", _swx, lane="server")
        return fallback


def _eot_default(explicit):
    """eot_bias: the explicit request value, else None — THE SEAM RESOLVES THE REST
    (2026-08-24 audit, B6). This function and agent._eot_bias_default were two
    byte-equivalent resolvers guarding two builders each, while the three unprompted
    lanes built configs that consulted neither — the exact history byteexact had, and
    byteexact's remedy: to_sp_chat resolves None from SP_EOT_BIAS at the one seam
    every lane must pass. This survives only to say "the client's explicit value
    wins" at the two request-body call sites."""
    return explicit


# ──── Request handling (framework-agnostic core) ─────────────────────────
def _to_config(body: Dict[str, Any]) -> InferenceConfig:
    return InferenceConfig(
        temperature=body.get("temperature"),
        top_p=body.get("top_p"),
        max_tokens=body.get("max_tokens", 512),
        stop=body.get("stop"),
        seed=body.get("seed"),
        model=body.get("model"),
        # Kairos extensions, passed through if present
        byteexact=_bx_default(body.get("byteexact")),
        auto_recall=body.get("auto_recall"),
    )


def _chunk(delta: str, model: str, finish: str | None = None) -> str:
    obj = {
        "id": f"chatcmpl-{int(time.time()*1000)}",
        "object": "chat.completion.chunk",
        "model": model,
        "choices": [{
            "index": 0,
            "delta": {"content": delta} if delta else {},
            "finish_reason": finish,
        }],
    }
    return f"data: {json.dumps(obj)}\n\n"


def _syn_of(body: Dict[str, Any]) -> str:
    """The turn's `synthetic` reason, or "" — ONE spelling.

    The same three-clause ternary over `body["synthetic"]` was written out by hand at EIGHT
    call sites — three `_arm_turn`, three `on_user_turn`, two `on_reply` — with two different
    falsy values (None and ""), which `_arm_turn` happens to treat alike and which is exactly
    why both spellings survived. That is how a ninth gets it subtly wrong. This is the twin of
    `_session_of` and lives beside it for the same reason.

    (Written without quoting the expression: G-UNPROMPTED-SYNTHETIC §7 counts occurrences,
    and the first draft of this docstring was one of them.)
    """
    v = body.get("synthetic")
    return str(v) if v else ""


def _session_of(body: Dict[str, Any]) -> str:
    """THE session key. One function, because there were four sites and two rules:

        _agent_text / _kairos_after_turn :  session | session_id | default
        _native_chat_sse                 :  session | chat_id    | default

    ...and console.html sends `session_id`. So on the console path — the one a human
    actually uses — kairos filed her unprompted message under "default" while the console
    would have polled the outbox for its own uuid. She would have spoken, correctly, into a
    session nobody was listening to, and every symptom would have said "she never spoke".

    A key derived in more than one place is a key that disagrees with itself."""
    for k in ("session", "session_id", "chat_id"):
        v = body.get(k)
        if v:
            # The panels' idea of "the" session follows the conversation that is
            # actually happening — see _room_session().
            _room.set_session(str(v))         # -> harness/control/room.py (the one store)
            return str(v)
    return "default"


# The most recent REAL session a chat body named. "default" only until the first turn.
_LAST_SESSION = _state.LAST_SESSION          # -> harness/server/state.py


def _agent_text(body: Dict[str, Any]) -> str:
    """Run the request through the AGENT loop (Gemma tool calling) unless tools are disabled.
    This is the unification: the model CALLS its tools (memory/system/web) in the chat, instead
    of a passthrough with no tool calling. Set body['tools']=false (or 'use_tools':false) to skip."""
    msgs = body.get("messages", [])
    # THE WARM GATE, ON THIS PATH TOO (2026-08-19). _await_warm was written for exactly
    # this ("chat turns call this BEFORE touching the daemon") and had ZERO callers —
    # the SSE path inlined its own copy and this one raced the load-time prefill, the
    # both-pay-a-5-minute-cold-prefill incident the warm gate exists for. Here, at the
    # point both OpenAI endpoints converge, same as every other per-turn hook.
    _await_warm()
    # ROLEPLAY: may inject the scene's system prompt + this turn's director note, or return
    # the scenario OFFER outright. Wired at BOTH entry points (here and _native_chat_sse) —
    # a hook wired into one of two paths has been the single most reliable bug in this
    # system, four times over in one day.
    _human = _arm_turn(msgs, synthetic=_syn_of(body))  # what he TYPED, and whether anyone typed it
    # (the flag reaches the TOOL lane this way — see _arm_turn; before 2026-09-02 it
    #  only reached the epilogue, so a driven turn could still write through remember())
    # HE SPOKE. TELL THE SCHEDULER — on THIS path too.
    # on_user_turn() was called only in _native_chat_sse, so on the OpenAI path the
    # scheduler never learned that a human had said anything. Two consequences, both silent:
    # her CHAIN never reset (so after one unprompted message she was muted for good), and
    # last_user_at stayed 0, so the room NEVER counted as quiet and reflect_tick could not
    # fire at all. It is the same bug as kairos, the repeat-guard, roleplay, capture and the
    # console fork: an event wired into one of two entry points is wired into neither.
    try:
        from harness.kairos import scheduler as _ks_u
        _ks_u.on_user_turn(_session_of(body), _syn_of(body))
        _ks_u.note_user_turn(True)      # his turn is in flight HERE too (2026-08-22); released in _finish_openai_turn
    except Exception as _swx:
        _swallowed(logger, "_agent_text", _swx, lane="server")
    # SHE IS TOLD ON THIS MOUTH TOO (2026-08-29 audit): the anon staple was
    # native-only — the writers held on this path while she promised to remember.
    # Same sentence, same placement (the last user turn), same source.
    try:
        from harness.control import anon as _anon_o
        _ano = _anon_o.note()
        if _ano:
            for _i in range(len(msgs) - 1, -1, -1):
                if msgs[_i].get("role") == "user":
                    msgs[_i] = dict(msgs[_i])
                    msgs[_i]["content"] = msgs[_i].get("content", "") + "\n\n" + _ano
                    break
    except Exception as _swx:
        _swallowed(logger, "_agent_text", _swx, lane="server")
    _offer = _roleplay_pre_turn(body, msgs)
    if _offer:
        # A SCENARIO OFFER IS STILL A TURN (2026-08-24 audit, B2). This return used to
        # skip _finish_openai_turn entirely: note_user_turn(True) three lines up was
        # never released, and the offer never entered the day transcript. marks=False —
        # a templated offer carries no marks of hers.
        _settle_turn(_human, _offer, marks=False)
        return _offer
    # READ THE FLAG AFTER THE ROLEPLAY HOOK. _roleplay_pre_turn sets body["tools"]=False
    # inside a scene ("a character does not call web_search mid-kiss", and the first
    # scene turn HUNG on empty tool rounds) — but this flag used to be read at the top
    # of the function, so the branch below always saw the stale pre-scene value and the
    # scene ran with tools anyway. Enforced in neither path, the fourth time for this
    # exact hook (see the comment at the top of this function).
    use_tools = body.get("tools", body.get("use_tools", True)) is not False
    if not use_tools:
        # ARM THE SELF-REPEAT BAN HERE TOO. It was armed only inside agent_chat_stream —
        # so this tools=False branch (which goes straight to the client) had no guard, and
        # the very gate written to prove the fix ran down the unguarded path and "passed"
        # on temperature luck. Same hole, third variant, one day. Arm it at EVERY path that
        # reaches the model, not at the one you happened to be looking at.
        from harness.agent import _arm_self_repeat_ban
        _cfg = _to_config(body)
        _arm_self_repeat_ban(_cfg, msgs)
        text = strip_control_surfaces(get_client().chat(messages=msgs, config=_cfg).text)
        text = _repeat_guard(body, msgs, text, _cfg)
        _finish_openai_turn(body, _human, text)
        return text
    from harness.agent import agent_chat
    from harness.inference import InferenceConfig
    cfg = InferenceConfig(
        temperature=body.get("temperature", 0.0),
        max_tokens=body.get("max_tokens", 256),
        eot_bias=_eot_default(body.get("eot_bias")),
        byteexact=_bx_default(body.get("byteexact")),
        auto_recall=False,  # the model uses tools, not the daemon's heuristic recall
    )
    # STRIP AT GENERATION, NOT AT THE EXIT. The OpenAI path never had this at all — it
    # returned "<channel|><channel|> I can do that…" verbatim (measured 2026-07-30), while
    # the native SSE path was clean. Doing it here rather than at `return` means the repeat
    # guard, capture and kairos all judge the words she actually said, instead of judging
    # control markup that happens to lead them.
    text = strip_control_surfaces(agent_chat(msgs, config=cfg))
    text = _repeat_guard(body, msgs, text, cfg)
    _finish_openai_turn(body, _human, text)
    return text



# ── THE TURN LIFECYCLE LIVES IN turn.py (2026-09-01, Stage 3 of the split) ───────────
# The epilogue is a module boundary now instead of a convention — see turn.py's header
# for what came and what deliberately did not. Re-exported because this file still
# calls all of them (nine `_settle_turn` sites alone) and because `g_turn_epilogue`,
# `g_synthetic_quarantine` and `g_day_transcript` import them out of `app`.
from harness.server import turn as _turn  # noqa: E402
_settle_turn = _turn._settle_turn
_on_her_own_words = _turn._on_her_own_words
_finish_openai_turn = _turn._finish_openai_turn
_human_turn = _turn._human_turn
_arm_turn = _turn._arm_turn
_arm_self_turn = _turn._arm_self_turn
_disarm_self_turn = _turn._disarm_self_turn
_capture_after_turn = _turn._capture_after_turn
_repeat_guard = _turn._repeat_guard
_commit_unprompted = _turn._commit_unprompted
_release_turn_latch = _turn._release_turn_latch



















def _system_profile() -> str:
    """Which profile this stack was launched with.

    SP_PROFILE is stamped by serve.py's build_env and is the authority. The fallback
    derives it by matching the running daemon's model against the profiles — which works
    only while no two profiles share a model, so it is a fallback and not the rule. It
    exists because a stack started before the stamp landed still needs to be restartable.
    """
    p = (_o_sys.environ.get("SP_PROFILE") or "").strip()
    if p:
        return p
    try:
        if _ROOT_DIR not in sys.path:
            sys.path.insert(0, _ROOT_DIR)
        import serve as _serve
        running = _serve._running_daemon_model()
        if running:
            import glob
            for f in sorted(glob.glob(os.path.join(_ROOT_DIR, "profiles", "*.toml"))):
                name = os.path.basename(f)[:-5]
                try:
                    c = _serve.load_profile(name)
                except Exception as _swx:
                    _swallowed(logger, "_system_profile", _swx, lane="server")
                    continue
                if os.path.normcase(c["paths"]["model"]) == os.path.normcase(running):
                    return name
    except Exception as exc:
        # SAY WHY. This swallowed a NameError for its whole first life and the only
        # symptom was a restart button that quietly refused to exist.
        logger.warning("[system] could not derive the profile: %s: %s",
                       type(exc).__name__, exc)
    return ""



# ── THE PANELS LIVE IN panels.py (2026-09-01, Stage 2 of the split) ──────────────────
# Thirty-five read-only room surfaces, lifted byte-identically. Re-exported here
# because the route table below names them, and because twelve gates import them out
# of `app` — `g_pk2_ui_endpoints_offline`, `g_memory_story`, `g_provenance`,
# `g_telemetry`, `g_prefix_refresh`. A re-export keeps every one of those working
# while the definitions live somewhere a person can find.
from harness.server import panels as _panels  # noqa: E402
_engine_info = _panels._engine_info
_aux_json = _panels._aux_json
_presence_json = _panels._presence_json
_system_json = _panels._system_json
_avatar_rung_and_ceiling = _panels._avatar_rung_and_ceiling
_wardrobe_json = _panels._wardrobe_json
_avatar_json = _panels._avatar_json
_setup_key = _panels._setup_key
_setup_json = _panels._setup_json
_games_json = _panels._games_json
_roleplay_status = _panels._roleplay_status
_decisions_json = _panels._decisions_json
_telemetry_now_json = _panels._telemetry_now_json
_telemetry_history_json = _panels._telemetry_history_json
_mem_row_json = _panels._mem_row_json
_memory_why_json = _panels._memory_why_json
_story_json = _panels._story_json
_memory_json = _panels._memory_json
_tasks_json = _panels._tasks_json
_persona_get = _panels._persona_get
_spine_json = _panels._spine_json
_progress_json = _panels._progress_json
_persona_layers = _panels._persona_layers
_persona_state = _panels._persona_state
_house_now_json = _panels._house_now_json
_voice_status = _panels._voice_status
_voice_corpus = _panels._voice_corpus
_voice_record_status = _panels._voice_record_status
_research_json = _panels._research_json
_search_json = _panels._search_json
_consult_json = _panels._consult_json
_narrative_json = _panels._narrative_json
_files_json = _panels._files_json
_room_pulse = _panels._room_pulse
warm_state = _panels.warm_state
_models_json = _panels._models_json



def _lane_lines(lines: list, lane_get, early_exit: int, timeout_s: float = 1.5) -> list:
    """THE CANDIDATE LANE (2026-08-22, D §4). `lane_get` is archive.search_async's getter (or
    None when the lane is off/dark); it ran IN PARALLEL with the spine's recall. Dropped unread
    when the spine already had `early_exit` facts; otherwise up to two labelled moments join the
    recall note — candidates, never authority (the verdicts still rule; nothing is written)."""
    if lane_get is None:
        return list(lines)
    out = list(lines)
    try:
        if len(out) >= int(early_exit or 3):
            return out
        for h in (lane_get(timeout_s) or [])[:2]:
            if float(h.get("score", 0.0) or 0.0) >= 0.30:
                out.append("  - from your past conversations, %s: %s"
                           % (h.get("day", "?"), str(h.get("text", ""))[:300]))
    except Exception as _swx:
        _swallowed(logger, "_lane_lines", _swx, lane="server")
    return out


def _start_lane(user_text: str, looks_q: bool):
    """Start the parallel deep-recall search when armed (aux.auto_recall) and the turn asks."""
    try:
        from harness.tuning import registry as _tr
        if not looks_q or not bool(_tr.get("aux.auto_recall")):
            return None
        from harness.sidecar import archive as _arc, client as _cl
        if not _cl.available():
            return None
        return _arc.search_async(user_text, k=4)
    except Exception as _swx:
        _swallowed(logger, "_start_lane", _swx, lane="server")
        return None








def _spawn_restart(full: bool) -> Dict[str, Any]:
    """Relaunch through serve.py — the one door — and DETACHED.

    Detached matters more than it looks: a full restart STOPS THE GATEWAY THAT IS SERVING
    THIS REQUEST. A child inheriting this process's handles dies with it, so the restart
    would kill the gateway and then die before starting the replacement, leaving the
    stack down and the room with nothing to poll. The caller therefore gets its answer
    BEFORE anything is stopped, and the relaunch outlives its parent.

    It goes through serve.py rather than killing and respawning by hand because serve.py
    owns the env, the schema check and the profile/daemon agreement guard. A hand-rolled
    restart is how the wrong-profile outage happened in the first place.
    """
    prof = _system_profile()
    if not prof:
        return {"ok": False, "error": "cannot tell which profile this stack uses; "
                                      "restart it from a terminal"}
    if full and "restart" not in (_engine_info().get("supports") or []):
        return {"ok": False, "error": "the engine is external — the harness does not "
                                      "start or stop it; bounce the gateway instead"}
    return {"ok": True, "profile": prof, "full": full, "eta_s": 180 if full else 20}


def _do_restart(full: bool, companion: str = "") -> None:
    """Actually relaunch. Called AFTER the response has been written and flushed, because
    a full restart stops this very process and a reply from a dead socket is no reply.

    The first cut called this before responding and the comment above it claimed
    otherwise — the code and the sentence disagreed, and the sentence was the wrong one.
    Measured: `curl` got an empty body every time, because serve.py had already killed
    the gateway mid-write. The UI tolerated it by catching the failure, which is exactly
    how a lie like that survives.
    """
    # EVERY DAEMON-SPAWN DOOR GETS THE GUARD, not just /v1/start (the class, not the
    # instance): a restart spawned mid-teardown is the watchdog bug by another door —
    # the ladder kills what this just launched, or worse, this un-shuts a deliberate
    # stop.
    try:
        from harness.control import shutdown as _sd
        if _sd.is_shutting_down() or _sd.ladder_running():
            logger.warning("[system] restart refused — a shutdown is in force")
            return
    except Exception as _swx:
        _swallowed(logger, "_do_restart", _swx, lane="server")
    prof = _system_profile()
    if not prof:
        return
    argv = [sys.executable, os.path.join(_ROOT_DIR, "serve.py"), prof]
    # THE SAME COMPANION COMES BACK (2026-11-26). serve.py takes the home from
    # --companion= or the profile, never from the environment, so a restart of a launch
    # started with --companion=ivy came back as the profile's companion — her.
    # A SWITCH names the companion to come back as (/v1/companion/switch).
    if companion or os.environ.get("SP_HOME"):
        argv.append("--companion=" + (companion or os.environ["SP_HOME"]))
    if not full:
        argv.append("--gateway-only")
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) |                 getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    # THE RELAUNCH'S OUTPUT IS KEPT (2026-10-27). It went to DEVNULL, so a restart that
    # died at the schema check left nothing to read; the Launch window tails this file.
    # Opened append, in the child's hands, and closed here once Popen has its own copy.
    env = dict(os.environ)
    try:
        from harness.server import launch_routes as _lr
        env["SP_LAUNCH_SETUP"] = _lr.restart_env_setup()
    except Exception as _swx:
        env["SP_LAUNCH_SETUP"] = "custom"
        _swallowed(logger, "_do_restart", _swx, lane="server")
    out = subprocess.DEVNULL
    try:
        from harness.launch import var_dir as _var_dir
        os.makedirs(_var_dir(), exist_ok=True)
        out = open(os.path.join(_var_dir(), "serve-restart.log"), "ab")
    except Exception as _swx:
        _swallowed(logger, "_do_restart", _swx, lane="server")
    try:
        subprocess.Popen(argv, cwd=_ROOT_DIR, stdout=out,
                         stderr=subprocess.STDOUT if out is not subprocess.DEVNULL
                         else subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                         creationflags=flags, close_fds=True, env=env,
                         start_new_session=(os.name != "nt"))
    except Exception as exc:
        logger.warning("[system] restart spawn failed: %s", exc)
    finally:
        if out is not subprocess.DEVNULL:
            out.close()


def _companion_switch(body: Dict[str, Any]):
    """/v1/companion/switch -> (status, response, after). Another companion, by restart.

    FULL on the native engine, never a gateway bounce: the daemon reads the registry and the
    episode folder from its OWN environment (recall.rs), so a bounce would leave it recalling
    the previous companion's memories under the new one's name. An external engine has no
    memory of its own, so the gateway is enough. Refused mid-turn, like every restart."""
    from harness import home as _home
    ref = str(body.get("id") or "").strip()
    try:
        hd = _home.home_dir(ref)
        comp = _home.read(hd)["companion"]
    except _home.HomeError as exc:
        return 400, {"ok": False, "error": str(exc)}, None
    cur = os.environ.get("SP_HOME", "")
    if cur and os.path.normcase(os.path.normpath(cur)) == os.path.normcase(os.path.normpath(hd)):
        return 400, {"ok": False, "error": f"{comp.get('name') or ref} is the one running now"}, None
    from harness.server import launch_routes as _lr
    refusal = _lr.restart_refusal()
    if refusal is not None:
        return refusal[0], refusal[1], None
    full = "restart" in (_engine_info().get("supports") or [])
    res = _spawn_restart(full)
    if not res.get("ok"):
        return 400, res, None
    res.update(companion=comp["id"], name=comp.get("name") or comp["id"],
               note=("restarting as %s — the model reloads too (about %d s), because her memory "
                     "lives in the engine as well as here" % (comp.get("name") or comp["id"], res["eta_s"]))
               if full else "restarting as %s (about %d s)" % (comp.get("name") or comp["id"], res["eta_s"]))
    return 200, res, (lambda: _do_restart(full, companion=hd))


def _system_op(body: Dict[str, Any]):
    """/v1/system -> (status, response, after). `after` is the restart to run once the
    response has been written, or None. A restart of either kind is refused while she is mid-turn,
    BEFORE _spawn_restart: it cuts the turn off, and nothing is spawned on a refusal."""
    op = str(body.get("op") or "").strip().lower()
    full = (op == "restart")
    if op not in ("restart", "restart_gateway"):
        return 400, {"ok": False, "error": "op must be restart or restart_gateway"}, None
    # BOTH ops: a gateway bounce kills the turn in flight just as a full restart does.
    from harness.server import launch_routes as _lr
    refusal = _lr.restart_refusal()
    if refusal is not None:
        return refusal[0], refusal[1], None
    res = _spawn_restart(full)                  # validate only; nothing is stopped yet
    return (200 if res.get("ok") else 400), res, ((lambda: _do_restart(full)) if res.get("ok") else None)


def _tuning_op(path: str, body: Dict[str, Any]):
    """/v1/tuning and /v1/tuning/reset -> (status, response). Every knob that moves is
    logged to var/settings-changes.jsonl as old -> new."""
    from harness.tuning import registry as _tune
    from harness.launch import changes as _ch      # NOT launch_routes: that chain may want tomlkit
    try:
        if path == "/v1/tuning":
            vals = body.get("values", {})
            old = {k: _tune.get(k) for k in vals}
            _tune.set_many(vals)
            _ch.log_tuning(old, {k: _tune.get(k) for k in vals})
        else:
            key = body.get("key", "")
            old = _tune.get(key)
            _tune.reset(key)
            _ch.log_tuning({key: old}, {key: _tune.get(key)})
        return 200, {"ok": True, **_tune.schema()}
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}


# ── HER EARS IN THE ROOM (2026-10-29) ───────────────────────────────────────────────
# POST /v1/listen: his voice from the room's mic, as raw WAV bytes, back as text. The room
# then sends that text through the SAME send() a typed line uses, so off the record,
# history and queuing are the typed path's — this door hears, it does not take a turn.
#
# WRITES NOTHING. The audio is read into memory, resampled in memory (lfm3._to_16k_mono)
# and dropped; there is no log line of what he said, because a transcript in gateway.log
# is a recording by another name. Not an anon door for the same reason: nothing here
# records, and transcription is local (the LFM3-Audio sidecar on this machine).
#
# THE CAP IS CHECKED BEFORE THE READ. 2 MB is ~65 s of 16 kHz mono PCM — longer than any
# push-to-talk line — and a declared length above it is refused 413 without allocating it.
# The over-cap body is drained in 64 KB pieces up to the gateway's own body cap so the
# browser reads the 413 instead of a reset socket; past that cap it is not read at all.
_LISTEN_MAX_BYTES = 2 * 1024 * 1024


def _listen_op(length: int, read):
    """(declared Content-Length, the socket's read) -> (status, response)."""
    if length > _LISTEN_MAX_BYTES:
        left = length if length <= int(os.environ.get("SP_MAX_BODY_BYTES", str(8 * 1024 * 1024))) else 0
        while left > 0:
            got = read(min(65536, left))
            if not got:
                break
            left -= len(got)
        return 413, {"ok": False, "error": "recording too long: %.1f MB is over the %d MB limit (about a minute)"
                     % (length / 1048576.0, _LISTEN_MAX_BYTES // 1048576)}
    raw = read(length) if length > 0 else b""
    if not raw:
        return 400, {"ok": False, "error": "no audio in the request"}
    from harness.voice import lfm3 as _lfm3
    try:
        return 200, {"ok": True, "text": _lfm3.transcribe(raw)}
    except _lfm3.LFM3Error as exc:
        why = str(exc)
        return (400 if why.startswith("not a PCM WAV") else 503), {"ok": False, "error": "ears: " + why}
    except Exception as exc:
        return 500, {"ok": False, "error": "ears: %s" % type(exc).__name__}


# ── GENERATE-NOW (2026-08-21): one background job at a time, status readable ────────
_GEN_JOB = _state.GEN_JOB                    # -> harness/server/state.py


def _gen_now_start(body: Dict[str, Any]) -> Dict[str, Any]:
    if _GEN_JOB["running"]:
        return {"ok": False, "error": "a generation is already running",
                "job": dict(_GEN_JOB)}
    want_id = (body.get("id") or "").strip()
    _GEN_JOB.update(running=True, what=(want_id or "all"), started=time.time(),
                    done=0, last="starting")
    # THE FLAG FOLLOWS THE THREAD, not the intention (2026-08-21 01:13): the first
    # live click set running=True and then Thread() raised (threading was imported
    # lazily everywhere and not here) — a PHANTOM job that 409'd every later click
    # while nothing generated. If the thread cannot start, the flag comes back.

    def _work():
        try:
            import importlib
            gen = importlib.import_module("tools.avatar_gen")
            # LIVE STAGE REPORTING (2026-08-21 01:10): the job said "starting" for four
            # minutes while its prints sat in a buffered pipe — a generation that cannot
            # say where it is reads as hung. Every stage lands in the job status the
            # panel polls, AND in the log.
            def _prog(msg):
                _GEN_JOB["last"] = str(msg)[:160]
                logger.info("[gen-now] %s", msg)
            gen.PROGRESS = _prog
            from harness.control import wardrobe as WD
            if want_id:
                w = next((x for x in WD.wants() if x["id"] == want_id), None)
                if w is None:
                    _GEN_JOB["last"] = "no want with id %s" % want_id
                elif (w.get("state") or "") == "suggested":
                    # ── A SUGGESTION IS NOT A QUEUE ITEM (2026-08-27) ───────────────
                    # run_wants() is protected by `wants(state="asked")`, but this path
                    # fetches BY ID and never looked at state — so a suggestion id sent
                    # here would have spent an image on something he had not accepted,
                    # walking straight past the guard. That is the §0 shape: an invariant
                    # enforced on the sweep path and not on the by-id path is enforced on
                    # neither. Accepting is a decision and it has its own door.
                    _GEN_JOB["last"] = ("%s is a suggestion, not an accepted want — "
                                        "accept it first" % want_id)
                else:
                    ok = gen.gen_want(w)
                    _GEN_JOB["done"] = int(bool(ok))
                    _GEN_JOB["last"] = "made" if ok else "nothing came back"
            else:
                before = len(WD.wants(state="made"))
                gen.run_wants()
                _GEN_JOB["done"] = len(WD.wants(state="made")) - before
                _GEN_JOB["last"] = "pass complete"
        except Exception as exc:
            _GEN_JOB["last"] = "failed: %s" % str(exc)[:160]
        finally:
            _GEN_JOB["running"] = False

    try:
        threading.Thread(target=_work, daemon=True, name="gen-now").start()
    except Exception as exc:
        _GEN_JOB.update(running=False, last="could not start: %s" % exc)
        return {"ok": False, "error": str(exc)[:200]}
    return {"ok": True, "job": dict(_GEN_JOB)}




def _wardrobe_set(body: Dict[str, Any]) -> Dict[str, Any]:
    """HE can dress her too. Same door she uses, so there is one writer and one state.

    `by` is recorded rather than inferred: "she chose this" and "he chose this for her"
    are different facts, and the panel says which."""
    try:
        from harness.control import wardrobe as WD
        WD.choose(outfit=str(body.get("outfit") or body.get("tier") or ""),
                  clip=str(body.get("clip") or "") if "clip" in body else "",
                  look=(str(body.get("look") or "") if "look" in body else None),
                  by=str(body.get("by") or "him"))
        return _wardrobe_json()
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:160]}










def _room_session() -> str:
    """The session the panels look at: THE ONE THAT IS ACTUALLY RUNNING.

    This used to return _session_of({}) — the constant "default" — justified by a
    comment claiming ui/src/api.js sends no session field. That stopped being true when
    api.js grew `session_id: roomSession()` (a per-tab uuid), at which point every
    consumer here went stale at once: the avatar rung and the roleplay status read a
    scene under "default" that could never be the live one, _seed_kairos_from_day
    seeded a queue nobody polls, and the goodnight built her last word from an empty
    history. The comment justifying the old rule and the change that broke it lived in
    different files, so nothing failed loudly (AGENTS.md §0, the doc-vs-code variant).

    Now it follows _session_of's record of the last real session named by a chat body.
    Before any turn it is still "default" — which is also where boot-time seeds go, and
    scheduler.drain() delivers that no-owner queue to the first real listener.

    Read and written through harness/control/room.py since 2026-10-21, so the panels here and
    the tools that ask room.session() cannot read two different answers."""
    return _room.session()


def _roleplay_on() -> bool:
    """THE ONE ANSWER TO "is the stage open". Fail CLOSED.

    `roleplay.enabled` used to be consulted in exactly one place — the pre-turn, where a
    scene is entered and its prompt injected — while three other readers went on using the
    engine directly: the avatar rung, the status payload, and the panel's own `enter` POST,
    which could start a scene with the feature switched off. So "off" stopped new scenes
    from being offered and left everything downstream of an EXISTING one running.

    Fail closed because this is a content switch: an unreadable registry must mean the
    stage is shut, not that it is open by accident."""
    try:
        from harness.tuning import registry as tune
        return bool(tune.get("roleplay.enabled"))
    except Exception as _swx:
        _swallowed(logger, "_roleplay_on", _swx, lane="server")
        return False




def _roleplay_drop(msgs: list) -> None:
    """Take scene rows out of the transcript. A scene boundary, never a per-turn edit.

    One implementation. The leave, the hard stop, the feature switch, and a fresh
    scene all have to do this the same way — a second copy of "take it off the list"
    is how the last one drifted."""
    if any(m.get("_rp") for m in msgs):
        msgs[:] = [m for m in msgs if not m.get("_rp")]


def _roleplay_append(msgs: list, content: str, kind: str) -> None:
    """A scene row, before the latest message. Everything already committed stays a prefix.

    Index 0 is the front of the conversation the cache already holds. Inserting there
    rewrites it. The new row belongs to THIS turn, so it lands in front of the new
    user message and behind everything the previous turn committed."""
    row = {"role": "system", "content": content, "_rp": kind}
    if not msgs:
        msgs.append(row)
        return
    msgs.insert(len(msgs) - 1, row)


def _roleplay_pre_turn(body: Dict[str, Any], msgs: list) -> Optional[str]:
    """ROLEPLAY MODE. Returns a canned reply to stream instead of running the model (the
    scenario OFFER), or None to continue normally — after possibly injecting the scene's
    system prompt + this turn's DIRECTOR NOTE into `msgs`.

    The director note is recomputed from live scene state EVERY turn (the room, the rung,
    how many beats we have spent there, whether the scene is idling). That is the
    anti-drift mechanism: the model is never more than one turn away from being told again
    who it is and where it is standing. A system prompt alone drifts out in four turns.

    THE PREFIX (2026-12-16). On the SSE path `msgs` IS the persisted canonical transcript,
    the bytes the KV cache was built from. This used to strip every `_rp` row and write a
    fresh scene prompt at index 0, with the live heat inside it (`currently: {rung}`),
    plus a new director note before the last message.

    That is the telemetry bug, one lane over. Measured there on 2026-08-28: deleting a
    note the commit already held diverged the prompt AT THAT POSITION, and twelve tokens
    of difference cost a full re-prefill (see the body-note comment below). A heat change
    did it at the front. The standing block is now appended once (`_rp == "scene"`) and
    left there for the scene — it names no rung. The rung, the ceiling, and the director's
    guidance are a new row each turn (`_rp == "beat"`), appended before the latest
    message, so each scene prompt starts with the previous one. Rows come out only at a
    boundary: the scene ends, the feature is switched off, or a different scene starts."""
    try:
        from harness.roleplay import engine as rp
        from harness.tuning import registry as tune
        if not _roleplay_on():
            # Off is a boundary. Framing left in the transcript would keep directing her
            # with the feature switched off. The scene object stays; turning it back on
            # continues the same scene, and the block is appended again rather than
            # written over the front.
            _roleplay_drop(msgs)
            return None

        session = _session_of(body)
        user = next((m.get("content", "") for m in reversed(msgs)
                     if m.get("role") == "user"), "")
        scene = rp.active(session)

        # OUT — checked first, always. A stop is a stop, at any heat, no exceptions.
        if scene and rp.wants_out(user):
            rp.leave(session)
            _roleplay_drop(msgs)
            return None            # she answers as herself, normally, from here on

        # IN
        if not scene:
            pending = rp.is_pending(session)
            # She offered a menu last turn — so THIS turn is his pick. Without this state she
            # proposes and then cannot hear the answer ("the penthouse one" matches no ENTER
            # keyword, falls through to normal chat, and no scene ever starts).
            if not pending and not rp.wants_in(user):
                _roleplay_drop(msgs)    # a scene that already ended leaves nothing behind
                return None
            chosen = rp.pick_from(user)
            if not chosen:
                if pending:
                    rp.clear_pending(session)   # he changed his mind; drop it, do not nag
                    _roleplay_drop(msgs)
                    return None
                rp.mark_offered(session)
                _roleplay_drop(msgs)
                return rp.offer(user)           # she OFFERS; a good host proposes
            rp.clear_pending(session)
            scene = rp.enter(session, chosen.id)
            if not scene:
                return None
            # A new scene replaces the previous one's framing. Same boundary as leaving:
            # one re-prefill, then the new block stays put for the life of this scene.
            _roleplay_drop(msgs)
            logger.info("[roleplay] ENTER %s (%s)", scene.scenario.id, scene.scenario.theme)
            # HER AUTHORED FIRST LINE. Every card has carried a hand-written `opening`
            # since the deck was written and NOTHING READ IT — she improvised her way in
            # instead, on the one turn where improvising costs most. The first line sets
            # the room, the register and who she is. Returned as a canned reply, exactly
            # like the offer: the model does not get to paraphrase it.
            first = rp.opening_for(session)
            if first:
                return first

        # already in a scene, or just entered: the standing block once, the note every turn
        cap = int(tune.get("roleplay.max_heat"))
        # THE PACING DIAL, finally connected. roleplay.dwell_scale was declared, rendered
        # with a slider, and read by nothing.
        try:
            dwell = float(tune.get("roleplay.dwell_scale") or 1.0)
        except (TypeError, ValueError):
            dwell = 1.0
        note = rp.director_note(scene, user, cap, dwell)
        if note.startswith("SCENE BROKEN"):
            rp.leave(session)
            _roleplay_drop(msgs)
            return None

        # TOOLS OFF INSIDE A SCENE. She is a person in a room, not an assistant with a
        # toolbox — a character does not call web_search mid-kiss. Live symptom: the first
        # scene turn HUNG, because the agent loop kept trying to take tool rounds against a
        # system prompt that gives it nothing to do. It is an immersion break and a
        # performance bug at the same time, and both are fixed by the same line.
        body["tools"] = False
        if not any(m.get("_rp") == "scene" for m in msgs):
            _roleplay_append(msgs, rp.system_prompt(scene, cap), "scene")
        if note:
            _roleplay_append(msgs, note, "beat")
        # director_note mutated the scene in place; write it down, or a restart rewinds
        # to whatever the rung and beat count were when the scene began.
        rp.touch(session)
        logger.info("[roleplay] %s heat=%s beats=%d%s", scene.scenario.id,
                    scene.heat.name, scene.beats, " (hook fired)" if "IDLING" in note else "")
        return None
    except Exception as exc:
        logger.warning("[roleplay] skipped: %s", exc)
        return None




def _kairos_after_turn(body: Dict[str, Any], reply: str) -> None:
    """KAIROS on the OpenAI-compatible path.

    The first cut of this hooked ONLY _native_chat_sse (the console's /v1/chat) — and the
    live gate, which speaks /v1/chat/completions, produced ZERO kairos activity: the
    daemon was faithfully emitting the impulse and the gateway simply never looked. Two
    entry points, one hook, so the other became a hole. That is the same shape as the two
    recall authorities, the two admission paths, and the two write paths. An invariant
    wired into one of N entry points is wired into none of them.

    _agent_text() is where BOTH OpenAI paths (blocking + streaming) converge, so the hook
    goes here and cannot be bypassed by choosing a different endpoint."""
    try:
        from harness.kairos import scheduler as ks
        reply = (reply or "").strip()
        if not reply:
            return
        session = _session_of(body)

        def _continue(nudge: str, called: "list|None" = None) -> str:
            # ── `called` IS HER HANDS, AND THIS CLOSURE IS THE LIVE ONE (2026-08-06) ────
            # `_generate` (the SEED path) got this parameter and these two did not — so on
            # a real conversation `generate(nudge, called)` raised TypeError, the own-time
            # gate fell open, and a solo turn with calls=0 spoke anyway. Measured at
            # 00:42 on the very first run of the new code.
            #
            # §0 INSIDE THE FIX FOR §0: the rule this whole file is annotated with, broken
            # by the change written to enforce it. Two closures answer "generate one more
            # turn"; only one was taught to report what she touched.
            from harness.agent import agent_chat_stream, _arm_self_repeat_ban
            from harness.inference import InferenceConfig as _IC
            # THE TWIN, AND THE DOCSTRING ABOVE PREDICTED IT (2026-08-04). This is the
            # OpenAI-path continuation; its sibling on the console path had the identical
            # line, and both read the CLIENT'S ECHO instead of the canonical transcript —
            # so a continuation sent the daemon a history diverging from the committed KV
            # mid-prompt, committed that, and made the next ordinary turn re-prefill from
            # the preamble (measured: drop 592 against a steady-state 195).
            #
            # I found the console one, fixed it, wrote G-ONE-TRANSCRIPT, and the GATE found
            # this one — which is precisely the corollary in AGENTS.md §0 that says to grep
            # for the twin after fixing an instance, and precisely what the docstring
            # twelve lines above already says in its own words. Two entry points, one hook.
            #
            # _session_transcript degrades correctly when there is no session_id: it
            # returns the client list, i.e. exactly today's behaviour. So this is never
            # worse and is right whenever a session exists.
            _base_len = len(_session_transcript(body, append=False))
            hist = list(_session_transcript(body, append=False))
            if not hist or (hist[-1].get("role") != "assistant"):
                hist.append({"role": "assistant", "content": reply})
            hist.append({"role": "system", "content": nudge})
            _cfg = _IC(max_tokens=120, **_UNPROMPTED_SAMPLING)
            # ARM THE SELF-REPEAT BAN ON THE CONTINUATION TOO. Her first live continuation
            # resumed correctly ("...by the occasional wave crest that breaks into white
            # foam") and then re-covered ground she had already said — "the air is thick
            # with moisture, the ocean below a vast expanse". Of course it did: a
            # continuation is conditioned on a reply that was CUT OFF mid-sentence, which
            # is the strongest possible pull back into the words it just produced. This is
            # the one turn in the system most likely to repeat itself, and it was the one
            # turn with no guard. Fourth variant of the same hole.
            _arm_self_repeat_ban(_cfg, hist)
            # ── tools=None, NEVER tools=[] ────────────────────────────────────────
            # THE SLOWDOWN. agent_chat_stream builds the system prompt from `tools`:
            #     tools is None  -> the CACHED system prompt (persona + ~1.5k tokens of
            #                       tool preamble). Every normal turn uses this.
            #     tools == []    -> a FRESH system prompt with NO tool preamble.
            # `[]` is not None, so passing it rewrites the system block — and agent.py's own
            # comment, three lines above where it does this, names the consequence: "a
            # per-turn system-prompt rewrite diverges the persist-KV cache AT TOKEN 0".
            #
            # So every kairos continuation re-prefilled the ENTIRE conversation, and then
            # left the resident cache holding the no-tools prefix, so the NEXT ordinary turn
            # diverged from THAT and re-prefilled all over again. TWO FULL PREFILLS PER
            # CONTINUATION, at ~67 ms/tok:
            #     TURN-PHASE: prefill  903 ms                 <- ordinary turn, cache hit
            #     TURN-PHASE: prefill 1676 tok in 111531 ms   <- the continuation
            #     TURN-PHASE: prefill 2628 tok in 188452 ms   <- the turn after it
            # That is why it is quick at first and unbearable later: the cost of a miss is
            # O(conversation length), so the same bug that costs 20s at turn 5 costs six
            # minutes at turn 60. Nothing "degrades" — a cache miss just gets more expensive
            # to pay for.
            #
            # tools=None keeps the identical system block, so the continuation is a STRICT
            # EXTENSION of the committed KV — the same property every other turn relies on.
            # strip_control_surfaces, NOT strip_tags. The model's own template markers are
            # never speech; her MARKS are, and the room builds her chips from them.
            #
            # mutate_messages=True + _commit_unprompted: what the engine COMMITS becomes
            # CANON (nudge, tool rounds, reply — the whole delta), or every turn after
            # this one re-prefills the conversation from the boot snapshot. See
            # _commit_unprompted for the measured evening this cost.
            # HER TURN, HER LANE (2026-08-24 audit, A5) — armed around the generation,
            # same as the seed path's twin.
            _tok_self = _arm_self_turn(nudge)
            try:
                out = strip_control_surfaces("".join(agent_chat_stream(
                    hist, config=_cfg, mutate_messages=True,
                    on_tool=lambda nm, a, r: (
                        called.append(nm) if called is not None else None)))).strip()
            finally:
                _disarm_self_turn(_tok_self)
            if out:
                _commit_unprompted(body, _base_len, hist, out)
            return out

        ks.on_reply(session, reply, get_client().last_kairos, _continue,
                    synthetic=_syn_of(body))
    except Exception as exc:
        logger.warning("[gateway] kairos skipped: %s", exc)




def stream_completion(body: Dict[str, Any]) -> Iterator[str]:
    """Yield OpenAI-style SSE chunks. Runs the agent (tool calling) then streams the final answer."""
    model = body.get("model") or _models_json()["data"][0]["id"]
    try:
        text = _agent_text(body)
    except Exception as exc:
        logger.error("[gateway] stream failed (operation=completions): %s", exc)
        text = f"[error: {exc}]"
        _release_turn_latch("stream_completion")
    for i in range(0, len(text), 24):  # chunked after the agent loop completes
        yield _chunk(text[i:i + 24], model)
    yield _chunk("", model, finish="stop")
    yield "data: [DONE]\n\n"


def blocking_completion(body: Dict[str, Any]) -> Dict[str, Any]:
    """Return a full OpenAI-style chat-completion object (through the agent tool loop)."""
    model = body.get("model") or _models_json()["data"][0]["id"]
    try:
        text = _agent_text(body)
    except Exception as exc:
        text = f"[error: {exc}]"
        _release_turn_latch("blocking_completion")
    return {
        "id": f"chatcmpl-{int(time.time()*1000)}",
        "object": "chat.completion",
        "model": model,
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": text},
            "finish_reason": "stop",
        }],
        "usage": {},
    }


















def _persona_path() -> str:
    # ONE derivation — this was the drifted copy (no abspath). See persona_file.
    from harness.personality.persona_file import persona_path
    return persona_path()










_FRAG_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.md$")


def _persona_layer_write(file: str, text: str) -> Dict[str, Any]:
    """Write one persona fragment. Same authority as the persona.md editor — this is his
    own voice file — but the FILENAME is attacker-shaped input and is treated as such.

    Two independent checks, because a single regex is one typo away from a path escape:
    the name must be a plain `*.md` basename (no separators, no leading dot), AND the
    resolved absolute path must still sit inside the persona directory. Either failing is
    a refusal, not a sanitisation — quietly "fixing" a traversal is how you ship one.
    """
    try:
        from harness.personality import persona_layers as PL
        d = PL.persona_dir()
        name = (file or "").strip()
        if not _FRAG_NAME.match(name) or os.path.basename(name) != name:
            return {"ok": False, "error": "bad fragment name: %r" % name[:60]}
        target = os.path.abspath(os.path.join(d, name))
        if os.path.dirname(target) != os.path.abspath(d):
            return {"ok": False, "error": "fragment would land outside the persona directory"}
        os.makedirs(d, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(text if text.endswith("\n") else text + "\n")
        logger.info("[persona] fragment written: %s (%d chars)", name, len(text))
        res = _persona_layers()
        res["saved"] = name
        # Say it plainly: the prefix is snapshot-cached, so this changed a FILE, not her.
        res["note"] = ("saved — her prefix is snapshot-cached for the process lifetime, so "
                       "this applies from the next session, not this one")
        return res
    except Exception as exc:
        return {"ok": False, "error": str(exc)}




def _persona_set(text: str) -> Dict[str, Any]:
    """The persona editor: write persona.md (voice changes on the next turn). Records a
    provenance memory that the operator edited it (MEM-OKF v2 §M1 / §P1)."""
    try:
        with open(_persona_path(), "w", encoding="utf-8") as f:
            f.write(text)
        try:
            from harness.skills.memory import remember
            remember("The operator edited Kairos's persona.", source="operator")
        except Exception as _swx:
            _swallowed(logger, "_persona_set", _swx, lane="server")
        return {"ok": True, "bytes": len(text)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
# `create_flask_app` was DELETED here (2026-08-24 audit, D1): ~120 lines with no
# caller (`run()` unconditionally serves stdlib) that had become a DRIFTED twin —
# no shutdown counting, no origin guard, no /v1/chat, and a /v1/models that still
# carried the label-that-lied bug the live route documents as fixed. A dead near-
# copy of a live server is §0 waiting for someone to start it. (The four module
# globals below shared its block and were nearly deleted with it — the splice ate
# them once and G-TURN-EPILOGUE caught it within the hour.)

# WHEN HE LAST SPOKE. The room needs it to know whether she is alone, and nothing
# was tracking it — the kairos ticker has its own idea of idleness inside the
# scheduler, but nothing the gateway could report.
# ── HOW SHE SOUNDS WHEN NOBODY ASKED (2026-08-03) ────────────────────────────────────
# Both unprompted paths — the follow-on after a cut-off reply, and the kairos speak-up —
# generated at temperature 0.0. Greedy decoding makes "say something unprompted" a pure
# function of context: two quiet moments that look alike produce the same words, exactly.
# His transcript has her opening "I watch you for a moment, my expression unreadable, just
# letting the silence settle between us like it's something..." twice, diverging only at
# word sixteen — far enough apart for worth_saying to pass it, close enough that he read
# it as a stuck record.
#
# ONE DICT, TWO CALL SITES. They had drifted apart once already (one carried a repetition
# penalty and the other did not); a sampling policy spelled out twice is a sampling policy
# that will disagree with itself. The self-repeat ban is still armed at both — temperature
# restores variation, the ban catches parroting, and neither substitutes for the other.
_UNPROMPTED_SAMPLING = _state.UNPROMPTED_SAMPLING   # -> harness/server/state.py

# `_LAST_TURN_AT` IS NOT ALIASED, ON PURPOSE. It is the one rebindable scalar here, and
# `x = _state.LAST_TURN_AT` would snapshot the value — the rebind below would then be
# invisible to every reader. Reached as `_state.LAST_TURN_AT` at both of its sites.
_CHAT_SESSIONS = _state.CHAT_SESSIONS        # -> harness/server/state.py
_CHAT_SESSIONS_MAX = _state.CHAT_SESSIONS_MAX




def _session_transcript(body: Dict[str, Any], append: bool = True) -> list:
    """Resolve the canonical message list for this request (mutated in place by the turn).

    append=False is the READ. This function is a mutating accessor with a read-only name,
    and the continuation closures called it a second time mid-turn — so every kairos
    continuation appended the SAME user turn again, breaking Gemma's strictly-alternating
    template (the malformed-prompt bug the SSE continuation documents) and diverging the
    persist-KV cache. A reader must be able to say it is only reading."""
    sid = body.get("session_id")
    msgs = list(body.get("messages", []))
    if not sid:
        return msgs                        # stateless fallback (old behavior)
    canon = _CHAT_SESSIONS.get(sid)
    if canon is None:
        if len(_CHAT_SESSIONS) >= _CHAT_SESSIONS_MAX:
            _CHAT_SESSIONS.pop(next(iter(_CHAT_SESSIONS)))
        canon = msgs                       # first sight: seed from the client's history
        _CHAT_SESSIONS[sid] = canon
    elif append:
        new_user = next((m for m in reversed(msgs) if m.get("role") == "user"), None)
        if new_user is not None:
            canon.append(dict(new_user))   # append ONLY the new user turn
    return canon


# ── THE DAY BOUNDARY LIVES IN day.py (2026-09-11, Stage 4 of the split) ───────────
# The extraction the Stage 3 receipt named as owed: turn.py's `_settle_turn` reached back
# across a module edge for `_append_day_turn`, and that shim points at day.py now.
# Re-exported here because this file still calls into the boundary (`/v1/start` seeds from
# it, the restart route and the chat handler read the transcript helpers) and because the
# gates import these out of `app` — `g_day_transcript`, `g_consolidate`, `g_own_time`,
# `g_synthetic_quarantine`. A re-export keeps every one of those working while the
# definitions live somewhere a person can find.
#
# `start_ha_poller` deliberately did NOT go: it sat in the middle of that region of the
# file and shares nothing with the boundary but its neighbourhood. Adjacency is not a seam.
from harness.server import day as _day  # noqa: E402
_CONSOLIDATE_STATE = _day._CONSOLIDATE_STATE
_consolidate_marker = _day._consolidate_marker
_consolidate_last_day = _day._consolidate_last_day
_consolidate_mark = _day._consolidate_mark
_day_transcript_path = _day._day_transcript_path
_append_day_turn = _day._append_day_turn
_seed_kairos_from_day = _day._seed_kairos_from_day
_read_day_transcript = _day._read_day_transcript
_recent_transcript = _day._recent_transcript
_chat_from_rows = _day._chat_from_rows
_longest_session = _day._longest_session
_from_his_last_turn = _day._from_his_last_turn
_continuable_history = _day._continuable_history
_reseed_own_time_canon = _day._reseed_own_time_canon
_narratable = _day._narratable
_longest_transcript = _day._longest_transcript
run_consolidation = _day.run_consolidation
_day_key = _day._day_key
_quiet_for = _day._quiet_for
start_consolidation_ticker = _day.start_consolidation_ticker


def start_ha_poller() -> None:
    """Ask Home Assistant for the handful of things no sensor of ours can produce.

    OFF UNLESS CONFIGURED. No token means this returns immediately and no thread is made,
    so shipping the framework enabled costs nothing and surprises nobody.

    WHY POLL AT ALL, rather than have Home Assistant push. A push needs a webhook, which
    needs a URL that Home Assistant can reach and a secret to authenticate it, which is two
    more things to configure and one more thing that can be pointed at from outside. Pulling
    needs a token we already have. The cost is latency, and the poll interval bounds it.

    WHY SIXTY SECONDS for a signal that refreshes every ten minutes. Not to catch it sooner
    than it changes — to bound how badly it can be MISDATED. The bridge records each reading
    with Home Assistant's own timestamp, and skips anything too old to date honestly; a slow
    poll would mean routinely arriving at a reading that has already aged out."""
    try:
        from harness.homeassistant import bridge as _ha_bridge
        from harness.homeassistant import client as _ha_client
    except Exception as exc:                          # pragma: no cover - import guard
        logger.warning("[home-assistant] framework unavailable: %s", exc)
        return
    if not _ha_client.configured():
        logger.info("[home-assistant] off (no token) — nothing will be polled")
        return
    try:
        every = float(os.environ.get("SP_HA_POLL_S", "60") or 60)
    except ValueError:
        every = 60.0

    def _loop():
        # A COUNTER, NOT A LOG LINE PER POLL. Sixty seconds forever is 1,440 lines a day
        # saying "nothing changed", which is how the one line that matters gets lost.
        quiet = 0
        while True:
            time.sleep(every)
            try:
                r = _ha_bridge.poll_once()
                if r.get("stored"):
                    logger.info("[home-assistant] stored %d reading(s) from %d entit(ies)",
                                r["stored"], r.get("seen") or 0)
                    quiet = 0
                elif not r.get("ok"):
                    quiet += 1
                    # Only on the first failure and then hourly: Home Assistant restarting
                    # for an upgrade should not fill the log, but a token revoked three
                    # weeks ago should not be invisible either.
                    if quiet == 1 or quiet % 60 == 0:
                        logger.warning("[home-assistant] %s", r.get("why") or "unreachable")
            except Exception as exc:
                logger.warning("[home-assistant] tick failed: %s", exc)

    _thr.Thread(target=_loop, name="home-assistant", daemon=True).start()
    logger.info("[home-assistant] polling %s every %ds", _ha_client.url(), int(every))












def _ws_rel(raw: str) -> str:
    """A caller-supplied workspace path -> a safe relative one, or ValueError.

    REFUSE, NEVER SANITISE — and I broke my own rule here first time. The original
    did `raw.lstrip("/")`, which turns "/tmp/OWNED.md" into "tmp/OWNED.md": the
    write then lands INSIDE the workspace, so nothing escapes, but it is not what
    the caller asked for and nobody is told. Silently reinterpreting a path is how
    you end up with files where nobody expects them, and it is one small step from
    the version of the same bug that does escape.

    So an absolute path is an ERROR, a drive letter is an ERROR, and a leading dot
    is an ERROR. The containment check on the resolved path still runs after this;
    this is the first of the two independent checks, not a replacement for it."""
    r = (raw or "").replace("\\", "/")
    if not r:
        raise ValueError("a path is required")
    if r.startswith("/") or r.startswith("~"):
        raise ValueError("absolute paths are not accepted — give a path inside the workspace")
    if len(r) > 1 and r[1] == ":":
        raise ValueError("drive-qualified paths are not accepted")
    if r.startswith("."):
        raise ValueError("a path may not start with '.'")
    return r












def _sd_turn_start() -> bool:
    """Open a turn. False means she is shutting down and this one must not run.

    ONE PAIR OF HELPERS, TWO CHAT PATHS. `/v1/chat` and `/v1/chat/completions` both
    generate, and this file's own comments record five separate hooks that were wired
    into one of those two and so were wired into neither. Named functions rather than
    an inline import at each site so the pair is grep-able and cannot drift apart.

    THIS IS ALSO WHERE "NOTHING NEW STARTS" IS ENFORCED. The spec said quiesce sets a
    flag "the turn paths check" — and until 2026-08-06 NOTHING read it: `is_shutting_down`
    had no caller outside its own gate. A turn arriving after the daemon was killed would
    have gone straight at a dead socket. The flag and its reader landed together this time.

    NEITHER MAY RAISE. A counter for a nicety must never be able to fail a turn — if the
    shutdown module is somehow unimportable, the cost is a shutdown that abandons instead
    of waiting, not a chat that 500s. So an import failure opens the turn.
    """
    try:
        from harness.control import shutdown as _sd
        # ATOMIC refuse-or-count (2026-08-24 audit, B9): the old check-then-act pair
        # (`is_shutting_down()` then `note_turn_start()`) took the lock twice, and a
        # quiesce landing in the gap let the ladder sample _IN_FLIGHT == 0 with a turn
        # about to run. One call, one lock.
        if not _sd.begin_turn():
            return False
        # AND THE TURN METER (2026-08-21): the engine-agnostic "is she generating" —
        # what a foreign endpoint cannot tell us and the daemon's tokens_per_sec did.
        from harness.inference import turn_meter as _tm
        _tm.start()
    except Exception as exc:
        logger.warning("[gateway] in-flight counter (start) skipped: %s", exc)
    return True


def _sd_turn_end() -> None:
    """The other half of _sd_turn_start. Always called from a `finally`."""
    try:
        from harness.control import shutdown as _sd
        _sd.note_turn_end()
        from harness.inference import turn_meter as _tm
        _tm.end()
    except Exception as exc:
        logger.warning("[gateway] in-flight counter (end) skipped: %s", exc)


def _native_chat_sse(body: Dict[str, Any]) -> Iterator[bytes]:
    """The console's native /v1/chat — a thin shell whose ONE job is the invariant the
    body cannot hold for itself (2026-08-24 audit, B1): however this generator exits,
    the turn's debts are paid. The body used to claim its closing edge lived "in a
    `finally` far below"; there was no finally, and five exits (the recall decline, the
    roleplay offer, and any disconnect/abort at the drain-loop yield) skipped capture,
    the day transcript, mark application and the receipts flush.

    The division of labour: once the worker thread exists, ITS finally pays
    (generation completes even if the client is gone — he aborted the display, not the
    turn). Before the thread exists, the early-exit returns pay for themselves, and
    this shell's finally is the floor for everything else — a disconnect mid-warm-gate,
    an exception in the pre-turn spine. The `latch` makes all of that one payment."""
    _st: Dict[str, Any] = {"human": "", "thread_started": False,
                           "settled": {"done": False}}
    try:
        yield from _native_chat_sse_body(body, _st)
    finally:
        if not _st["thread_started"]:
            _settle_turn(_st["human"], "", record=False, marks=False,
                         capture=bool(_st["human"]), latch=_st["settled"])


def _native_chat_sse_body(body: Dict[str, Any], _st: Dict[str, Any]) -> Iterator[bytes]:
    """The console's native /v1/chat: {messages} -> SSE data: {...} -> [DONE], run through the
    streaming AGENT (tool calling). Always entered through _native_chat_sse, which owns
    the turn-epilogue invariant.

    ADR-006 §D3 — SSE v2 TYPED EVENTS. The stream now carries, alongside the {delta} token
    events (unchanged, backward-compatible), typed events a product UI can render:
      {"tool": {...}}     a tool call the model made (render as a card)
      {"persona": {...}}  the live personality state (render as a chip)
    A client that only reads `delta` is unaffected (it ignores the others)."""
    _state.LAST_TURN_AT = time.time()
    # PHASE TIMING (live-play 2026-07-11: 40 s turns for 3-token answers — the cost is
    # NOT decode. "Name every phase so the thief cannot hide again.") The init used to
    # sit ~400 lines DOWN, after the warm gate, the image, the arm and the whole
    # pre-turn spine — so the one phase ever named ("pre-turn") measured the roleplay
    # hook alone, and the ten-minute first turn had to be diagnosed from the daemon's
    # log instead of this one (2026-08-24 audit, standing item 3). From the top now,
    # and the generate/epilogue phases are named where they end.
    _t_phase = time.time()
    _t_start = _t_phase

    def _phase(name: str) -> None:
        nonlocal _t_phase
        now = time.time()
        logger.info("[gateway] phase %-14s %.1fs", name, now - _t_phase)
        _t_phase = now

    # HIS TURN STARTS HERE, and the scheduler is told so it does not start one of hers on
    # top of it. The closing edge is _settle_turn's first debt — paid by the worker
    # thread's finally, by the early-exit returns, or by the shell's finally, whichever
    # arrives first. (This comment used to claim a `finally` that did not exist; the
    # 2026-08-24 audit found five exits that skipped the closing edge entirely.)
    try:
        from harness.kairos import scheduler as _ks_turn
        _ks_turn.note_user_turn(True)
    except Exception as _swx:
        _swallowed(logger, "_native_chat_sse_body", _swx, lane="server")
        _ks_turn = None
    from harness.agent import agent_chat_stream
    from harness.inference import InferenceConfig
    import queue as _queue
    import threading as _threading
    # WARM GATE: never race the load-time prefill on the one resident session
    # (that race cost the operator ~5 min/turn and corrupted persist bookkeeping).
    # ONLY WHEN PREWARM IS ARMED. _prewarm() is the only writer of _WARM, and it
    # only runs behind SP_GATEWAY_PREWARM=1 (app.py HTTP startup). A standalone
    # gate that called this function waited 900s for an event nothing would set —
    # g_pk2_spine2_offline / g_pk2_sse_v2_offline / g_mempolicy_v3_offline, named
    # `_offline` and not. If prewarm is off there is nothing to wait for.
    import os as _os_warm
    if _os_warm.environ.get("SP_GATEWAY_PREWARM") == "1" and not _WARM.is_set():
        _t_wait = time.time()
        while not _WARM.wait(4.0):
            yield ("data: " + json.dumps({"hb": int(time.time()), "warming": True}) + "\n\n").encode()
            if time.time() - _t_wait > 900:
                break
        logger.info("[gateway] warm gate released after %.0fs", time.time() - _t_wait)
    # auto_recall PASSTHROUGH (ADR-008 composition gate): default False (the agent uses tools,
    # not the daemon's recall), but a client may arm the daemon-side L5 path per request —
    # required to gate recall∘L5 composition through the gateway.
    # P5a certified-float serving (2026-07-11): profile decode.byteexact=false
    # maps to SP_GATEWAY_BYTEEXACT=0 — serving turns run the float path (cold
    # 2.1k-token float prefill proved coherent; certification = g_float_parity).
    # An EXPLICIT client byteexact always wins (auditable checkbox, gate probes),
    # and the daemon's own default stays byteexact for anything not via here.
    # ── ATTACHED IMAGE (2026-07-31) ──────────────────────────────────────────
    # The console's paperclip. The agent loop cannot carry residual frames — it
    # speaks in messages and tool results — so an attachment goes through the SAME
    # path her `look_at` tool uses: her own vision tower, injected at 258880, and
    # what she saw comes back as text that enters the turn as HER OBSERVATION.
    # It is not a caption from some other model; it is the served checkpoint's own
    # eyes, one step earlier in the same turn.
    # ── THE TURN'S ACTS, KEPT FOR THE RECORD (2026-08-30, his report: "chips still
    # vanish on refresh — only ◆warm ❧soft show"). Marks survive a refresh because the
    # day writer parses them back out of her text; the ACTS row — tools, wear, recall,
    # what she looked at — exists only as SSE events, so the restore had nothing to
    # draw. Every chip-worthy emit below also appends a trimmed copy here, and
    # _pay_turn_debts hands the list to _settle_turn → _append_day_turn, which files
    # it beside the marks. Trimmed AT APPEND so a verbose tool result cannot ride
    # into the record; the writer caps the count.
    _acts: list = []

    def _act(ev: dict) -> None:
        try:
            if len(_acts) < 24:
                _acts.append(ev)
        except Exception as _swx:
            _swallowed(logger, "_act", _swx, lane="server")

    _img = body.get("image_b64") or ""
    if _img:
        try:
            import base64 as _b64, io as _io
            import numpy as _np
            from PIL import Image as _PIL
            from harness.skills import sight as _sight
            _raw = _b64.b64decode(_img.split(",", 1)[-1])
            _arr = _np.asarray(_PIL.open(_io.BytesIO(_raw)).convert("RGB"), dtype=_np.uint8)
            _seen = _sight._describe(_arr, "Describe this image plainly and completely.")
            _msgs = list(body.get("messages") or [])
            for _i in range(len(_msgs) - 1, -1, -1):
                if _msgs[_i].get("role") == "user":
                    _txt = _msgs[_i].get("content", "")
                    _msgs[_i] = {**_msgs[_i], "content":
                                 f"{_usr.say('({He} attached an image. You looked at it and saw: ')}{_seen})\n\n{_txt}"}
                    break
            body = {**body, "messages": _msgs}
            # DISPLAY SLICE ONLY — she already has the full _seen injected above.
            # 400 starved the chat chip's expanded view (2026-08-21, the white-
            # jumper photo); the event now carries enough to read whole.
            _act({"image": {"seen": _seen[:220]}})
            yield ("data: " + json.dumps({"image": {"seen": _seen[:1600]}}) + "\n\n").encode()
        except Exception as _exc:
            yield ("data: " + json.dumps({"image": {"error": str(_exc)[:200]}}) + "\n\n").encode()
    import os as _os0
    _bx = _bx_default(body.get("byteexact"))
    # ── THE KNOB IS THE FLOOR; AN EXPLICIT REQUEST STILL WINS (2026-08-02) ────────────
    # These were hardcoded here, so the ROOM — which sends none of them — ran on
    # max_tokens=192 and had no way to change it short of editing this file. The console
    # page had the only controls in the system, as per-request body fields. Now the
    # defaults come from the tuning registry (live, no restart) and a client that names a
    # value still overrides it, so the console's per-turn inputs keep working exactly.
    # ── DO NOT SEND WHAT WAS NEVER SENT (2026-08-02, and this one degraded her) ───────
    # The first cut of this block injected top_p=0.95 and top_k=40 as DEFAULTS. Those two
    # had never been sent on this path at all: InferenceConfig leaves them None, None is
    # omitted from the daemon payload, and the daemon used its own. The numbers came off
    # console/index.html's input boxes, which are a retired model's tuning.
    #
    # This is the eot_bias bug, exactly, five days later: a decode default that belongs
    # to another model, injected into a path that had been letting the daemon decide. The
    # symptom was the same shape too — she came back coherent for a paragraph and then
    # degenerated into "+dehighoes", "-ing", "DEUNGERS_T:" and underscore soup. top_k=40
    # truncates hard on a 26B MoE and repetition_penalty then has nowhere good to go;
    # max_tokens 192 -> 900 gave it four times as long to unravel.
    #
    # So the KNOBS EXIST AND ARE HONOURED, but only when the operator has actually set
    # one. Unset means unsent, which is what the daemon was getting before today.
    _tp, _tk = _knob_set("decode.top_p"), _knob_set("decode.top_k")
    cfg = InferenceConfig(temperature=body.get("temperature", _knob("decode.temperature", 0.6)),
                          top_p=body.get("top_p", _tp),
                          top_k=body.get("top_k", _tk),
                          repetition_penalty=body.get(
                              "repetition_penalty", _knob("decode.repetition_penalty", 1.3)),
                          eot_bias=_eot_default(body.get("eot_bias")),
                          max_tokens=body.get("max_tokens", _knob("decode.max_tokens", 512)),
                          byteexact=_bx,
                          auto_recall=bool(body.get("auto_recall", False)))
    typed = body.get("typed_events", True) is not False   # opt-out for pure-delta clients

    # persona-state event (once, up front) so the UI can show voice/mood/traits for this turn.
    if typed:
        try:
            path = _persona_path()
            with open(path, encoding="utf-8") as f:
                from harness.personality.persona_file import parse_persona
                _, state = parse_persona(f.read())
            if state:
                yield ("data: " + json.dumps({"persona": state}) + "\n\n").encode()
        except Exception as _swx:
            _swallowed(logger, "_act", _swx, lane="server")

    # The agent's on_tool callback fires on a worker thread; funnel tool events through a queue
    # so they interleave with the streamed answer tokens on the SSE wire.
    evq: "_queue.Queue" = _queue.Queue()

    def on_tool(name, args, result):
        _act({"tool": {"name": name, "result": str(result)[:120]}})
        evq.put({"tool": {"name": name, "args": args, "result": str(result)[:600]}})

    def on_look(ev):
        # only the settled phase is worth the record; 'start' is stream progress
        if isinstance(ev, dict) and ev.get("phase") != "start":
            _act({"looking": {"phase": ev.get("phase"),
                              "q": str(ev.get("q") or ev.get("tool") or "")[:80]}})
        evq.put({"looking": ev})

    # ── ADR-008 PRE-TURN SPINE (both default-off; null floor = wave-3 behavior) ──
    #  SP_SPINE_RECALL=1  : ranked memory recall → inject the facts as a system note +
    #                       emit a typed {"recall": facts} event (observable, gateable).
    #  SP_SPINE_TOOLSET=1 : adaptive tool tier — the turn advertises the RIGHT ≤6 tools
    #                       (coding/memory/core) instead of one fixed set.
    import os as _os
    msgs = _session_transcript(body)
    # ── ARM THE TURN *BEFORE* ANYTHING READS THE MEMORY LANE (field, 2026-07-29) ─────
    # Tthe operator's call used to sit ~110 lines BELOW, after the pre-turn spine had already run.
    # _arm_turn is what hands the memory lane HIS ACTUAL WORDS (M.set_question), and
    # ownership — whose store a question is about — is resolved from them. So the recall
    # decider was answering THE PREVIOUS TURN'S QUESTION, every turn, on this path.
    #
    # RECEIPT, from the console:
    #     you: do you remember my cat's name?
    #     ◈ recall ["My name is Kairos."]
    # She answered "Tuffy" correctly — from the STANDING WORLD BLOCK, which had it — while
    # the recall note handed her a self-row, because _QUESTION still held whatever came
    # before. The same lag explains the earlier transcript: "are you male or female?"
    # recalled ["I am male"] because it was still scoped by the PRIOR question ("my cat's
    # name" -> HIM), so it answered about him.
    #
    # g_asked.py already had this filed in a comment — "_QUESTION is a process-wide
    # global, so any path that forgets to set it inherits the last turn's subject" — and
    # the OpenAI path at the top of this file has always called _arm_turn first. One
    # invariant, two paths, enforced in one; the unguarded path is the one a human uses.
    # SHARED STATE is now a ContextVar (G-AUTHOR-CTX, 2026-08-19). This still has to
    # be FIRST: a per-context slot set too late is still the previous turn's subject.
    _human = _arm_turn(msgs, synthetic=_syn_of(body))  # what he TYPED, and whether anyone typed it
    _st["human"] = _human        # the shell's finally needs it for a pre-thread exit
    turn_tools = None
    turn_extra = None
    user_text = next((m.get("content", "") for m in reversed(msgs)
                      if m.get("role") == "user"), "")
    want_recall = _os.environ.get("SP_SPINE_RECALL", "0") == "1"
    want_toolset = _os.environ.get("SP_SPINE_TOOLSET", "0") == "1"
    # HINDSIGHT recall hygiene (live console): spine recall fired on greetings/acks and
    # surfaced junk episodes ("hi there!" x3) into the note. QONLY-style gate: only
    # inject recall on turns that actually ASK something (mirrors the daemon L5 QONLY).
    _t = (user_text or "").strip().lower()
    _first = _t.split()[0] if _t.split() else ""
    _looks_q = _t.endswith("?") or _first in {
        "what", "who", "where", "when", "why", "how", "which", "do", "does",
        "did", "is", "are", "am", "can", "could", "remind", "recall", "tell"}
    # ── THE LANE POLICY IS A PURE FUNCTION NOW (Tier 2, INVARIANT-ROADMAP.md) ──────────
    # QONLY, the profile-selected spine authority (HINDSIGHT 2026-07-10: the daemon-L5
    # delivery re-prefills + clears the committed cache — the "minutes then [aborted]"
    # pattern), and the one-authority guard (G-PK2-RECALL-L5-COMPOSE: free composition
    # REFUTED on the metal — "favorite color?" -> "Human blood is green") all live in
    # spine.authority_lane(), enumerated exhaustively by G-LANE-TABLE. The theorem held
    # over every cell: NEVER BOTH AUTHORITIES ON ONE TURN.
    from harness.control.spine import authority_lane as _lane
    _auto, want_recall, _ev = _lane(
        _os.environ.get("SP_GATEWAY_AUTHORITY", "l5").lower(),
        cfg.auto_recall, want_recall, _looks_q)
    cfg.auto_recall = _auto
    if _ev and typed:
        yield ("data: " + json.dumps({"authority": _ev}) + "\n\n").encode()
    if (want_recall or want_toolset) and user_text:
        try:
            from harness.control.spine import run_pre_turn, toolset_for
            _lane_get = _start_lane(user_text, _looks_q) if want_recall else None   # parallel (D §4)
            _, decisions = run_pre_turn(user_text, recall=want_recall, toolset=want_toolset)
            if _lane_get is not None and not any(d.kind == "inject_recall" for d in decisions):
                # the spine found nothing: the lane alone may still have a moment to offer
                _lane_only = _lane_lines([], _lane_get, 10 ** 6)
                if _lane_only:
                    from harness.control.spine import Decision as _Dec
                    decisions = list(decisions) + [_Dec(kind="inject_recall",
                                                        payload={"facts": [], "lane_lines": _lane_only})]
            for dec in decisions:
                if dec.kind == "decline_recall":
                    # P1b-2b MEM-OKF attr-gate (private-secret, absent attribute):
                    # the fixed decline streams with ZERO model inference — the
                    # turn never reaches the daemon, so confabulation/leak of the
                    # secret's other attributes is impossible by construction.
                    msg_text = dec.payload.get("message", "")
                    if typed:
                        yield ("data: " + json.dumps({"recall_decline": True}) + "\n\n").encode()
                    yield ("data: " + json.dumps({"delta": msg_text}) + "\n\n").encode()
                    msgs.append({"role": "assistant", "content": msg_text})
                    # A DECLINE IS STILL A TURN (2026-08-24 audit, B1): he was spoken
                    # to, so the day records it and his latch is released NOW, not by
                    # the 900 s timeout. marks=False — a fixed line has no marks.
                    _settle_turn(_human, msg_text, marks=False, latch=_st["settled"])
                    yield b"data: [DONE]\n\n"
                    return
                if dec.kind == "inject_recall":
                    facts = dec.payload.get("facts", [])
                    if facts or dec.payload.get("lane_lines"):
                        # ── A MEMORY IS CONTEXT, NOT AN ORDER. AGAIN. (2026-07-13) ──────
                        # This note used to read:
                        #
                        #     "Relevant facts from your long-term memory (USE THEM
                        #      FAITHFULLY; NEVER CONTRADICT THEM): ..."
                        #
                        # From the operator's transcript, with recall serving her "I like
                        # chatting with you too":
                        #     you: you like them?
                        #     her: I like them.
                        # She was not being terse. SHE WAS OBEYING. Told never to contradict
                        # a list of things she supposedly likes, the safest reply available
                        # is to agree with it in as few words as possible.
                        #
                        # This is the counterfact bug — "authoritative for this conversation,
                        # overrides prior knowledge, answer from this fact" — which I fixed
                        # in the DAEMON's recall lane and then did not look for anywhere
                        # else. There were two recall lanes. I fixed one. Same week, same
                        # shape as every other bug: an invariant enforced in one of two
                        # paths is enforced in neither.
                        #
                        # It is framed as knowledge now, and framed by OWNER, exactly like
                        # the recall() tool — because "I like rain" means different things
                        # depending on whose sentence it is, and she has already lost her
                        # name and her gender to that ambiguity once each.
                        from harness.skills import lifecycle as _lc
                        lines = []
                        for f in facts:
                            t = _lc.strip_prefix(str(f)).strip()
                            if t:
                                lines.append("  - " + t)
                        # THE NOTE MUST BE UNSPEAKABLE (field transcript 2026-07-15):
                        # she IMITATED this note's register aloud — "(You recall that
                        # Sam is a cat person… not directly related.)" opened one
                        # reply and WAS another, and her own imitation then sat in the
                        # transcript and got echoed. The note now says what notes never
                        # said: it does not exist out loud.
                        # THE CANDIDATE LANE (2026-08-22, D §4): the spine's lines first, then —
                        # only below the early-exit count — up to two labelled moments from the lane
                        if dec.payload.get("lane_lines"):
                            lines += list(dec.payload["lane_lines"])
                        elif _lane_get is not None:
                            try:
                                from harness.tuning import registry as _tr_l
                                _ee = int(_tr_l.get("aux.early_exit_hits") or 3)
                            except Exception as _swx:
                                _swallowed(logger, "on_look", _swx, lane="server")
                                _ee = 3
                            lines = _lane_lines(lines, _lane_get, _ee)
                        # LEAN, BECAUSE IT ACCUMULATES (2026-08-29 audit, C16). The note
                        # is written into the canonical row and CANNOT be removed later
                        # (the canon must stay the exact bytes the daemon extends), so
                        # every recalled turn adds its note for the rest of the evening.
                        # The 330-char discipline paragraph repeated 20x was ~1,800
                        # tokens of the same instruction — and the discipline already
                        # stands in her prefix. One clause here; the facts carry it.
                        # The head is span_steer's constant (same bytes as before) so the
                        # memory dial can find this note on the wire; see span_steer.py.
                        from harness.inference.span_steer import RECALL_NOTE_HEAD
                        note = RECALL_NOTE_HEAD + "\n".join(lines)

                        # ── AND IT IS SCOPED TO THIS TURN. ──────────────────────────────
                        # It used to be inserted as a standing SYSTEM message into the
                        # canonical transcript, where it stayed FOREVER. Ten recalled turns
                        # in, she was carrying ten separate standing orders never to
                        # contradict ten piles of half-remembered chatter — which is why
                        # turns with NO recall at all had also gone monosyllabic ("how are
                        # you feeling?" -> "Good."). The clamp accumulated.
                        #
                        # It now rides on the user turn it belongs to. That keeps it scoped
                        # (it reads as background for THAT question, not as a law of the
                        # conversation) AND keeps the canonical transcript exactly what the
                        # daemon saw — so the next turn is still a strict extension of the
                        # persist-KV cache. Copying the list here instead would have been
                        # worse than the bug: agent_chat_stream runs with mutate_messages=
                        # True, so her reply is appended INTO this list, and a copy would
                        # have silently dropped every one of her replies from the next
                        # turn's history.
                        for _i in range(len(msgs) - 1, -1, -1):
                            if msgs[_i].get("role") == "user":
                                msgs[_i] = dict(msgs[_i])
                                msgs[_i]["content"] = (msgs[_i].get("content", "")
                                                       + "\n\n" + note)
                                break
                        _act({"recall": [str(x)[:120] for x in (facts or [])][:6]})
                        if typed:
                            yield ("data: " + json.dumps({"recall": facts}) + "\n\n").encode()
                elif dec.kind == "select_toolset":
                    core, extra = toolset_for(dec.payload.get("tier", "core"))
                    if core:
                        turn_tools, turn_extra = core, extra
                        if typed:
                            yield ("data: " + json.dumps(
                                {"toolset": dec.payload.get("tier")}) + "\n\n").encode()
        except Exception as exc:
            logger.warning("[gateway] pre-turn spine skipped: %s", exc)

    # ── WHAT HAS GONE QUIET, ON THE TURN HE ASKS ABOUT IT ────────────────────────────────
    # person.silences() has been reachable on ONE path (reflect_tick, behind 600s idle +
    # 1800s cooldown + a bits bar), so the single signal in this system that is NOT retrieval
    # could only ever arrive as an unprompted remark. It has never informed a REPLY.
    #
    # Topic-gated on purpose: it rides the turn only when the quiet thing overlaps what he
    # JUST ASKED. Ambient "you've stopped talking about X" is the sentence G-SILENCE exists to
    # prevent; "he raised the GPU and she knows he has not raised it in a while" is context.
    #
    # It rides on the USER TURN, not as a standing system message, for the reason the recall
    # note learned the hard way: a standing note accumulates, and ten of them read as ten
    # standing orders. Same placement, same unspeakable framing, same turn scope.
    # Off by default and inert regardless until the attention ledger is deep enough
    # (harness/skills/silence.py::MIN_LEDGER_DAYS).
    if user_text:
        try:
            from harness.skills.silence import note_for_question
            _qnote = note_for_question(user_text)
            if _qnote:
                for _i in range(len(msgs) - 1, -1, -1):
                    if msgs[_i].get("role") == "user":
                        msgs[_i] = dict(msgs[_i])
                        msgs[_i]["content"] = msgs[_i].get("content", "") + "\n\n" + _qnote
                        break
                if typed:
                    yield ("data: " + json.dumps({"silence": True}) + "\n\n").encode()
        except Exception as exc:
            logger.warning("[gateway] silence note skipped: %s", exc)

    # ── SHE IS TOLD (2026-08-23, anonymous mode) ─────────────────────────────────────
    # A companion who says "I'll remember that" into a mode that keeps nothing is lying to
    # him with her whole personality, and it is the harness that made her do it. So the
    # switch is not hidden from her: one line on HIS turn, the same placement and the same
    # unspeakable framing as the recall and silence notes.
    #
    # WHY NOT THE STANDING BLOCK, where facts about her life live: it is the cached KV
    # prefix, and this toggles mid-evening by design. A mutable fact in the prefix costs a
    # cold re-prefill every time it moves — the same reason her clothes are a per-turn note.
    try:
        from harness.control import anon as _anon_n
        _annote = _anon_n.note()
        if _annote:
            for _i in range(len(msgs) - 1, -1, -1):
                if msgs[_i].get("role") == "user":
                    msgs[_i] = dict(msgs[_i])
                    msgs[_i]["content"] = msgs[_i].get("content", "") + "\n\n" + _annote
                    break
            if typed:
                yield ("data: " + json.dumps({"anon": True}) + "\n\n").encode()
    except Exception as exc:
        logger.warning("[gateway] anon note skipped: %s", exc)

    # ── HIS BODY, PER TURN, IN THE SYSTEM LANE (2026-08-26) ─────────────────────────
    # THREE PLACES THIS COULD HAVE GONE, and two of them are already known to be wrong:
    #
    #   the cached prefix   NO. It is KV token 0 and frozen between the 04:00 refreshes.
    #                       A heart rate in it is either stale within the minute or
    #                       re-prefills the whole conversation every time it moves —
    #                       exactly what system_bundle() and the "when this session began"
    #                       relabel were built to stop.
    #   stapled to his turn NO, and this one is measured. The wardrobe staple taught her to
    #                       read a parenthetical as HIS assertion and as an order, and cost
    #                       2142 + 2293 characters of scratchpad instead of talking
    #                       (2026-08-19). The comment eighty lines below says it plainly:
    #                       do not put the staple back.
    #   a system row        YES — the shape the roleplay director note already uses. It
    #                       does not ride on his words, so it cannot read as him telling
    #                       her something, and the `_tel` sentinel marks it so the same
    #                       observation is never said twice.
    #
    #                       THAT SENTINEL USED TO MEAN "remove and re-insert each turn,
    #                       so the persist-KV cache never diverges on stale ones", and
    #                       that was exactly backwards — see the 2026-08-28 note below.
    #                       It now means "find the last one and say nothing if it still
    #                       holds".
    #
    # AND IT IS SELF-LIMITING, which is why it is safe where the wardrobe note was not.
    # `body.present()` is EMPTY unless something is actually happening — no watch, stale
    # readings, off the wrist, or a heart sitting flat all return "". On an ordinary quiet
    # turn this costs zero tokens, so it is not a standing tax on every turn the way a
    # wardrobe line was; it appears when there is something to notice and vanishes again.
    # ── REMOVING IT IS WHAT DIVERGED THE CACHE (2026-08-28) ──────────────────────────
    # This used to be `msgs[:] = [m for m in msgs if not m.get("_tel")]` — strip every
    # note, insert a fresh one — and the comment above says why: "so notes never stack and
    # the persist-KV cache never diverges on stale ones."
    #
    # It is the removal that diverges it. The committed KV was built WITH last turn's note
    # at some position; deleting it makes this turn's prompt differ from the commit AT THAT
    # POSITION, and everything after has to be re-prefilled. MEASURED on his machine:
    #
    #     PERSIST-KV RESEAM: no byte-aligned seam at lcp 8865 (drop 12)
    #     PERSIST-KV: rewind(12) refused — full-prefill floor
    #     TURN-PHASE: prefill 8875 tok in 114781 ms (13 ms/tok)
    #
    # TWELVE TOKENS of difference cost a 9,000-token re-prefill, every turn: 172-210 s of
    # "generate" for a four-hundred-character reply. And the note's TEXT was not even
    # changing — five samples in a row read "he seems to be asleep". Position did.
    #
    # So an unchanged note is LEFT EXACTLY WHERE IT IS, which is the only way the prefix
    # survives, and a changed one is appended rather than swapped in. Old notes stay: they
    # are honest observations of what his body was doing at that point in the conversation,
    # and pruning one diverges the cache further back than adding a new one ever does.
    _prev_tel = next((m.get("content", "") for m in reversed(msgs) if m.get("_tel")), "")
    try:
        from harness.tuning import registry as _tr_b
        if bool(_tr_b.get("telemetry.turn_note", True)) and len(msgs) >= 1:
            from harness.telemetry import body as _tel_b
            _said = _tel_b.present()
            if _said and _said in _prev_tel:
                _said = ""            # already said, and saying it again costs the prefix
            if _said:
                # you-grammar and HIS body: "he" here, because she is being told about him,
                # not about herself. present_for_her's rule is about facts addressed TO
                # her; this is an observation she is being handed.
                msgs.insert(len(msgs) - 1, {
                    "role": "system", "_tel": 1,
                    "content": _usr.say("(From {his} watch, right now: %s. You noticed; you did not "
                               "measure. Use it only if it is worth a word — never "
                               "diagnose {him}, and never recite it back.)") % _said})
                if typed:
                    yield ("data: " + json.dumps({"body": _said}) + "\n\n").encode()
    except Exception as exc:
        logger.warning("[gateway] body note skipped: %s", exc)

    # ── THE MEASURED TRIAL OF THE WARDROBE NOTE (2026-08-24 audit, W4b) ──────────────
    # OFF by default (wardrobe.turn_note): the 2026-08-19 staple is the receipt below
    # for why. The operator's call on 2026-08-24 was standing-world line AS the answer (world.py
    # carries it now) PLUS a measured re-trial of the per-turn shape — ONE sentence, no
    # imperatives, the exact grammar the recall/silence/anon notes settled on. Arm it,
    # read six turns for third-person deliberation openers, keep whichever reads
    # better, receipt in the ledger.
    try:
        from harness.tuning import registry as _tr_wn
        if bool(_tr_wn.get("wardrobe.turn_note")):
            from harness.control import wardrobe as _wd_n
            _wnow = (_wd_n.wearing_now() or {}).get("words") or ""
            if _wnow:
                # you-grammar, like every note that speaks TO her (present_for_her's
                # rule: a quoted third person is a voice she absorbs)
                _wnote = "(You are wearing %s.)" % _wnow
                for _i in range(len(msgs) - 1, -1, -1):
                    if msgs[_i].get("role") == "user":
                        msgs[_i] = dict(msgs[_i])
                        msgs[_i]["content"] = (msgs[_i].get("content", "")
                                               + "\n\n" + _wnote)
                        break
    except Exception as exc:
        logger.warning("[gateway] wardrobe note skipped: %s", exc)

    # ── SHE DID NOT KNOW WHAT SHE HAD ON (2026-08-06) ────────────────────────────────
    # Live, at 02:35. She was in the flannel pyjamas she had chosen herself an hour
    # earlier in her own time:
    #
    #     him:  hey you, nice pyjamas!
    #     her:  ...you could see exactly what kind of SILK they are
    #     him:  silk? they look like Flannel to me?
    #     her:  Careful, Sam. If you start guessing my textures incorrectly...
    #
    # `calls=0` on both turns. She never looked, invented a fabric, and then defended the
    # invention AGAINST HIS CORRECTION — which is CLAUDE.md §4 exactly: her word outranking
    # his, an inference retiring an observation.
    #
    # AND SHE HAD NOTHING TO BE RIGHT FROM. Measured: the standing world block contains no
    # mention of what she is wearing, and never has. The only way for her to know was to
    # call check_wardrobe, and a person does not look themselves up to know they are in
    # pyjamas. It is not a fact she should have to retrieve; it is one she should have.
    #
    # WHY NOT THE STANDING BLOCK, which is where facts about her life live: it is cached
    # for the process lifetime under the KV-prefix law, and what she is wearing CHANGES
    # mid-session — she changes it herself. A mutable fact in the cached prefix is either
    # stale within the hour or re-prefills the whole conversation every time she moves.
    #
    # So a per-turn note was stapled onto HIS user message. That was the 2026-08-06
    # answer. 2026-08-19 measured the cost: she read the parenthetical as his assertion
    # and as an order not to contradict him, and streamed 2142 + 2293 characters of
    # scratchpad instead of talking (16:56, 17:09). check_wardrobe is the seam. A fact
    # that has to ride on his words is a fact she will treat as an instruction.
    # Do not put the staple back.

    # ROLEPLAY (console path). Same hook as the OpenAI path — a scenario OFFER short-circuits
    # the model entirely; otherwise the scene's system prompt + this turn's DIRECTOR NOTE
    # are injected into the message list before the agent runs.
    # THIS is the path that mutates msgs (mutate_messages=True keeps the canonical
    # transcript the daemon saw), so this is where "the last user message" turns into a
    # tool receipt by the end of the turn. The operator's words were taken at the TOP of this
    # function, before the pre-turn spine reads the memory lane — see the receipt there.
    # Calling _arm_turn again here would double-count the attention ledger ("he was
    # present today"), which is an observation, not an idempotent setter.
    try:
        _rp_offer = _roleplay_pre_turn(body, msgs)
        if _rp_offer:
            yield ("data: " + json.dumps({"delta": _rp_offer}) + "\n\n").encode()
            msgs.append({"role": "assistant", "content": _rp_offer})
            # the offer is a turn too — same debts as the decline above (audit B1)
            _settle_turn(_human, _rp_offer, marks=False, latch=_st["settled"])
            yield b"data: [DONE]\n\n"
            return
    except Exception as exc:
        logger.warning("[gateway] roleplay pre-turn skipped: %s", exc)

    _phase("pre-turn")

    # KAIROS: HE spoke. Her chain resets, and if she was sitting on a pending
    # continuation she yields it — he gets the floor. That is what keeps this a
    # conversation instead of two monologues interleaving.
    try:
        from harness.kairos import scheduler as _ks0
        _ks0.on_user_turn(_session_of(body), _syn_of(body))
    except Exception as _swx:
        _swallowed(logger, "_native_chat_sse_body", _swx, lane="server")

    reply_parts: list = []

    # ── THE THOUGHT CHANNEL (ADR-013, 2026-07-29) ──────────────────────────────────
    # With [decode] thinking armed, the gemma4-MoE generation prompt leaves
    # '<|channel>thought\n' OPEN and the model closes it with '<channel|>'. Everything
    # before that marker is REASONING, not speech: it must not be shown as her reply,
    # must not enter the canonical transcript (it would be re-fed as something she
    # said), and must not reach kairos, which decides whether a turn was cut off.
    #
    # It is split HERE, at the producer, so all three of those consumers see the same
    # thing. Two details that are the whole correctness of it:
    #   * the marker can arrive SPLIT ACROSS DELTAS, so a tail of len(marker)-1 is held
    #     back rather than emitted and then regretted;
    #   * if the channel is never closed (a truncated turn, a model that forgets), the
    #     buffer is flushed AS THE REPLY at end of stream. Losing her words to keep a
    #     tidy abstraction would be the worst possible trade.
    _TH_CLOSE = "<channel|>"
    import os as _os_th
    # ON THE OPENAI BACKEND THE CHANNEL IS NEVER OPEN HERE (2026-11-06, carried back from her
    # RunPod copy 2026-11-08). The sp prompt ends inside `<|channel>thought`, so the stream
    # starts in thought and waits for `<channel|>`. llama-server / vLLM parse the thought out
    # into `reasoning_content` (openai.py sends it to the thinking lane) and stream ONLY the
    # answer as content — no close marker ever comes, and assuming an open channel put her
    # whole reply on the thought lane, unspoken. G-BACKEND-SEAM §11.
    _th = {"open": (_os_th.environ.get("SP_THINKING") == "1"
                    and _os_th.environ.get("SP_ENGINE_KIND", "sp") != "openai"), "buf": ""}

    # ── ONE SEAM FOR "THIS IS SPEECH" ───────────────────────────────────────────────
    # A residual channel surface is never speech. Un-banning `<channel|>` so she can END
    # a thought also lets her emit it again, and the split below consumes only the FIRST
    # one. This used to be stripped at ONE of the THREE places a delta reaches the wire —
    # the plain branch — while the post-split `tail` and the never-closed flush went out
    # raw. Result, measured: every reply began "<channel|>Tuffy. How could I forget?".
    # Fixing the branch I happened to be looking at, again. So: one helper, defined ONCE
    # and above the loop (inside it, a zero-delta turn would leave it undefined), and
    # every path that emits speech goes through it.
    # ...AND ONE SEAM IS NOT ENOUGH IF IT CANNOT SEE THE WHOLE MARKER (2026-08-03).
    # `_say` is called PER DELTA CHUNK, and `strip_control_surfaces` is a regex over the
    # string it is handed. A marker that straddles a chunk boundary — `<chan` in one and
    # `nel|>` in the next — matches in neither, and the two halves are concatenated on his
    # screen. Measured live tonight: a reply that ended
    #
    #     "You really know how to make it hard for me to say no."
    #     <channel|>
    #     ``[MOOD:[wistful; naughty]] ...
    #
    # with the marker intact and a second whole reply behind it. The stripper was right;
    # it was being asked the wrong question.
    #
    # So HOLD BACK anything that could still become a marker. `<` opens one and `>` closes
    # it: if the tail after the last unmatched `<` has no `>`, it is not yet safe to emit —
    # keep it and prepend it to the next chunk. Bounded, so a lone `<` in prose (a comparison,
    # an arrow) cannot stall the stream forever; past the bound it was never a marker.
    _pend = {"buf": ""}

    def _say(text: str, flush: bool = False) -> None:
        # The hold+strip kernel is stream_processor.speech_delta — ONE implementation,
        # driven by G-MARKS-LEAK directly (a gate that reproduces the assembly goes
        # green while the shipped copy breaks; its own index row says so).
        # ── AND THE MARK STRIPPER WAS NEVER IN THIS PIPE (2026-08-06) ───────────────
        # THE REASON THE LEAKS NEVER STOPPED. `strip_control_surfaces` handles the model's
        # own template markers — `<channel|>`, `<thought` — and knows nothing about OUR
        # marks. `strip_tags` is the one that removes `[MOOD:tender]`, and this lane has
        # never called it. Nine widenings of the mark matcher, over a week, to a function
        # the streaming chat path does not invoke.
        #
        # It LOOKED like a stripper problem because the room strips marks a second time in
        # the browser (ui/src/room/tags.js), so the only ones he ever saw were the
        # spellings that JS file did not know — which is why every fix appeared to work
        # and then something new got through. The server was emitting all of them, always.
        #
        # Now it strips both, here, at the one seam every path that emits speech goes
        # through. The browser copy stays: it is what draws the CHIPS, and a mark it can
        # no longer find is a mark it can no longer render, so the two are kept equal
        # rather than one being deleted (G-CONTROL-SURFACE holds them equal).
        # ── AND STRIPPING THEM HERE TOOK HIS CHIPS AWAY (2026-08-06) ────────────────
        # Adding `strip_tags` to this lane an hour ago was half right and half a
        # regression, and he found the half within the hour: "no mood tags or trait tags,
        # no chips".
        #
        # THE ROOM NEEDS THE MARKS. `Chat.jsx` calls `extractTags(t.content)` on every
        # assistant turn and renders TWO things from it — the chip row, and the text with
        # the marks removed. So a mark that never arrives is not a mark that is hidden; it
        # is a chip that cannot be drawn. Stripping server-side deleted the input to the
        # feature the marks exist for.
        #
        # THE LEAK WAS NEVER THIS LANE'S FAULT. What reached his screen were the spellings
        # `tags.js` did not know — MOOD_shift, <TRAIT:>, VOICING — and that mirror has been
        # widened to the same rule the server uses. The right split is the one this file
        # has always had: the SERVER emits her marks, the CLIENT decides what to draw and
        # what to hide.
        #
        # SO WHAT ABOUT A CLIENT THAT IS NOT THE ROOM? It sees the marks, as it always did.
        # That is a real gap and the honest fix is a structured SSE event carrying the
        # marks alongside the text, so no client has to parse prose at all — ledgered
        # rather than improvised at two in the morning on top of a live conversation.
        # ── REGISTERED GAP: WHOLE-TURN RULES CANNOT FIRE PER-DELTA (2026-08-19) ────
        # strip_control_surfaces runs here on each CHUNK. Its marker-level rules work
        # (the `_pend` hold below keeps a split marker whole), but its whole-turn rules
        # — `_speech_after` ("everything before the last ***> is thought") and a
        # `<x>...</x>` pair spanning chunks — structurally cannot: the text before the
        # marker already went out on the wire. In practice the armed-thinking path is
        # covered (the `_th` buffer above holds the channel until it closes), and the
        # blocking paths see whole messages — this lane's residual exposure is an
        # UNARMED model emitting `***>` or a full ctrl-pair mid-stream. ARMING
        # CONDITION for a stateful stream stripper: a measured leak of that shape in a
        # live transcript; until then a buffer-the-whole-reply "fix" would trade her
        # streaming for a rule with no observed firing.
        from harness.inference.stream_processor import speech_delta
        out = speech_delta(_pend, text, flush=flush)
        if not out:
            return
        reply_parts.append(out)
        evq.put({"delta": out})

    def _pay_turn_debts() -> None:
        """── THE TURN'S DEBTS ARE PAID WHERE GENERATION ENDS (2026-08-24 audit, B1) ──
        Runs in the worker thread's finally. Generation completes even when the client
        is gone — he aborted the DISPLAY, not the turn; the reply is already in the
        canon and in the daemon's cache — so the record, the marks, capture and the
        receipts land on EVERY exit of the thread. The typed events ride the queue and
        are a display-only loss on a dead wire. The latch makes this a no-op when an
        early-exit return already paid."""
        final_text = "".join(reply_parts)
        receipts = _settle_turn(_human, final_text, latch=_st["settled"],
                                synthetic=(str(body.get("synthetic"))
                                           if body.get("synthetic") else None),
                                acts=_acts)
        if typed:
            # ── THE TAGS SHE ACTUALLY EMITTED THIS TURN (operator request, 2026-07-29)
            # The {persona} event at the top of the turn shows the state she STARTED
            # with; this one shows what she tagged just now. Parsed with the STRICT
            # recognisers on purpose — a badge that reported a malformed tag as real
            # would tell the operator a mood was set that was never set.
            try:
                from harness.personality.interceptor import _MOOD, _TRAIT, _VOICE
                moods = _MOOD.findall(final_text)
                voices = _VOICE.findall(final_text)
                traits = ["%s%s" % (sign, name.strip())
                          for sign, name in _TRAIT.findall(final_text) if name.strip()]
                if moods or voices or traits:
                    evq.put({"tags": {
                        "mood": moods[-1].strip() if moods else "",
                        "voice": voices[-1].strip() if voices else "",
                        "traits": traits,
                    }})
            except Exception as exc:
                logger.warning("[gateway] tag event skipped: %s", exc)
            # on a verified shift, the new state goes out as a final persona event so
            # the UI chip updates live (persistence itself is in _settle_turn and is
            # NOT display-gated — the old shape of that bug is documented there).
            try:
                if any(r.kind == "persona_shift" and r.ok and r.verified is not False
                       for r in receipts):
                    from harness.personality.persona_file import parse_persona
                    with open(_persona_path(), encoding="utf-8") as f:
                        _, state = parse_persona(f.read())
                    evq.put({"persona": state, "changed": True})
            except Exception as exc:
                logger.warning("[gateway] persona event skipped: %s", exc)
        # ── KAIROS: the turn is over. Does she have more to say? ───────────────────
        # Almost always: no. The policy (harness/kairos/impulse.py) is SILENT by
        # default and every bound is checked before the impulse is even consulted.
        # Armed AFTER _settle_turn released his latch, or the very impulse this turn
        # produces would be dropped by its own guard. Arming for a disconnected client
        # is correct: the continuation lands in the outbox and reload_undelivered
        # exists for exactly that.
        try:
            from harness.kairos import scheduler as _ks
            _final = final_text.strip()
            _session = _session_of(body)
            if _final:
                def _continue(nudge: str, called: "list|None" = None) -> str:
                    """Run ONE more turn with the nudge appended. She is continuing
                    herself, so the nudge is a SYSTEM aside — not a new user message.
                    `called` collects her tool names; the own-time gate cannot rule
                    without it.

                    THE LIST IS THE CANONICAL LIST, never the client's echo — the echo
                    "NEVER matches what the daemon actually saw" and reading it here
                    cost a drop-592 full re-prefill (2026-08-04; G-ONE-TRANSCRIPT greps
                    for the banned spelling, so this docstring names it obliquely on
                    purpose). COPIED, not aliased: the nudge is scoped to this
                    continuation. Her reply is NOT re-appended — canon already ends
                    with it.

                    THE CONFIG IS DERIVED FROM THE TURN'S, NOT BUILT BESIDE IT
                    (2026-08-01: a fresh three-field config lost repetition_penalty
                    and eot_bias and she degenerated into token soup). replace()
                    inherits every dial; a dial added tomorrow is inherited for free.
                    A continuation must not do recall — there is no question here,
                    only her own severed clause."""
                    from harness.agent import _arm_self_repeat_ban, agent_chat_stream
                    _tok_self = _arm_self_turn(nudge)   # audit A5: her turn, her lane
                    try:
                        _base_len = len(_session_transcript(body, append=False))
                        hist = list(_session_transcript(body, append=False))
                        if not hist or (hist[-1].get("role") != "assistant"):
                            hist.append({"role": "assistant", "content": _final})
                        hist.append({"role": "system", "content": nudge})
                        ccfg = dataclasses.replace(cfg, max_tokens=120,
                                                   auto_recall=False)
                        _arm_self_repeat_ban(ccfg, hist)
                        # tools=None, NEVER tools=[] — `[]` rewrites the system block
                        # and diverges the persist-KV cache at token 0. A continuation
                        # is SPEECH: it goes through the same strip as the main
                        # stream, and what the engine COMMITS becomes CANON
                        # (_commit_unprompted) or every following turn re-prefills.
                        _out = strip_control_surfaces(
                            "".join(agent_chat_stream(
                                hist, config=ccfg, mutate_messages=True,
                                on_tool=lambda nm, a, r: (
                                    called.append(nm)
                                    if called is not None else None)))).strip()
                        if _out:
                            _commit_unprompted(body, _base_len, hist, _out)
                        return _out
                    finally:
                        _disarm_self_turn(_tok_self)

                _ks.on_reply(_session, _final, get_client().last_kairos, _continue,
                             synthetic=_syn_of(body))
        except Exception as exc:
            logger.warning("[gateway] kairos skipped: %s", exc)
        _phase("epilogue")   # capture + record + marks + receipts + kairos arming

    def _run():
        unsub = None
        try:
            from harness.skills import looking as _L
            unsub = _L.subscribe(on_look)
            # HER CLOTHES, WHATEVER MOVED THEM (2026-08-24). A `[WEAR:]` mark draws a chip
            # because the room parses the mark out of her text; `wear()` the TOOL drew
            # nothing at all, and that is the half she actually uses. The wardrobe now
            # emits at its one writer, so the chip no longer depends on which door she
            # took. Unsubscribed in the same `finally` as the lookup seam.
            from harness.control import wardrobe as _WDe
            unsub_wear = _WDe.subscribe_wear(
                lambda ev: (_act({"wear": ev}), evq.put({"wear": ev})))
            kw = {"config": cfg, "on_tool": on_tool, "mutate_messages": True}
            if turn_tools is not None:
                kw["tools"] = turn_tools
            # TOOLS OFF INSIDE A SCENE — honored on THIS path too. _roleplay_pre_turn
            # sets body["tools"]=False and only the OpenAI path ever read it: enforced
            # in one of two paths, so the scene hang it fixes was fixed in neither.
            # max_rounds=1 (zero tool calls, one answer) with tools=None, NOT tools=[]
            # — the agent's own warning: an empty toolset rewrites the system prompt
            # and diverges the persist-KV cache at token 0.
            if body.get("tools", body.get("use_tools", True)) is False:
                kw["max_rounds"] = 1
                kw.pop("tools", None)
            # ── THE CANONICAL REPLY IS WHAT THE ENGINE PRODUCED (2026-08-24) ──────
            # Every warm turn re-prefilled the whole conversation, and the daemon said why
            # on every one of them:
            #
            #     PERSIST-KV: rewind(15) refused (gemma4_kv_rewind: delta crosses a commit)
            #
            # 15 tokens. Under REWIND_BOUND (32) — but the SWA undo-journal is CLEARED at
            # every commit, so a bounded drop is no help across a turn boundary. Only
            # drop == 0, the strict append, takes the cheap path. Fifteen tokens of what?
            #
            # MEASURED with SP_DUMP_PROMPT, comparing the canonical list against the bytes
            # that went out:
            #     streamed out  : 962 ch  '\nThe user is asking for a "true thing"...'
            #     kept in canon : 961 ch  'The user is asking for a "true thing"...'
            # A LEADING NEWLINE. `final = "".join(reply_parts).strip()` — and reply_parts
            # is the DISPLAY stream, already through speech_delta. So the list we send back
            # next turn was never what the engine computed, and the cache it was compared
            # against could not match it.
            #
            # The rest of the fifteen is the THOUGHT CHANNEL: SP_THINKING=1 puts up to 128
            # tokens in the cache that are routed to `thinking_delta` and never re-sent.
            # Those positions exist in the KV whether we resend them or not; omitting them
            # guarantees divergence at exactly the place the reply begins.
            #
            # So: keep every delta verbatim. The room still receives the stripped speech
            # and the separate thought lane — what it DISPLAYS is unchanged. What changes
            # is that the list the daemon is asked to extend is the list it actually holds.
            _raw_parts: list = []
            for delta in agent_chat_stream(msgs, **kw):
                _raw_parts.append(delta)
                if _th["open"]:
                    _th["buf"] += delta
                    if _TH_CLOSE in _th["buf"]:
                        head, _, tail = _th["buf"].partition(_TH_CLOSE)
                        _th["open"] = False
                        _th["buf"] = ""
                        if head.strip():
                            evq.put({"thinking_delta": head})
                        evq.put({"thinking_end": True})
                        if tail:
                            _say(tail)
                    else:
                        hold = len(_TH_CLOSE) - 1
                        if len(_th["buf"]) > hold:
                            emit, _th["buf"] = _th["buf"][:-hold], _th["buf"][-hold:]
                            evq.put({"thinking_delta": emit})
                    continue
                _say(delta)
            if _th["open"]:
                # NEVER CLOSED. This used to flush the buffer AS SPEECH — "rather than
                # lose her words" — and that was the right instinct with the wrong
                # consequence once ADR-013's ceiling landed. think_max_tokens=128 makes
                # truncation ROUTINE, not rare, so the graceful fallback became the main
                # way raw reasoning reached him: a reply that opens mid-sentence in the
                # middle of her working-out.
                #
                # The channel is documented to her as PRIVATE (persona/50-thinking.md)
                # and the operator's call on 2026-08-01 was that he would rather not read
                # it. So the words are NOT lost and NOT spoken: they go out on the thought
                # lane, where the console can show them and the room ignores them, and the
                # turn says plainly that it was cut off. Silence with no explanation was
                # the other failure available here, and it is worse than either.
                leftover = _th["buf"]
                _th["open"] = False
                _th["buf"] = ""
                if leftover:
                    logger.warning("[gateway] thought channel never closed (%d chars) "
                                   "— kept on the thought lane, not spoken", len(leftover))
                    evq.put({"thinking_delta": leftover})
                evq.put({"thinking_end": True})
            # THE HELD TAIL GOES OUT, ONCE, AT THE END. Whatever `_say` was holding back
            # in case it became a marker is now provably the end of the reply, so it can
            # neither grow into one nor be silently dropped. Outside the `_th["open"]`
            # branch on purpose: the hold is a property of the speech lane, not of whether
            # a thought happened to be open when the stream ended.
            if _pend["buf"]:
                _say("", flush=True)
            # WHAT SHE LOST TO THE CEILING, SAID OUT LOUD (2026-08-23). The prompt has a
            # hard position limit (pmax) and the room resends its whole scrollback every
            # turn, so a long evening eventually does not fit. harness/inference/context.py
            # drops the oldest turns at the daemon door rather than letting the engine
            # decline the prefill and return silence — but a companion who quietly forgets
            # the first half of the night while appearing to remember it is the worse of
            # the two failures. Read the same way as last_kairos; getattr because a
            # foreign backend has no pmax and therefore no trim to report.
            # READ ONCE PER TURN, THEN CLEARED — the client keeps it sticky across the
            # turn's tool rounds now (audit T8); consuming it here is what scopes the
            # fact to this turn.
            _trim = getattr(get_client(), "last_trim", None)
            if _trim:
                get_client().last_trim = None
                from harness.inference import context as _ctx
                evq.put({"notice": _ctx.notice(_trim)})
            _phase("generate")   # prefill + tool rounds + decode, end to end
            if not reply_parts:
                # Her mouth never opened. Say so as a NOTICE, not in her voice —
                # putting engine text in her mouth is its own kind of leak.
                # ONE REPORTER, WORDED BY CAUSE (2026-08-24 audit, B12/T6). The old
                # message blamed the 128-token THINK budget for every wordless turn —
                # including the pmax-ceiling night that named the wrong budget three
                # times in a row and sent the watchdog after a healthy CUDA context.
                # This lane cannot always know the cause, so it says exactly what it
                # knows: what happened, and what it is NOT (her choosing silence).
                if _trim:
                    _wordless = ("the context guard trimmed this turn and nothing came "
                                 "back — the engine may still be over its ceiling")
                else:
                    _wordless = ("nothing came back from the engine this turn — a "
                                 "machinery failure, not her going quiet")
                evq.put({"error": _wordless})
            # close the canonical transcript with the final answer (session mode keeps it;
            # stateless mode discards the local list — harmless either way).
            # THE RECORD AND THE PROMPT ARE DIFFERENT THINGS (2026-08-24). The day
            # transcript is written by _settle_turn in the finally below (through the
            # record-lane strip). The canonical list is for the ENGINE, and it has to
            # be byte-for-byte what the engine put in its cache — NEVER restripped —
            # or the next turn cannot extend it. Conflating the two cost a full
            # re-prefill of the whole conversation on every warm turn.
            _canon_reply = "".join(_raw_parts)
            if _canon_reply:
                # REPLACE, not append, when the agent already closed the turn itself
                # (mutate_messages=True hands it this very list). Appending as well would
                # give the model two assistant turns in a row and break the template's
                # strict alternation — which is its own well-documented bug here.
                if msgs and msgs[-1].get("role") == "assistant":
                    msgs[-1]["content"] = _canon_reply
                else:
                    msgs.append({"role": "assistant", "content": _canon_reply})
        except Exception as exc:
            logger.error("[gateway] native chat failed: %s", exc)
            # HER HELD WORDS GO OUT BEFORE THE ERROR NOTICE. The marker-hold in _say can
            # be sitting on up to 56 chars of actual speech, and the happy path's flush
            # lives inside the try — an exception mid-stream silently discarded whatever
            # was held. Losing her words to keep a tidy abstraction is the trade this
            # file already refuses two comments up.
            try:
                if _pend["buf"]:
                    _say("", flush=True)
            except Exception as _swx:
                _swallowed(logger, "_run", _swx, lane="server")
            # A TYPED EVENT, NEVER A DELTA (2026-08-29 audit): the wordless case two
            # screens up already learned this — a `delta` concatenates into her
            # `content`, rides back as history, and after a bounce can become the
            # canonical list the daemon extends: engine text in her mouth, in the KV.
            # This exception site was the one emit the B11 fix missed.
            evq.put({"error": f"[error: {exc}]"})
        finally:
            if unsub:
                unsub()
            try:
                unsub_wear()
            except Exception as _swx:
                _swallowed(logger, "_run", _swx, lane="server")
            # the debts are paid HERE, on every exit of the thread — before the
            # sentinel, so the typed events it queues still reach a live client
            try:
                _pay_turn_debts()
            except Exception as exc:
                logger.error("[gateway] turn epilogue failed: %s", exc)
            evq.put(None)   # sentinel

    _st["thread_started"] = True    # from here the thread's finally owns the epilogue
    # ── THE TURN'S CONTEXT CROSSES INTO THE GENERATION THREAD (2026-09-02) ──────────────
    # `_arm_turn` runs up at the top of this function, in the REQUEST thread, and sets three
    # ContextVars: `_QUESTION` (his actual words, so recall can resolve ownership),
    # `_AUTHOR` (whose fact a write is) and `_SYNTHETIC` (whether anyone typed this turn).
    # Everything that reads them — the tool loop, recall, `remember()` — runs in THIS
    # thread, and per PEP 567 a new `threading.Thread` starts with an EMPTY context. So all
    # three reverted to their defaults the moment the generation began.
    #
    # MEASURED, live, on the running gateway: a turn declared `synthetic` still wrote
    # "Sam's workshop bench is made of oak999777." into her registry, and no refusal
    # reached the log — the door never saw the flag. `_AUTHOR` defaulting to "user" is
    # right by luck on a user turn, which is why this went unnoticed; `_QUESTION`
    # defaulting to "" is not lucky at all — it is exactly the 2026-07-12 defect
    # `_arm_turn`'s own docstring exists to prevent, where ownership falls back to HER
    # paraphrase ("what is YOUR name?" and "what is MY name?" arrive as one string).
    #
    # `copy_context()` snapshots the arm-time context; `ctx.run` makes the thread start
    # from it. Writes inside the thread stay inside it, which is what we want: a turn's
    # author must not leak out into the server's context.
    _turn_ctx = _contextvars.copy_context()
    t = _threading.Thread(target=_turn_ctx.run, args=(_run,), daemon=True)
    t.start()
    while True:
        # ADR-006 §D3 heartbeat: during a long prefill nothing streams for minutes and the UI
        # looks dead. Emit {"hb": ts} keep-alives while we wait (typed clients show a spinner;
        # pure-delta clients never see them).
        try:
            ev = evq.get(timeout=5.0)
        except _queue.Empty:
            if typed:
                yield ("data: " + json.dumps({"hb": int(time.time())}) + "\n\n").encode()
            continue
        if ev is None:
            break
        # A delta-only client (the OpenAI-shaped consumers) sees the REPLY and nothing
        # else — no tool cards, no badges, and no reasoning. That is the right default:
        # thinking is not an answer, and a client that cannot render it as a separate
        # channel would otherwise splice it into her speech.
        if not typed and "delta" not in ev:
            continue
        yield ("data: " + json.dumps(ev) + "\n\n").encode()
    # Everything that used to trail here — capture, the kairos arming, the tag and
    # persona events, run_post_turn, the Real-Her rows, persist_receipts — now lives
    # in _settle_turn / _pay_turn_debts, paid in the worker thread's finally so a
    # disconnect or abort cannot skip it (2026-08-24 audit, B1). The analysis-guard
    # block that computed a diff purely to log it went with the move (audit D3);
    # the record-side cut lives in strip_for_record at the day-transcript seam.
    yield b"data: [DONE]\n\n"


# ── WARM GATE (operator, 2026-07-11 midnight) ────────────────────────────────
# The prewarm used to run on a BACKGROUND thread while the gateway already
# served traffic: the operator's first message RACED it on the one resident
# session, the persist guard missed (pos != committed), and BOTH paid a full
# ~5-minute cold prefill. "Why is prefill run on the first message and not on
# load?" — exactly. It is a LOAD-time step now:
#   * chat requests WAIT on this event (heartbeats keep the UI alive), so a
#     user turn can never race or interleave with the prefill;
#   * /health reports {"warm": bool} so serve.py can hold "ready" until hot.
import threading as _thr  # module-level (the chat handler imports its own alias locally)
_WARM = _state.WARM                   # -> harness/server/state.py






def _await_warm(timeout: float = 900.0) -> bool:
    """Block until the preamble is hot. Chat turns call this BEFORE touching the
    daemon; the alternative (racing the prewarm) costs minutes and corrupts the
    persist bookkeeping."""
    if _WARM.is_set():
        return True
    import os as _os_warm
    if _os_warm.environ.get("SP_GATEWAY_PREWARM") != "1":
        return True                       # nothing was asked to warm; do not wait
    # AN ENGINE WITH NO PREFIX CACHE HAS NOTHING TO WARM (2026-08-21): a foreign
    # endpoint answers from its own cache discipline; waiting here would wait forever.
    try:
        from harness.inference.backends import supports as _sup
        if not _sup("warm"):
            _WARM.set()
            return True
    except Exception as _swx:
        _swallowed(logger, "_await_warm", _swx, lane="server")
    logger.info("[gateway] turn is WAITING for the load-time prefill (no racing the cache)")
    return _WARM.wait(timeout)


def _prewarm() -> None:
    """Pre-warm the static persona+tools prefix into the daemon's persist cache so the
    FIRST real user turn reuses it (persist longest-common-prefix) instead of paying the
    O(n) cold prefill live. Runs on a thread but GATES all chat traffic via _WARM."""
    import threading
    import time

    def _go():
        try:
            from harness.agent import system_bundle
            from harness.inference import InferenceConfig
            from harness.inference.client import get_client
            client = get_client()
            for _ in range(120):                       # wait up to ~120s for the daemon to be up
                if client.health():
                    break
                time.sleep(1)
            # THE ONE BUNDLE (2026-08-24 audit, B5). This used to run its own
            # build_tool_system with NO voice_coda — a THIRD builder of "the" prefix —
            # so the prewarmed KV diverged from the live turn's prompt at the coda
            # boundary and the first real turn re-prefilled from there. The warm gate
            # was blocking every turn for up to 900 s to protect a prefix nothing
            # would extend.
            system_content, _ = system_bundle()
            # ...and the prefix's cost is MEASURED on every mint (audit S2): it is the
            # single largest consumer of the context budget and until today the only
            # one with no instrument on it.
            try:
                from harness.inference import context as _ctxp
                logger.info("[gateway] system prefix ~%d tokens (est) of pmax %d",
                            _ctxp.prefix_tokens(system_content), _ctxp.pmax())
            except Exception as _swx:
                _swallowed(logger, "_go", _swx, lane="server")
            msgs = [{"role": "system", "content": system_content},
                    {"role": "user", "content": "hi"}]
            # The preamble KV is the thing whose DETAIL matters (persona, hardware,
            # tool names). It is ALWAYS prefilled byte-exact, whatever the serving
            # regime — float-prefilling it is what produced "Kairos-15 / RTX 3067".
            # ── AND THESE WERE A RETIRED MODEL'S (2026-08-04) ────────────────────────
            # `eot_bias=4.0` and `byteexact=True` were hardcoded here, bypassing both
            # `_eot_default()` and the profile. 4.0 is a retired model's bias — on this MoE it
            # makes the first sampled token a stop — and byteexact is `false` in the live
            # profile because the MoE FFN seam refuses it outright. This runs on EVERY
            # boot (76 s, and it mints the prefix every warm turn then restores from), so
            # a prefix minted under one numeric regime and extended under another is the
            # precision seam this repo spent a day chasing in the KV.
            #
            # It follows the live defaults now. `max_tokens=1` means the bias never
            # mattered much; the regime does.
            cfg = InferenceConfig(temperature=0.6, repetition_penalty=1.3,
                                  eot_bias=_eot_default(None), max_tokens=1,
                                  auto_recall=False, byteexact=_bx_default(None))
            t0 = time.time()
            logger.info("[gateway] LOAD-TIME prefill of the persona+tools prefix "
                        "(chat traffic is gated until this completes)...")
            client.chat(messages=msgs, config=cfg)
            logger.info("[gateway] prefill complete in %.0fs", time.time() - t0)
            # ── THE BASE SNAPSHOT IS PAID HERE, NOT ON HIS FIRST MESSAGE ────────────
            # (2026-08-29 audit, P0.) The commit above ends "...user\nhi", and the
            # daemon captures its base prefix snapshot only on the first prompt that
            # DIVERGES from the commit — which was always his first real turn:
            # observed twice today, "prefix is HOT" at +130 s and then 625–708 s of
            # per-token capture on his first message while the room looked hung. The
            # capture is per-prefix-version and per-token BY DESIGN (the int8 numeric
            # seam — see routes.rs PREFIX-SNAPSHOT), so the fix is timing, not
            # kernel: fire one deliberately-diverging mini-turn now, inside the warm
            # gate. If the daemon already holds a snapshot for this prefix (ordinary
            # reboot, prefix unchanged) this costs milliseconds; if the prefix
            # changed (the 04:00 refresh, a shipped prompt edit) it absorbs the
            # capture where the gate can be honest about it.
            t1 = time.time()
            logger.info("[gateway] base-snapshot turn (diverges the commit on purpose; "
                        "cheap when the prefix is unchanged, the one big capture when it is not)...")
            client.chat(messages=[{"role": "system", "content": system_content},
                                  {"role": "user", "content": "ok"}], config=cfg)
            logger.info("[gateway] base snapshot ready in %.0fs; prefix is HOT — "
                        "turns are fast now.", time.time() - t1)
            _state.PREWARM.update(ok=True, error="", at=time.time())
        except Exception as exc:
            # SAY IT, AND RECORD IT (2026-10-19). This was a warning, and a daemon that had
            # failed her prefix never reached it at all: the client returned empty text and
            # the lines above announced "prefix is HOT". The client raises on the daemon's
            # in-stream error now (DaemonStreamError), so a failure lands here, and /health
            # carries it so serve.py can print FAILED instead of HOT.
            _state.PREWARM.update(ok=False, error=str(exc)[:300], at=time.time())
            logger.error("[gateway] PRE-WARM FAILED: the daemon did not take her prefix (%s). "
                         "Her turns will fail until the daemon is healthy; see var/daemon.log.", exc)
        finally:
            _WARM.set()   # ALWAYS release the gate: a failed prewarm must not wedge the gateway

    threading.Thread(target=_go, daemon=True).start()


def _run_stdlib(host: str, port: int) -> None:
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    # ── THE DOOR (2026-07-31) ────────────────────────────────────────────────
    # This gateway sent `Access-Control-Allow-Origin: *` on every route, with no
    # auth, no origin check and no rate limit — including POST /v1/chat, which has
    # shell access and arbitrary file write through the tool loop. Loopback binding
    # was the ENTIRE security model, and loopback does not stop a browser: any page
    # the operator visits can reach 127.0.0.1:8800.
    #
    # THE ORIGIN CHECK IS THE FIX; THE CORS HEADER IS ONLY THE POLITE HALF.
    # Refusing to *echo* a foreign origin stops a page READING the response, but a
    # simple request (form-encoded, text/plain) is still SENT and its side effect
    # still happens — classic CSRF, and "she wrote a file because you opened a tab"
    # is not a failure mode worth keeping. So a foreign Origin is REFUSED
    # server-side, before the handler runs, and the header merely stops being a lie.
    #
    # Not a shared secret, deliberately: a token minted into the built room would
    # have to live in a file the same page could read, and it would add a build
    # step to a defence the origin check already provides completely for the actual
    # threat (a browser). Anything that can forge an Origin header already has local
    # code execution, at which point the gateway is not the weak part.
    _LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]", "::1")

    def _origin_ok(origin: str) -> bool:
        """No Origin (curl, the room's own same-origin GETs) passes. A foreign one
        does not. Compared on the HOST, so any loopback port is fine — the console
        and the room are served from this process but a dev Vite server is not."""
        if not origin:
            return True
        try:
            from urllib.parse import urlparse
            host = (urlparse(origin).hostname or "").lower()
        except Exception as _swx:
            _swallowed(logger, "_origin_ok", _swx, lane="server")
            return False
        return host in ("127.0.0.1", "localhost", "::1")

    def _safe_error(h, code):
        """send_error, but a client that has already gone does not become a traceback.

        THE SECOND HALF OF THE 654 (2026-08-24). A `<video>` seeking away aborts its range
        request; the write raised, do_GET caught it, and then called `send_error(500)` on
        the very socket that had just failed — which raised AGAIN, out of the handler, and
        printed a 25-line double traceback. The first exception was normal browser
        behaviour and the second was us answering a hung-up phone.
        """
        try:
            h.send_error(code)
        except (ConnectionError, OSError):
            pass                                   # he closed the tab; there is nobody to tell

    def _cors(h):
        origin = h.headers.get("Origin", "")
        # Echo, never wildcard. A wildcard is a standing invitation and the room
        # never needed one: it is served from this same process.
        h.send_header("Access-Control-Allow-Origin",
                      origin if _origin_ok(origin) and origin else "null")
        h.send_header("Vary", "Origin")
        h.send_header("Access-Control-Allow-Headers", "Content-Type")
        h.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")

    # ── SERVE-STALL: WHEN THE GATEWAY STOPS SERVING, THE LOG NAMES THE HOLDER ──────
    # (2026-08-28, live, unexplained at the time.) For 14.5 minutes — 20:05:08 to
    # 20:19:36 — no HTTP request was served: the room's ~10s pulse polls vanish from the
    # log, his page went blank and would not reload. The PROCESS was fine: kairos spoke
    # at 20:12, HA ingested at 20:15, the daemon answered a turn in 6.5 s mid-window. So
    # either the accept loop or something every handler funnels through was held — and
    # nothing recorded by whom. This instrument exists so the NEXT stall is a diagnosis
    # instead of a mystery: any request stamps the clock; a watcher thread notices three
    # quiet minutes and dumps EVERY thread's stack to the log, once per quiet spell.
    # An idle night with the room closed produces one dump per spell — noise bounded,
    # and honestly labelled below. faulthandler is stdlib and signal-safe.
    _SERVE_BEAT = {"at": time.time(), "dumped": False}

    def _serve_stall_watch():
        import faulthandler
        while True:
            time.sleep(30.0)
            quiet = time.time() - _SERVE_BEAT["at"]
            if quiet > 180.0 and not _SERVE_BEAT["dumped"]:
                _SERVE_BEAT["dumped"] = True
                logger.warning("[gateway] SERVE-STALL: no HTTP request served for %.0f s "
                               "— dumping every thread's stack (one dump per spell; "
                               "harmless if the room is simply closed)", quiet)
                try:
                    _p = os.path.join(_ROOT_DIR, "var", "serve-stall.trace")
                    with open(_p, "a") as _f:
                        _f.write("\n=== SERVE-STALL %s (quiet %.0fs) ===\n"
                                 % (time.strftime("%Y-%m-%d %H:%M:%S"), quiet))
                        faulthandler.dump_traceback(file=_f)
                except Exception as _exc:
                    logger.warning("[gateway] SERVE-STALL dump failed: %s", _exc)
            elif quiet <= 180.0:
                _SERVE_BEAT["dumped"] = False

    threading.Thread(target=_serve_stall_watch, name="serve-stall-watch",
                     daemon=True).start()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            pass

        def do_OPTIONS(self):  # noqa: N802  CORS preflight
            # The preflight is where a foreign origin SHOULD be stopped for any
            # request the browser bothers to preflight. do_POST guards again for
            # the simple requests that skip it entirely.
            if self._guard():
                return
            self.send_response(204); _cors(self); self.end_headers()

        # 8 MB. Generous — an attached image arrives here base64'd, and the voice
        # recorder posts audio — and finite, which is the point: this used to be
        # `json.loads(self.rfile.read(length))` with no cap and no try, so a
        # declared Content-Length of 4 GB was an allocation and a malformed body
        # was a traceback inside the handler.
        _MAX_BODY = int(os.environ.get("SP_MAX_BODY_BYTES", str(8 * 1024 * 1024)))

        def _body(self):
            length = int(self.headers.get("Content-Length", 0) or 0)
            if length > self._MAX_BODY:
                raise ValueError(f"body too large ({length} > {self._MAX_BODY})")
            raw = self.rfile.read(length) if length > 0 else b""
            try:
                return json.loads(raw or b"{}")
            except ValueError as exc:
                raise ValueError(f"malformed JSON body: {exc}") from None

        def _refuse_shutting_down(self) -> None:
            """503 for a turn that arrived after quiesce. ONE spelling, both chat paths.

            503 rather than 500: she is temporarily unavailable and a start will bring her
            back, which is exactly what the status code means. The room shows the message
            rather than a stack trace, and the caller knows to retry rather than to file a
            bug against a daemon that was deliberately turned off."""
            payload = json.dumps({"ok": False, "shutting_down": True,
                                  "error": "she is shut down — start her from the room "
                                           "or with `python serve.py <profile>`"}).encode()
            self.send_response(503); _cors(self)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _guard(self) -> bool:
            """Refuse a cross-origin request BEFORE the handler runs. Returns True
            when the request has been refused and the caller must stop."""
            origin = self.headers.get("Origin", "")
            if _origin_ok(origin):
                return False
            payload = json.dumps({"ok": False, "error": "cross-origin request refused"}).encode()
            self.send_response(403)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            logger.warning("[gateway] refused cross-origin %s from %r", self.path, origin[:80])
            return True

        def do_POST(self):  # noqa: N802
            _SERVE_BEAT["at"] = time.time()
            if self._guard():
                return
            try:
                self._dispatch_post()
            except ValueError as exc:            # oversized or malformed body
                payload = json.dumps({"ok": False, "error": str(exc)}).encode()
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        def _dispatch_post(self):
            if self.path == "/v1/chat":  # console-native, agent-driven, streaming
                body = self._body()
                # ── THE SHUTDOWN LADDER WAITS ON THIS (2026-08-06) ───────────────
                # Without it `finish_or_abandon` has nothing to wait for and a graceful
                # stop cuts her off mid-sentence exactly like a kill.
                #
                # WRAPPED AT THE CALL SITE, NOT INSIDE THE GENERATOR, and paired in a
                # `finally`. _native_chat_sse is a generator with many exits; a decrement
                # placed near one of them is skipped by an exception, by a client
                # disconnect, and by every early return. An unbalanced counter is the
                # worst failure available here — it does not break anything today, it
                # makes every shutdown months from now wait the full 120 s and abandon.
                if not _sd_turn_start():
                    self._refuse_shutting_down()
                    return
                self.send_response(200); _cors(self)
                self.send_header("Content-Type", "text/event-stream"); self.end_headers()
                try:
                    for chunk in _native_chat_sse(body):
                        self.wfile.write(chunk); self.wfile.flush()
                finally:
                    _sd_turn_end()
            # ── OPERATOR PANEL (2026-07-12) ───────────────────────────────────────
            # Moods/traits, memory add/retire, and the maintenance passes. Every one does
            # REAL work and returns a RECEIPT of what changed — a maintenance button that
            # says "done!" and cannot tell you what it did is how a store rots quietly, and
            # this one already rotted once (487 rows, 375 of them ASR test corpus).
            # Nothing here deletes: cleanup QUARANTINES, compaction TOMBSTONES.
            # THE BOARD — write side. Everything from the PANEL is authored by HIM; her own
            # notes come in through her tools, which stamp `self`. Ownership is set by which
            # door the write came through, never inferred from the text — the fact store
            # spent a day learning that, and the board is not going to relearn it.
            elif self.path.startswith("/v1/notes/"):
                body = self._body()
                code, res = 200, {}
                try:
                    from harness.skills import notes as _N
                    from harness.skills.duetime import parse_due as _pd
                    _N.set_author(_N.SPEAKER_USER)         # the panel is HIM
                    p = self.path
                    if p == "/v1/notes/add":
                        due_raw = (body.get("due") or "").strip()
                        iso, human = _pd(due_raw)
                        if due_raw and not iso:
                            code, res = 400, {"ok": False, "error": f"could not read '{due_raw}' as a time"}
                        else:
                            n = _N.add(title=body.get("title", ""), body=body.get("body", ""),
                                       category=body.get("category", "note"),
                                       due_at=iso, colour=body.get("colour", ""),
                                       by="him")   # his hands: works off the record
                            # HONEST WRAPPING (2026-08-29 audit): this used to stamp
                            # ok:True over whatever add() returned — an anon-held
                            # refusal shipped as success, the board showed "saved",
                            # and the next poll was empty. A refusal passes through.
                            res = (n if isinstance(n, dict) and n.get("ok") is False
                                   else {"ok": True, "note": n, "due_human": human})
                    elif p == "/v1/notes/update":
                        f = {k: v for k, v in body.items()
                             if k in ("title", "body", "category", "colour", "done", "raised")}
                        due_raw = (body.get("due") or "").strip()
                        if due_raw:
                            iso, _h = _pd(due_raw)
                            if not iso:
                                code, res = 400, {"ok": False, "error": f"could not read '{due_raw}'"}
                                f = None
                            else:
                                f["due_at"] = iso
                                f["raised"] = False
                        elif body.get("due") == "":
                            f["due_at"] = ""
                        if f is not None and code == 200:
                            n = _N.update(body.get("id", ""), **f)
                            res = ({"ok": True, "note": n} if n
                                   else {"ok": False, "error": "no such note"})
                    elif p == "/v1/notes/remove":
                        n = _N.remove(body.get("id", ""))
                        res = ({"ok": True, "note": n} if n
                               else {"ok": False, "error": "no such note"})
                    elif p == "/v1/notes/restore":
                        # The undo for the tombstone. Without it, "remove" reads as a
                        # delete from the only surface he uses.
                        n = _N.restore(body.get("id", ""))
                        res = ({"ok": True, "note": n} if n
                               else {"ok": False, "error": "no such retired note"})
                    else:
                        code, res = 404, {"ok": False, "error": "unknown notes op"}
                    if isinstance(res, dict) and res.get("ok"):
                        res["stats"] = _N.stats()
                except Exception as exc:
                    code, res = 500, {"ok": False, "error": str(exc)}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            elif self.path.startswith("/v1/aux/"):
                # THE LIBRARIANS (2026-08-22): rebuild the archive index in the background
                body = self._body()
                code, res = 200, {}
                try:
                    from harness.sidecar import archive as _arc
                    if self.path == "/v1/aux/rebuild":
                        _arc.warm()
                        res = {"ok": True, "warming": True}
                    else:
                        code, res = 404, {"ok": False, "error": "unknown aux op"}
                except Exception as exc:
                    code, res = 500, {"ok": False, "error": str(exc)}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            elif self.path == "/v1/models/test":
                # THE MODELS WINDOW'S TEST BUTTON (2026-10-29): one small real request per
                # job; the answer says who answered and how long it took. Only job=voice
                # carries audio (`audio_b64`, the wav it tested) — the status route never does.
                body = self._body()
                try:
                    from harness.server import models_status as _ms
                    res = _ms.test(str(body.get("job") or ""))
                except Exception as exc:
                    res = {"ok": False, "seconds": 0.0, "result": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(200); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            elif self.path == "/v1/anon":
                # ANONYMOUS MODE (2026-08-23, the operator's ask). One verb, and the ANSWER IS THE
                # STATE — not {"ok": true}. The room paints the whole shell from it, and a
                # switch whose reply does not say what it switched to is a switch the page
                # has to guess about after a failed request.
                body = self._body()
                code, res = 200, {}
                try:
                    from harness.control import anon as _anon_r
                    want = body.get("on")
                    if want is None:                      # no argument = toggle
                        want = not _anon_r.on()
                    res = _anon_r.enter("him") if want else _anon_r.leave()
                    res = {"ok": True, **res}
                except Exception as exc:
                    code, res = 500, {"ok": False, "error": str(exc)}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            elif self.path == "/v1/telemetry/ingest":
                # ── HIS BODY COMES IN HERE (2026-08-26) ─────────────────────────────
                # The watch agent and the phone companion post batches. Deliberately the
                # ONLY write path: `telemetry.ingest.record` is where the anon gate, the
                # one clock and the shape rules live, and a second door would be a second
                # set of rules within a month.
                #
                # NO AUTH, AND THAT IS A RECORDED DECISION, not an oversight. The gateway
                # already binds where it binds and the LAN is the trust boundary for every
                # other route on it; adding a shared secret HERE and nowhere else would be
                # security theatre with a key to lose. If the gateway is ever exposed
                # beyond the LAN this needs a real answer and so does everything else on
                # :8800 — see docs/OFF-BY-DEFAULT.md.
                body = self._body()
                code, res = 200, {}
                try:
                    from harness.telemetry import ingest as _tel
                    samples = body.get("samples")
                    if samples is None and body.get("kind"):
                        samples = [body]           # a single sample, unwrapped
                    res = _tel.record(list(samples or []),
                                      source=str(body.get("source") or ""))
                    res["ok"] = True
                except Exception as exc:
                    code, res = 500, {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            elif self.path.startswith("/v1/presence/"):
                # PRESENCE (2026-08-22): the shelf's two verbs from the window
                body = self._body()
                code, res = 200, {}
                try:
                    from harness.skills import library as _lib
                    if self.path == "/v1/presence/enter":
                        from harness.kairos import scheduler as _ks_p
                        res = _ks_p.enter_mode(str(body.get("mode") or ""))
                    elif self.path == "/v1/presence/leave":
                        from harness.kairos import scheduler as _ks_p
                        res = _ks_p.leave_mode()
                    elif self.path == "/v1/presence/put_down":
                        _lib.put_down()
                        res = {"ok": True}
                    elif self.path == "/v1/presence/pick_up":
                        b = _lib.pick_up(str(body.get("title") or ""))
                        res = {"ok": bool(b), "book": b}
                    else:
                        code, res = 404, {"ok": False, "error": "unknown presence op"}
                except Exception as exc:
                    code, res = 500, {"ok": False, "error": str(exc)}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            elif self.path.startswith("/v1/maintenance/") or self.path.startswith("/v1/memory/") \
                    or self.path.startswith("/v1/persona/set"):
                body = self._body()
                code, res = 200, {}
                try:
                    from harness.maintenance import ops
                    p = self.path
                    if p == "/v1/maintenance/compact":
                        res = ops.compact()
                    elif p == "/v1/maintenance/cleanup":
                        res = ops.cleanup()
                    elif p in ("/v1/maintenance/reflect", "/v1/maintenance/nightshift"):
                        # REFLECT is the name now. The DAEMON keeps "nightshift" for its offline curator,
                        # which earns it (routes.rs says it 78 times). This one runs mid-conversation, in
                        # seconds — that is not sleep, it is reflection. Old path still answers.
                        res = ops.reflect()
                    elif p == "/v1/maintenance/consolidate":
                        # The DAY BOUNDARY, on demand — the same pass the clock fires, so
                        # what the operator can test by hand is exactly what runs at 04:00
                        # rather than a second implementation of it. Adds the narrative
                        # (which reflect() cannot write: it has no transcript) and flushes
                        # spine receipts.
                        res = run_consolidation(force=True)
                    elif p == "/v1/maintenance/refresh":
                        # "REFRESH HER" (2026-08-24 audit, B1-growth): the operator's
                        # door to the same prefix invalidation the 04:00 pass performs —
                        # one honest cost (a cold prefill, then the re-prewarm) in
                        # exchange for her prefix taking in everything written since it
                        # was minted. Returns the version so the panel can show "when
                        # did she last take this in".
                        import time as _t_r
                        from harness import agent as _ag_r
                        _v_r = _ag_r.invalidate_system_prefix("operator refresh")
                        try:   # same rule as the day boundary (audit B12)
                            from harness.inference import context as _ctx_rs2
                            _ctx_rs2.reset_sticky()
                        except Exception as _swx:
                            _swallowed(logger, "_dispatch_post", _swx, lane="server")
                        _t0_r = _t_r.time()
                        if os.environ.get("SP_GATEWAY_PREWARM") == "1":
                            _WARM.clear()
                            _prewarm()
                        res = {"ok": True, "version": _v_r,
                               "prewarm_started": os.environ.get(
                                   "SP_GATEWAY_PREWARM") == "1",
                               "at": _t0_r}
                    elif p == "/v1/maintenance/eps_cold":
                        # THE EPISODE COLD TIER, by hand (D2). A DRY RUN unless the body
                        # says {"dry_run": false}; a live pass is refused unless armed.
                        from harness.maintenance import eps_cold as _ec
                        res = _ec.run(dry_run=body.get("dry_run", True) is not False)
                    elif p == "/v1/maintenance/stats":
                        res = ops.stats()
                    elif p == "/v1/memory/add":
                        res = ops.add(body.get("fact", ""), body.get("speaker", "user"))
                    elif p == "/v1/memory/forget":
                        res = ops.forget(body.get("name", ""))
                    elif p == "/v1/memory/relabel":
                        # HIS JUDGEMENT, RECORDED (2026-08-23). Vocabulary-checked in
                        # ops.relabel; the row keeps its text, name, timestamps, mentions
                        # and every breadcrumb, and the change appends a dated note to src.
                        res = ops.relabel(body.get("name", ""),
                                          speaker=body.get("speaker"),
                                          mem_class=body.get("mem_class"),
                                          kind=body.get("kind"),
                                          text=body.get("text"),
                                          core=body.get("core"))
                    elif p == "/v1/decisions/decide":
                        from harness.skills import decisions as _dec
                        res = _dec.decide(body.get("id", ""), body.get("choice", ""),
                                          body.get("note", ""))
                    elif p == "/v1/persona/set/mood":
                        from harness.personality.tools import adjust_mood
                        res = {"ok": True, "result": adjust_mood(body.get("mood", ""))}
                    elif p == "/v1/persona/set/trait":
                        from harness.personality.tools import set_trait
                        res = {"ok": True, "result": set_trait(body.get("trait", ""),
                                                               body.get("action", "add"))}
                    else:
                        code, res = 404, {"ok": False, "error": "unknown op"}
                except Exception as exc:
                    code, res = 500, {"ok": False, "error": str(exc)}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/shutdown/flush":
                # serve.py calls this right before it hard-kills this process
                # (--gateway-only, --stop, the stop() before a full boot). A kill runs no
                # atexit, so the outbox is written here or not at all. SYNCHRONOUS, unlike
                # /v1/shutdown: the caller must not kill before the rows are on disk, so
                # the reply comes after the flush and carries the count.
                from harness.control import shutdown as _sd
                if not _sd.peer_may_flush(self.client_address[0]):
                    code, res = 403, {"ok": False, "error": "loopback only"}
                else:
                    try:
                        code, res = 200, {"ok": True, **_sd.bounce_flush()}
                    except Exception as exc:
                        code, res = 500, {"ok": False, "error": str(exc)[:200]}
                logger.info("[gateway] shutdown/flush -> %s", res)
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/shutdown":
                # ── THE REPLY GOES FIRST, ALWAYS ─────────────────────────────────
                # For mode=all the last rung is os._exit on THIS thread. If the ladder ran
                # before the response was written the room would see a dead socket and
                # report a failure on a success — the shutdown having worked perfectly.
                # So: decide, answer, flush, and only then tear down.
                from harness.control import shutdown as _sd
                body = self._body()
                mode = str(body.get("mode") or "").strip()
                want_night = bool(body.get("goodnight"))
                if mode not in _sd.MODES:
                    payload = json.dumps({"ok": False, "error":
                                          "unknown mode %r — want one of %s"
                                          % (mode, ", ".join(_sd.MODES))}).encode()
                    self.send_response(400); _cors(self)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                payload = json.dumps({"ok": True, "mode": mode, "accepted": True}).encode()
                self.send_response(200); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                try:
                    self.wfile.flush()
                except Exception as _swx:
                    _swallowed(logger, "_dispatch_post", _swx, lane="server")

                def _say_goodnight():
                    """Her last word, if one was asked for. Reuses the unprompted lane so
                    it sounds like her rather than like a status message."""
                    sess = _room_session()
                    last = _CHAT_SESSIONS.get(sess) or []
                    from harness.agent import agent_chat_stream
                    from harness.inference import InferenceConfig as _IC
                    h = list(last) + [{"role": "system", "content":
                                       _usr.say("({He} {is} shutting you down for now — not gone, just "
                                       "off. Say one short goodnight in your own voice. "
                                       "Do not ask {him} anything; there is no time for an "
                                       "answer.)")}]
                    c = _IC(max_tokens=80, **_UNPROMPTED_SAMPLING)
                    text = strip_control_surfaces("".join(agent_chat_stream(h, config=c)))
                    if text.strip():
                        _append_day_turn("", text.strip())
                    return text

                res = _sd.shutdown(mode,
                                   goodnight_fn=_say_goodnight if want_night else None,
                                   timeout_s=float(body.get("timeout_s") or 120.0))
                logger.info("[gateway] shutdown %s -> %s", mode, res)
                return

            elif self.path == "/v1/start":
                # THE PROFILE COMES FROM OUR OWN ENVIRONMENT, which serve.py stamped at
                # launch. Hardcoding one is how a restart silently comes up on a different
                # model, which has cost this repo a session (CLAUDE.md: the profile is
                # positional and it is not optional).
                from harness.control import shutdown as _sd
                prof = os.environ.get("SP_PROFILE", "").strip()
                code, res = 200, {}
                if _sd.ladder_running():
                    # NOT WHILE THE LADDER IS STILL COMING DOWN. `her` with a goodnight
                    # holds it for ~100 s, and the room paints the down state the moment
                    # the request is ACCEPTED — so the start button is reachable while
                    # the teardown is mid-flight. Measured 2026-08-06: pressing it then
                    # launched a daemon that `stop_daemon` killed on its way past,
                    # leaving no daemon and a room saying "starting her" forever.
                    code, res = 409, {"ok": False,
                                      "error": "she is still shutting down — give it a "
                                               "moment and press start again"}
                elif not prof:
                    code, res = 500, {"ok": False,
                                      "error": "SP_PROFILE is not set — cannot start "
                                               "without knowing which model to serve"}
                elif "restart" not in (_engine_info().get("supports") or []):
                    # THE ENGINE IS EXTERNAL (2026-08-21): nothing to spawn; say so.
                    _sd.resume()
                    code, res = 200, {"ok": True, "profile": prof, "starting": False,
                                      "note": "external engine — she speaks again as soon as it answers"}
                else:
                    try:
                        subprocess.Popen(
                            # her home rides along (2026-11-26): the daemon reads the registry
                            # and episode paths, and the profile's own home may not be this one
                            [sys.executable, "serve.py", prof, "--daemon-only"]
                            + (["--companion=" + os.environ["SP_HOME"]] if os.environ.get("SP_HOME") else []),
                            cwd=_ROOT_DIR,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                        # AND LET HER SPEAK AGAIN. quiesce() had no clearer anywhere, so
                        # a `her` shutdown latched this gateway into refusing turns for
                        # the rest of its life — she would come back on the daemon and be
                        # mute in the room, which is worse than not starting at all.
                        _sd.resume()
                        res = {"ok": True, "profile": prof, "starting": True}
                    except Exception as exc:
                        code, res = 500, {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            # TUNING: set / reset a knob. Live from the next turn — config that needs a
            # restart is config nobody tunes.
            elif self.path.split("?", 1)[0] == "/v1/companion/upload":
                # STREAMED, NOT _body(): a bundle can be gigabytes, and _body() caps at 8 MB
                # and reads into memory. companion_routes.upload writes 1 MB at a time.
                from urllib.parse import parse_qs, urlparse as _upu
                from harness.server import companion_routes as _cr
                code, res = _cr.upload((parse_qs(_upu(self.path).query).get("name") or [""])[0],
                                       int(self.headers.get("Content-Length", 0) or 0), self.rfile.read)
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            elif self.path in ("/v1/setup/plan", "/v1/setup/start", "/v1/setup/cancel",
                               "/v1/setup/approve", "/v1/setup/convert", "/v1/setup/profile"):
                from harness.server import setup_routes as _su
                try:
                    code, res = {"/v1/setup/plan": _su.post_plan, "/v1/setup/start": _su.post_start,
                                 "/v1/setup/cancel": _su.post_cancel, "/v1/setup/approve": _su.post_approve,
                                 "/v1/setup/convert": _su.post_convert,
                                 "/v1/setup/profile": _su.post_profile}[self.path](self._body())
                except ValueError as exc:
                    code, res = 400, {"ok": False, "error": str(exc)}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/people":
                from harness.server import people_routes as _pe
                try:
                    code, res = _pe.post_people(self._body())
                except ValueError as exc:
                    code, res = 400, {"ok": False, "error": str(exc)}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/hints":
                from harness import hints as _hn
                try:
                    code, res = 200, _hn.op(self._body())
                except ValueError as exc:
                    code, res = 400, {"ok": False, "error": str(exc)}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path in ("/v1/persona/sections", "/v1/character/preview",
                               "/v1/character/create", "/v1/character/apply"):
                from harness.server import persona_routes as _pr
                try:
                    code, res = {"/v1/persona/sections": _pr.post_sections,
                                 "/v1/character/preview": _pr.post_preview,
                                 "/v1/character/create": _pr.post_create,
                                 "/v1/character/apply": _pr.post_apply}[self.path](self._body())
                except ValueError as exc:
                    code, res = 400, {"ok": False, "error": str(exc)}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path in ("/v1/companion/export", "/v1/companion/schedule",
                               "/v1/companion/cancel", "/v1/companion/new", "/v1/companion/create"):
                from harness.server import companion_routes as _cr
                try:
                    code, res = {"/v1/companion/export": _cr.post_export,
                                 "/v1/companion/schedule": _cr.post_schedule,
                                 "/v1/companion/cancel": _cr.post_cancel,
                                 "/v1/companion/new": _cr.post_new,
                                 "/v1/companion/create": _cr.post_create}[self.path](self._body())
                except ValueError as exc:
                    code, res = 400, {"ok": False, "error": str(exc)}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path in ("/v1/launch/edit", "/v1/launch/raw", "/v1/launch/setup"):
                from harness.server import launch_routes as _lr
                try:
                    code, res = {"/v1/launch/edit": _lr.post_edit,
                                 "/v1/launch/raw": _lr.post_raw,
                                 "/v1/launch/setup": _lr.post_setup}[self.path](self._body())
                except ValueError as exc:
                    code, res = 400, {"ok": False, "error": str(exc)}
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path in ("/v1/tuning", "/v1/tuning/reset"):
                body = self._body()
                code, res = _tuning_op(self.path, body)
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/persona/layers":
                # Write one fragment. Filename validation lives in _persona_layer_write —
                # two independent checks, because a single regex is one typo from a path
                # escape and "sanitising" a traversal is how you ship one.
                body = self._body()
                res = _persona_layer_write(str(body.get("file", "")),
                                           str(body.get("text", "")))
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/knobs":
                # Set a LIVE knob. Restart-scoped names are REFUSED with the reason —
                # see harness/server/knobs.py: a toggle that silently does nothing is
                # worse than no toggle.
                body = self._body()
                from harness.server.knobs import read_all, set_knob
                results = []
                for k, v in (body.get("values") or {}).items():
                    ok, msg = set_knob(str(k), v)
                    results.append({"name": k, "ok": ok, "message": msg})
                res = {"ok": all(r["ok"] for r in results) if results else False,
                       "results": results, "knobs": read_all()}
                payload = json.dumps(res).encode()
                self.send_response(200 if res["ok"] else 400); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/wardrobe":
                body = self._body()
                res = _wardrobe_set(body)
                payload = json.dumps(res).encode()
                self.send_response(200); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/wardrobe/want":
                # ── HIS OWN WANTS, FROM THE PANEL (2026-08-21, operator's ask: "a gui
                # method that I can create my own want's descriptions"). Same queue, same
                # prompt anchoring, same generator as hers — the only difference is
                # by="him", which the receipts and the panel keep honest.
                body = self._body()
                try:
                    from harness.control import wardrobe as _WDw
                    txt = (body.get("want") or "").strip()
                    if not txt:
                        res = {"ok": False, "error": "empty want"}
                    else:
                        res = _WDw.request(txt, made_in=(body.get("outfit") or _WDw.DEFAULT_OUTFIT),
                                           by=str(body.get("by") or "him"),
                                           subject=str(body.get("subject") or "clothes"))
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/wardrobe/want/accept":
                # ── THE ONLY DOOR FROM SUGGESTION TO QUEUE (2026-08-27) ──────────────
                # An improvised mark she wrote — `[gesture:"kneeling/leaning forward"]` —
                # is refused as a garment and kept as an inert suggestion. This is where
                # it becomes a want, and it is HIS click: the prompt is composed here, so
                # nothing generatable exists until he says so. Dismiss needs no new route;
                # `/v1/wardrobe/want/dismiss` is already his broom for the whole queue.
                body = self._body()
                try:
                    from harness.control import wardrobe as _WDa
                    wid = (body.get("id") or "").strip()
                    res = (_WDa.accept_suggestion(wid, by=str(body.get("by") or "him"))
                           if wid else {"ok": False, "error": "no id"})
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/wardrobe/want/dismiss":
                # take a want off the list (row kept, state=dismissed) — his broom
                body = self._body()
                try:
                    from harness.control import wardrobe as _WDd
                    wid = (body.get("id") or "").strip()
                    res = (_WDd.dismiss(wid, by=str(body.get("by") or "him"))
                           if wid else {"ok": False, "error": "no id"})
                    res.setdefault("ok", True)
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/wardrobe/generate":
                # ── GENERATE NOW (2026-08-21): the click that replaces the day-boundary
                # wait. Runs in a background thread — a generation is minutes and an HTTP
                # handler is not — one at a time (the API bills per image; a double-click
                # must not double-spend). {"id": want_id} for one, {} / {"all": true}
                # for everything asked + owed motion. Poll /v1/wardrobe (genstatus key).
                body = self._body()
                res = _gen_now_start(body)
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 409); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/catalog":
                # ── THE CATALOG, WRITTEN (2026-08-21) ───────────────────────────────
                # op: edit | hide | unhide | remove | restore | import. remove is a
                # TOMBSTONE (restore undoes it); import takes a file from the inbox
                # through the same tooling a made look passes through — webm, the
                # seamless ping-pong loop, a poster frame — and registers it as hers.
                body = self._body()
                try:
                    from harness.control import catalog as _cat
                    op = str(body.get("op") or "").strip()
                    aid = str(body.get("id") or "").strip()
                    if op == "edit":
                        res = _cat.edit(aid, title=body.get("title"),
                                        description=body.get("description"),
                                        category=body.get("category"),
                                        tags=body.get("tags"))
                    elif op == "hide":
                        res = _cat.hide(aid)
                    elif op == "unhide":
                        res = _cat.unhide(aid)
                    elif op == "remove":
                        res = _cat.remove(aid, by=str(body.get("by") or "him"))
                    elif op == "restore":
                        res = _cat.restore(aid)
                    elif op == "import":
                        res = _cat.import_file(str(body.get("file") or ""),
                                               str(body.get("category") or ""),
                                               title=str(body.get("title") or ""),
                                               description=str(body.get("description") or ""),
                                               tags=body.get("tags") or [],
                                               loop=body.get("loop", True) is not False)
                    else:
                        res = {"ok": False, "error": "unknown op %r" % op}
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path in ("/v1/search/run", "/v1/research/run", "/v1/consult/run"):
                # ── HIS OWN LOOKUPS (2026-08-21, the operator's ask: "a place that I can use them
                # to search and research manually"). Synchronous on purpose: the panel
                # holds a busy state and the answer IS the response. Both write into
                # the shared looking ledger with by="him" — she can read and use his
                # rows, the chips keep whose-is-whose honest, and neither touches the
                # in-flight chip, which reports HER activity only.
                body = self._body()
                try:
                    from harness.skills import looking as _Lk
                    if self.path == "/v1/search/run":
                        res = _Lk.his_search(body.get("query") or "",
                                             int(body.get("n") or 6))
                    elif self.path == "/v1/consult/run":
                        # his box to Claude (2026-10-21): billed, uncapped, logged, his click
                        res = _Lk.his_consult(body.get("query") or "")
                    else:
                        res = _Lk.his_research(body.get("query") or "",
                                               str(body.get("depth") or "normal"))
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/voice/record":  # ADR-KAI4 P1.6: save a real training sample
                body = self._body()
                try:
                    from harness.voice.record import save_recording
                    res = save_recording(body.get("text", ""), body.get("audio_b64", ""))
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)}
                payload = json.dumps(res).encode()
                self.send_response(200); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/voice":  # ADR-KAI4 P0: one VAD-segmented utterance
                # ── THE THIRD MOUTH GETS THE SAME TURN SHELL (2026-08-28) ────────────
                # /v1/chat and /v1/chat/completions both pay the turn debts (_arm_turn,
                # the scheduler latch, _settle_turn, the shutdown in-flight count). This
                # door paid NONE of them: a voice turn never told kairos he was speaking
                # (so her solos could fire mid-conversation), never landed in the day
                # transcript (the consolidator was deaf to an entire modality), never
                # applied her [MOOD:]/[WEAR:] marks, and ran happily through a quiesce.
                # "A hook wired into one of two entry points is wired into neither" —
                # and a third entry point makes that arithmetic worse, not better.
                #
                # His words this turn are AUDIO; "[voice message]" is the honest text
                # stand-in (the same one the session transcript already records), so
                # capture=False — there is nothing of his to mine from a placeholder.
                # Her reply is text like any other: record/marks/stances all apply.
                body = self._body()
                if not _sd_turn_start():
                    self._refuse_shutting_down()   # ONE spelling, all three mouths
                    return
                self.send_response(200); _cors(self)
                self.send_header("Content-Type", "text/event-stream"); self.end_headers()
                _v_latch: Dict[str, Any] = {"done": False}
                transcript: list = []
                try:
                    from harness.voice.service import voice_turn
                    transcript = _session_transcript({"session_id": body.get("session_id"),
                                                      "messages": body.get("messages", [])})
                    _arm_turn([{"role": "user", "content": "[voice message]"}],
                              synthetic=_syn_of(body))
                    try:
                        from harness.kairos import scheduler as _ks_v
                        _ks_v.on_user_turn(_session_of(body), _syn_of(body))
                        _ks_v.note_user_turn(True)   # released by _settle_turn below
                    except Exception as _swx:
                        _swallowed(logger, "_say_goodnight", _swx, lane="server")
                    for chunk in voice_turn(body, transcript):
                        self.wfile.write(chunk); self.wfile.flush()
                except Exception as exc:
                    try:
                        self.wfile.write(("data: " + json.dumps(
                            {"error": f"voice: {exc}"}) + "\n\ndata: [DONE]\n\n").encode())
                        self.wfile.flush()
                    except Exception as _swx:
                        _swallowed(logger, "_say_goodnight", _swx, lane="server")
                        pass                     # the settle below matters more than the goodbye
                finally:
                    # voice_turn appends her final reply to the session transcript
                    # itself; read it back from there rather than re-parsing SSE bytes.
                    # ...and only when THIS turn actually spoke: the service appends
                    # (user "[voice message]", assistant reply) as a pair, so a
                    # silence-skip — transcript untouched — must not re-record the
                    # PREVIOUS assistant reply as if it were tonight's.
                    _v_fin = ""
                    try:
                        if (len(transcript) >= 2
                                and transcript[-1].get("role") == "assistant"
                                and transcript[-2].get("content") == "[voice message]"):
                            _v_fin = transcript[-1].get("content", "")
                    except Exception as _swx:
                        _swallowed(logger, "_say_goodnight", _swx, lane="server")
                    _settle_turn("[voice message]", _v_fin, capture=False,
                                 latch=_v_latch)
                    _sd_turn_end()
            elif self.path == "/v1/listen":  # HIS VOICE IN — raw WAV bytes -> text (_listen_op)
                code, res = _listen_op(int(self.headers.get("Content-Length", 0) or 0), self.rfile.read)
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/speak":  # SPEECH OUT — one utterance -> audio/wav
                # Deliberately ONE utterance per call, not one reply. Long input on
                # this build does not degrade, it blows up (a 20 s paragraph ran 47
                # min at 11.9/12 GB VRAM before it was killed), so tts.synthesize
                # refuses over SP_TTS_MAX_CHARS and the CLIENT splits and queues —
                # which also means she starts talking after one sentence instead of
                # after the whole answer. console/speech.js owns that queue.
                body = self._body()
                try:
                    from harness.voice import tts
                    wav, meta = tts.synthesize(body.get("text", ""),
                                               voice=body.get("voice") or None,
                                               steps=body.get("euler_steps"))
                    self.send_response(200); _cors(self)
                    self.send_header("Content-Type", "audio/wav")
                    self.send_header("Content-Length", str(len(wav)))
                    # so the console can show cache hits and real synthesis cost
                    self.send_header("X-TTS-Cached", "1" if meta.get("cached") else "0")
                    self.send_header("X-TTS-Seconds", str(meta.get("seconds", 0)))
                    # WHO SPOKE AND WHY NOT GROK (2026-10-29): Grok went silent on him and
                    # nothing said so. The engine that made this audio, and each one that
                    # failed first with its reason ("" when none did). One line, latin-1: header-safe.
                    self.send_header("X-TTS-Backend", str(meta.get("backend", "")))
                    self.send_header("X-TTS-Fallback", " ".join(str(meta.get("fell_back_from", "")).split())
                                     .encode("latin-1", "replace").decode("latin-1")[:300])
                    self.end_headers()
                    self.wfile.write(wav)
                except Exception as exc:
                    payload = json.dumps({"ok": False, "error": str(exc)}).encode()
                    self.send_response(503); _cors(self)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
            elif self.path == "/v1/music/control":
                # HE and SHE change the same state. `by` is recorded so the room can
                # say who put something on — which is most of what makes a shared
                # player feel shared rather than contested.
                body = self._body()
                try:
                    from harness.skills import music as _mus
                    act = (body.get("action") or "").lower()
                    if act == "play":
                        res = {"ok": True, "said": _mus.play_music(body.get("query", ""))}
                        _mus.set_state(changed_by="you")
                    elif act == "pause":
                        res = {"ok": True, "said": _mus.pause_music()}
                        _mus.set_state(changed_by="you")
                    elif act == "next":
                        res = {"ok": True, "said": _mus.skip_track()}
                        _mus.set_state(changed_by="you")
                    elif act == "queue":
                        res = {"ok": True, "said": _mus.queue_track(body.get("query", ""))}
                    elif act == "track":
                        t = next((x for x in _mus.scan()
                                  if x["path"] == body.get("path")), None)
                        if t:
                            _mus.set_state(playing=True, track=t, position_s=0.0,
                                           changed_by="you")
                            res = {"ok": True, "said": f"Playing {t['title']}"}
                        else:
                            res = {"ok": False, "error": "no such track"}
                    elif act == "position":
                        # only the PAGE knows where the decoder actually is
                        _mus.set_state(position_s=float(body.get("position_s") or 0))
                        res = {"ok": True}
                    else:
                        res = {"ok": False, "error": f"unknown action {act!r}"}
                    res["state"] = _mus.state()
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers(); self.wfile.write(payload)
            elif self.path == "/v1/files/write":
                # THE PATTERN IS _persona_layer_write, not _persona_set: two
                # INDEPENDENT checks, refuse rather than sanitise. Containment is
                # verified on the RESOLVED path, so `..%2f`, symlinks and Windows
                # short names cannot walk out of the workspace.
                body = self._body()
                try:
                    ws = os.path.realpath(os.environ.get("HARNESS_WORKSPACE") or os.getcwd())
                    rel = _ws_rel(body.get("path") or "")
                    ap = os.path.realpath(os.path.join(ws, rel))
                    if not ap.startswith(ws + os.sep):
                        raise ValueError("path escapes the workspace")
                    text = body.get("text")
                    if text is None:
                        raise ValueError("text is required")
                    if len(text) > 2_000_000:
                        raise ValueError("file too large (2 MB limit)")
                    os.makedirs(os.path.dirname(ap) or ws, exist_ok=True)
                    with open(ap, "w", encoding="utf-8") as f:
                        f.write(text)
                    res = {"ok": True, "path": rel, "bytes": len(text.encode())}
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers(); self.wfile.write(payload)
            elif self.path == "/v1/companion/switch":
                code, res, after = _companion_switch(self._body())
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers(); self.wfile.write(payload)
                try:
                    self.wfile.flush()
                except Exception as _swx:
                    _swallowed(logger, "_dispatch_post", _swx, lane="server")
                if after is not None:              # only once the answer is on the wire
                    after()
                return
            elif self.path == "/v1/system":
                # THE RESPONSE GOES OUT BEFORE ANYTHING IS STOPPED. A full restart kills
                # this very process; replying afterwards is replying from a socket that
                # is already gone.
                body = self._body()
                code, res, after = _system_op(body)
                payload = json.dumps(res).encode()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers(); self.wfile.write(payload)
                try:
                    self.wfile.flush()
                except Exception as _swx:
                    _swallowed(logger, "_dispatch_post", _swx, lane="server")
                # ONLY NOW. The socket has the answer; it is safe to stop the process.
                if after is not None:
                    after()
                return
            elif self.path == "/v1/games":
                # new | move | drop. `drop` really deletes a finished match, and that is
                # deliberate: a game is live state like a scene, not memory like a fact —
                # the tombstone rule protects what she KNOWS, not a board she finished.
                body = self._body()
                try:
                    from harness.games import match as M
                    op = str(body.get("op") or "").strip().lower()
                    name = str(body.get("name") or "").strip()
                    if op == "new":
                        m = M.new(str(body.get("kind") or "chess").strip().lower(),
                                  name or str(body.get("kind") or "chess"))
                        res = {"ok": True, "state": M.public(m)}
                    elif op == "move":
                        res = M.play(name, str(body.get("move") or ""))
                    elif op == "drop":
                        M.drop(name)
                        res = {"ok": True}
                    # THE THREE A REAL GAME NEEDED. None is derivable from the board:
                    # they are agreements between players, which is exactly why the
                    # position-based verdict never produced them and no gate missed them.
                    elif op == "resign":
                        res = M.resign(name, str(body.get("side") or ""))
                    elif op == "offer_draw":
                        res = M.offer_draw(name, str(body.get("side") or ""))
                    elif op == "draw":
                        res = M.answer_draw(name, bool(body.get("accept")),
                                            str(body.get("side") or ""))
                    elif op == "rewind":
                        res = M.rewind(name, int(body.get("plies") or 1))
                    elif op == "deal":
                        res = M.deal_next(name)
                    else:
                        raise ValueError(
                            "op must be new, move, drop, resign, offer_draw, draw, rewind or deal")
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers(); self.wfile.write(payload)
            elif self.path == "/v1/roleplay":
                # enter | exit, from the panel. EXIT IS UNCONDITIONAL and takes no
                # argument beyond the op: a stop that can fail, or that needs the right
                # scene id, is not a stop. ladder.py already gets this right for typed
                # stops; the button must not be weaker than the words.
                body = self._body()
                try:
                    from harness.roleplay import engine as rp
                    op = str(body.get("op") or "").strip().lower()
                    if op == "exit":
                        rp.leave(_room_session())
                        res = {"ok": True, "scene": None}
                    elif op == "enter":
                        # A DOOR THAT IGNORES THE SWITCH IS NOT BEHIND THE SWITCH. This
                        # route could start a scene with roleplay.enabled false, which is
                        # how "off" kept producing scenes. EXIT is deliberately NOT gated:
                        # a stop must work in every state, including states that should
                        # not exist.
                        if not _roleplay_on():
                            raise ValueError("roleplay is switched off (roleplay.enabled)")
                        sc = rp.enter(_room_session(), str(body.get("id") or ""))
                        if not sc:
                            raise ValueError("no such scenario")
                        res = {"ok": True, "opening": rp.opening_for(_room_session()),
                               "scene": rp.status(_room_session())["scene"]}
                    else:
                        raise ValueError("op must be enter or exit")
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers(); self.wfile.write(payload)
            elif self.path == "/v1/ledger":
                # THE LEDGER, WRITE SIDE. One route, an explicit `op` from a finite set —
                # not four routes, and not "POST a row and we'll guess what you meant".
                # `drop` is the remove button and it TOMBSTONES: harness/control/ledger.py
                # has no delete, so there is no path from this handler to losing a row.
                body = self._body()
                try:
                    L = __import__("harness.control.ledger", fromlist=["x"])
                    op = str(body.get("op") or "").strip().lower()
                    if op == "add":
                        # Anything arriving through the room is HIS. The default owner is
                        # claude, so an unattributed row would silently read as mine.
                        row = L.add(kind=body.get("kind"), title=body.get("title"),
                                    body=body.get("body"), refs=body.get("refs"),
                                    status=body.get("status"), pinned=body.get("pinned"),
                                    owner=body.get("owner") or "sam")
                    elif op == "edit":
                        row = L.edit(str(body.get("id") or ""), **{
                            k: body.get(k) for k in
                            ("kind", "status", "title", "body", "refs", "pinned", "owner")
                            if k in body})
                    elif op == "drop":
                        row = L.drop(str(body.get("id") or ""))
                    elif op == "restore":
                        row = L.edit(str(body.get("id") or ""), status="open")
                    else:
                        raise ValueError("op must be one of add, edit, drop, restore")
                    if row is None:
                        raise ValueError("no such entry")
                    res = {"ok": True, "entry": row, "counts": L.counts()}
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers(); self.wfile.write(payload)
            elif self.path == "/v1/persona":  # PK2 §P1 persona editor (write persona.md)
                body = self._body()
                payload = json.dumps(_persona_set(body.get("persona", ""))).encode()
                self.send_response(200); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/v1/chat/completions":  # OpenAI surface (also agent-driven)
                # COUNTED HERE TOO. This file already records the same mistake four
                # times over — kairos, the repeat-guard, roleplay, capture, and
                # on_user_turn were each wired into ONE of these two chat paths and so
                # were wired into neither. The live gate speaks THIS endpoint; a
                # shutdown that only waits on the console's turns would abandon a
                # generation it could trivially have waited for.
                body = self._body()
                if not _sd_turn_start():
                    self._refuse_shutting_down()
                    return
                try:
                    if body.get("stream"):
                        self.send_response(200); _cors(self)
                        self.send_header("Content-Type", "text/event-stream"); self.end_headers()
                        for chunk in stream_completion(body):
                            self.wfile.write(chunk.encode()); self.wfile.flush()
                    else:
                        payload = json.dumps(blocking_completion(body)).encode()
                        self.send_response(200); _cors(self)
                        self.send_header("Content-Type", "application/json"); self.end_headers()
                        self.wfile.write(payload)
                finally:
                    _sd_turn_end()
            else:
                self.send_error(404)

        def do_GET(self):  # noqa: N802
            _SERVE_BEAT["at"] = time.time()
            # GETs are guarded too. Reading /v1/memory or /v1/senses from a foreign
            # page is not catastrophic the way a POST is, but it is his room, his
            # notes and his facts, and there is no reason for a web page he happens
            # to be visiting to enumerate them.
            if self._guard():
                return
            _json_routes = {
                "/health": lambda: {"ok": True, "agent": True,
                                    "warm": _WARM.is_set() or not __import__(
                                        "harness.inference.backends", fromlist=["x"]).supports("warm"),
                                    "engine": _engine_info(),
                                    # `warm` is the GATE (released on failure too); this says
                                    # whether the prewarm actually worked (2026-10-19).
                                    "prewarm": dict(_state.PREWARM) or None,
                                    "daemon": get_client().health()},
                # THE LABEL THAT LIED (2026-07-29): the console hardcoded "the retired reference model"
                # in its reply header, so a whole field session against the model was
                # attributed to the wrong model — and read back as that model's behaviour. The name comes
                # from the ONE authority that cannot be stale: the container serve.py
                # actually loaded. Not a config default, which is what the Flask
                # fallback's /v1/models uses and why it still names a retired model.
                "/v1/models": _models_json,
                "/v1/voice/status": _voice_status,   # ADR-KAI4: ear device/artifacts state
                "/v1/voice/corpus": _voice_corpus,   # ADR-KAI4 P1.6: sentences to read for training
                "/v1/voice/record/status": _voice_record_status,
                # SPEECH OUT state — backend (warm server vs per-utterance CLI),
                # cache depth, and the dials. The console reads this to decide
                # whether to offer voice at all rather than discovering mid-reply.
                # THE TOOL SURFACE — what she has, grouped, with a RISK class on
                # every row. The answer to "i dont even know what they are
                # offering": 36 tools across 10 families, and which of them can
                # touch his room, his files, or the network. Reflects LIVE state,
                # so a knob that is off shows its tools absent rather than
                # pretending. g_tool_manifest.py fails if any live tool is missing
                # a row, which is what stops this becoming a brochure.
                # THE BACKUPS — how many, how big, when the next one is, and what
                # the last one skipped. A backup system you cannot see the state of
                # is one you find out about when you need it.
                # THE ROOM'S HEARTBEAT — one call, everything the shell needs.
                "/v1/room/pulse": _room_pulse,
                # ANONYMOUS MODE — readable on its own as well as inside the pulse, so a
                # gate and a curl can ask the switch what it is without parsing the shell's
                # whole heartbeat.
                "/v1/anon": lambda: {
                    "ok": True,
                    **__import__("harness.control.anon", fromlist=["x"]).state(),
                    "doors": {k: v[1] for k, v in __import__(
                        "harness.control.anon", fromlist=["x"]).DOORS.items()},
                },
                # MUSIC — the library and the shared intent. The BROWSER decodes
                # audio, so the naive design puts the player in the page and she can
                # never touch it. The server holds what is playing; the page follows.
                "/v1/music": lambda: {
                    "ok": True,
                    "state": __import__("harness.skills.music", fromlist=["x"]).state(),
                    "library": __import__("harness.skills.music", fromlist=["x"]).scan(),
                },
                # HER JOURNAL — readable at last. She has written one paragraph a
                # night since the consolidation ticker was armed, has seen it only
                # passively in the standing-world block, and could not read her own
                # history back. Neither could the room.
                "/v1/narrative": _narrative_json,
                # WHAT SHE LOOKED UP. Receipts only — there is no write route.
                # A research window someone else can revise is a document about
                # her homework, not a record of it.
                "/v1/research": _research_json,
                # HIS-AND-HERS SEARCHES — the non-research half of the same ledger.
                "/v1/search": _search_json,
                # THE CATALOG (2026-08-21, his overhaul): everything she can wear, do or
                # show — one shape, with his edits, hidden and removed included so the
                # panel can offer the way back — plus the inbox of files waiting to be
                # named and placed.
                "/v1/catalog": lambda: {
                    "ok": True,
                    "rows": __import__("harness.control.catalog", fromlist=["x"]).rows(
                        include_hidden=True, include_removed=True),
                    "inbox": __import__("harness.control.catalog", fromlist=["x"]).inbox(),
                    "categories": list(__import__("harness.control.catalog",
                                                  fromlist=["x"]).CATEGORIES)},
                # THE SHARED WORKSPACE, listed. Same tree her file tools resolve
                # against (HARNESS_WORKSPACE), so what she writes he sees.
                "/v1/files": _files_json,
                "/v1/backups": lambda: {
                    "ok": True,
                    "status": __import__("harness.control.backup",
                                         fromlist=["x"]).status(),
                    "backups": __import__("harness.control.backup",
                                          fromlist=["x"]).listing()[:20],
                },
                "/v1/tools": lambda: __import__(
                    "harness.tools.manifest", fromlist=["x"]).describe(),
                # STATUS + the LIVE resolution (2026-08-21): live_voice() is the
                # same function synthesize() consults, so the voice panel's chips
                # and the next sentence she speaks can never disagree.
                "/v1/speak/status": lambda: {
                    **__import__("harness.voice.tts", fromlist=["x"]).status(),
                    "live": __import__("harness.voice.tts",
                                       fromlist=["x"]).live_voice()},
                # SENSES (2026-07-31) — what the SERVED model can actually receive.
                # Ruled from config/model_capability.json, never inferred. This is
                # the surface on which "she cannot hear on this checkpoint" is a
                # visible fact instead of a silent 3840-into-2816 injection.
                "/v1/senses": lambda: {
                    "ok": True,
                    # HER EYES (2026-08-22, E): which backend, which VL model, is the door up
                    "eyes": __import__("harness.skills.sight_vl", fromlist=["x"]).eyes_status(),
                    "capability": __import__(
                        "harness.senses.capability", fromlist=["x"]).status(),
                    "sight": __import__(
                        "harness.senses.vision", fromlist=["x"]).status(),
                    "capture": __import__(
                        "harness.senses.capture", fromlist=["x"]).status(),
                    # the room-on-a-timer: enabled, interval, last look, next look.
                    # There is no state in which it runs and he cannot see that.
                    "ambient": __import__(
                        "harness.senses.ambient", fromlist=["x"]).status(),
                    "ambient_recent": __import__(
                        "harness.senses.ambient", fromlist=["x"]).recent(5),
                },
                # THE LEDGER — the plan, the parked, and everything noticed-and-not-touched.
                # Read side. Dropped rows are INCLUDED and flagged; the panel hides them
                # behind a toggle, because "removed" here means tombstoned, not gone.
                # THE STAGE. Introspection over the roleplay director: is a scene
                # running, on which rung, how many beats, which hooks have fired, and
                # the whole ladder so the panel can SHOW it rather than describe it.
                # Nothing could ask any of this before, so the operator's only view of
                # a live scene was the gateway log.
                "/v1/roleplay": _roleplay_status,
                # THE BOARD. Read side: every match, plus the full state of one.
                # `?name=` picks the match; the answer to a wordle is withheld by
                # match.public() until the game ends, and the route does not go
                # around it — a payload that leaks the hidden word to the panel that
                # renders it is a game with no game in it.
                "/v1/games": _games_json,
                # HER FACE. What exists, and what the ceiling currently permits.
                # Note what is NOT here: a way to ask for a tier. The client names a
                # FACE and a KIND; the server decides the tier from the live rung and
                # `roleplay.max_heat`. A client that cannot name a tier cannot ask for
                # a forbidden one, which is a stronger guarantee than checking that it
                # did not.
                "/v1/avatar": _avatar_json,
                "/v1/wardrobe": _wardrobe_json,
                # WHAT IS SET UP AND WHAT IS NOT. Read-only, and it reports keys as
                # present/absent and never as bytes — see _setup_key.
                "/v1/setup": _setup_json,
                # THE STACK ITSELF: which profile is live, and whether it can be
                # restarted from here at all.
                "/v1/system": _system_json,
                "/v1/presence": _presence_json,
                "/v1/aux": _aux_json,
                # EVERY MODEL JOB IN ONE SHAPE (2026-10-29): the Models window and the
                # taskbar strip. One reader over the owners' own status calls.
                "/v1/models/status": lambda: __import__(
                    "harness.server.models_status", fromlist=["x"]).snapshot(),
                "/v1/ledger": lambda: {
                    "ok": True,
                    "entries": __import__(
                        "harness.control.ledger", fromlist=["x"]).all_entries(),
                    "counts": __import__(
                        "harness.control.ledger", fromlist=["x"]).counts(),
                    "kinds": list(__import__(
                        "harness.control.ledger", fromlist=["x"]).KINDS),
                    "kind_blurb": __import__(
                        "harness.control.ledger", fromlist=["x"]).KIND_BLURB,
                    "statuses": list(__import__(
                        "harness.control.ledger", fromlist=["x"]).STATUSES),
                },
                # GATE HEALTH — what the receipts say and how old they are. Reads
                # var/sem/receipts/; runs nothing. A green with no age is the exact lie
                # G-PF-PERSONA was telling, so age ships alongside the verdict.
                "/v1/health/gates": lambda: __import__(
                    "harness.control.ledger", fromlist=["x"]).gate_health(),
                # TELEMETRY (2026-08-26). `now` is what the panel and she both read —
                # one seam, so the room and her prefix can never describe two different
                # bodies. `history` is the chart's series and is deliberately separate:
                # it is allowed to be big and slow, `now` is not.
                "/v1/telemetry/now": _telemetry_now_json,
                # HOME ASSISTANT (2026-08-26). Status, reachability, and what the bridge
                # would take — so "she does not know I am asleep" has an answer that is not
                # "read the source".
                "/v1/house/now": _house_now_json,
                "/v1/telemetry/health": lambda: __import__(
                    "harness.telemetry.store", fromlist=["x"]).verify(),
                "/v1/memory": _memory_json,      # PK2 §U1 memory-browser data
                "/v1/story": _story_json,        # the Story panel: her prefix, attributed
                "/v1/decisions": _decisions_json,
                "/v1/tasks": _tasks_json,        # PK2 §U1 task-queue data
                "/v1/persona": _persona_get,     # PK2 §P1 persona editor (load)
                "/v1/persona/state": _persona_state,  # ADR-006 personality chip
                "/v1/spine": _spine_json,        # ADR-008 receipts audit trail
                "/v1/progress": _progress_json,  # HINDSIGHT dashboard data (phases/migration/git)
                # TUNING (2026-07-12): the declarative knob registry. console/tuning.html
                # and the room's settings window both render whatever this returns, so
                # a knob added to harness/tuning/registry.py appears with no UI edit.
                # ONE key in this dict — 2026-08-21 the settings window shipped a
                # second "/v1/tuning" entry higher up and the later duplicate silently
                # won, serving the ok-less shape and freezing the window on "reading
                # the knobs…". The dict is a literal; Python keeps the LAST duplicate
                # and warns about none of it. `ok` lives here now, on the one route,
                # and G-ROUTES-ONCE fails ANY dict literal in this file with a
                # duplicated key.
                "/v1/tuning": lambda: {"ok": True, **__import__(
                    "harness.tuning.registry", fromlist=["x"]).schema()},
                  # KNOBS (2026-07-30): the operator-visible control surface, grouped and
                  # SCOPED. `live` knobs are read per call and toggle now; `restart` knobs
                  # are read at daemon launch or into the persist-KV prefix, and a write to
                  # one is REFUSED with the reason rather than silently ignored — a toggle
                  # that appears to work and does not is the --worktree lesson again.
                  # Same self-rendering contract as /v1/tuning: add a row to
                  # harness/server/knobs.py REGISTRY and it appears with no UI edit.
                  "/v1/knobs": lambda: {
                      "ok": True,
                      "groups": __import__(
                          "harness.server.knobs", fromlist=["x"]).groups(),
                      "knobs": __import__(
                          "harness.server.knobs", fromlist=["x"]).read_all()},
                  # PERSONA LAYERS (2026-07-30): which fragments composed into her prefix
                  # THIS session, which did not, and the `when` that decided it. Bodies are
                  # truncated — the panel is for "why is that section missing", not for
                  # editing prose, and a full dump of every fragment is a page nobody reads.
                  # THE DAY, READ BACK (2026-08-24 audit, R1). The room held its
                  # conversation in useState([]) and NOTHING loaded history: a refresh
                  # or the bounce button emptied the visible log while the server held
                  # both records, and her unprompted turns — which exist only in the
                  # day transcript once the outbox drains — could never be seen again.
                  # The rows are already record-stripped at the writer; `at` stamps
                  # arrived the same day, older rows render without a clock.
                  "/v1/day": lambda: {"ok": True, "day": _day_key(),
                                      "rows": _recent_transcript()},
                  "/v1/persona/layers": _persona_layers,
                # STATS IS A READ. It was reachable only under do_POST (with its sibling
                # maintenance PASSES, which do mutate), so a plain GET 404'd — and because
                # the operator panel loaded stats FIRST, that 404 threw and took the whole
                # memory pane down with it. The symptom on screen was "(gateway down)"
                # while the gateway was up and answering every other route. A read that
                # can only be reached by POST is a trap; this is the fix.
                "/v1/maintenance/stats": lambda: __import__(
                    "harness.maintenance.ops", fromlist=["x"]).stats(),
                # THE EPISODE COLD TIER'S STATE, read-only (D2): off / dry-run / armed,
                # whether the cold root exists, both disks' free space, the hot warning.
                # The pass itself is POST only.
                "/v1/maintenance/eps_cold": lambda: __import__(
                    "harness.maintenance.eps_cold", fromlist=["x"]).status(),
                # THE BOARD — notes/ideas/reminders, shared with her. Read side.
                # HER OWN TIME. A read-only view that composes five stores she already
                # writes — see harness/control/agency_feed.py for why it owns nothing.
                "/v1/agency": lambda: __import__(
                    "harness.control.agency_feed", fromlist=["x"]).feed(days=3),
                "/v1/notes": lambda: {
                    "notes": __import__("harness.skills.notes", fromlist=["x"]).live(),
                    "stats": __import__("harness.skills.notes", fromlist=["x"]).stats(),
                    "categories": list(__import__(
                        "harness.skills.notes", fromlist=["x"]).CATEGORIES),
                    "colours": __import__(
                        "harness.skills.notes", fromlist=["x"]).CATEGORY_COLOUR,
                },
                "/v1/notes/due": lambda: {
                    "due": __import__("harness.skills.notes",
                                      fromlist=["x"]).due(include_raised=True),
                },
            }
            # query-string routes (session-scoped)
            _base = self.path.split("?", 1)[0]
            # ── THE RETIRED ROWS ARE STILL ROWS (2026-08-05) ──────────────────────────
            # notes.remove() tombstones (lifecycle=1) rather than deleting, which is the
            # whole store's rule — but /v1/notes served live() only, so the board's
            # "remove" button was indistinguishable from a delete FROM THE PANEL, which
            # is the only place he looks. `?all=1` hands back both, tagged, exactly as
            # the memory panel already does for retired facts.
            if _base == "/v1/notes" and "all=1" in (self.path.split("?", 1) + [""])[1]:
                _N = __import__("harness.skills.notes", fromlist=["x"])
                _rows = _N._load_all()
                _rows.sort(key=lambda r: (r.get("updated_at") or r.get("ts") or ""),
                           reverse=True)
                out = {"notes": [r for r in _rows if not r.get("lifecycle")],
                       "retired": [r for r in _rows if r.get("lifecycle")],
                       "stats": _N.stats(), "categories": list(_N.CATEGORIES),
                       "colours": _N.CATEGORY_COLOUR}
                self.send_response(200); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(json.dumps(out).encode())
                return
            if _base in ("/v1/kairos/outbox", "/v1/kairos/state"):
                from urllib.parse import parse_qs, urlparse
                from harness.kairos import scheduler as _ks
                s = (parse_qs(urlparse(self.path).query).get("session") or ["default"])[0]
                out = ({"messages": _ks.drain(s), "state": _ks.peek_state(s)}
                       if _base == "/v1/kairos/outbox" else _ks.peek_state(s))
                self.send_response(200); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(json.dumps(out).encode())
                return
            # MUSIC AUDIO — ranged, streamed, never slurped. Path is resolved by
            # music.resolve(), which does realpath containment against the library
            # root: refuse rather than sanitise, the same rule as the room's static
            # handler and _persona_layer_write.
            # WHY DOES SHE BELIEVE THIS ROW — the conclusion, its supports with their
            # current liveness, and what rests on it. A GET with a query param rather
            # than a map entry because it takes an argument; the map is for the fixed
            # listings. (2026-08-25 audit: the read side of `derived_from`.)
            if _base == "/v1/telemetry/history":
                from urllib.parse import parse_qs, urlparse as _up2
                _q = parse_qs(_up2(self.path).query)
                try:
                    _hrs = float((_q.get("hours") or ["6"])[0])
                except ValueError:
                    _hrs = 6.0
                res = _telemetry_history_json(_hrs, (_q.get("kind") or [""])[0])
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(payload)
                return
            if _base == "/v1/memory/why":
                from urllib.parse import parse_qs, urlparse as _up
                res = _memory_why_json(
                    (parse_qs(_up(self.path).query).get("name") or [""])[0])
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 404); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(payload)
                return
            if _base == "/v1/files/read":
                try:
                    from urllib.parse import parse_qs, urlparse as _up
                    q = parse_qs(_up(self.path).query)
                    rel = _ws_rel((q.get("path") or [""])[0])
                    ws = os.path.realpath(os.environ.get("HARNESS_WORKSPACE") or os.getcwd())
                    ap = os.path.realpath(os.path.join(ws, rel))
                    # containment on the RESOLVED path, refuse rather than sanitise
                    if not rel or not ap.startswith(ws + os.sep) or not os.path.isfile(ap):
                        res = {"ok": False, "error": "no such file in the workspace"}
                    elif os.path.getsize(ap) > 2_000_000:
                        res = {"ok": False, "error": "too large to open here (2 MB)"}
                    else:
                        with open(ap, encoding="utf-8", errors="replace") as f:
                            res = {"ok": True, "path": rel, "text": f.read()}
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)[:200]}
                payload = json.dumps(res).encode()
                self.send_response(200 if res.get("ok") else 400); _cors(self)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(payload)
                return
            if _base == "/v1/avatar/file":
                # THE CLIENT NAMES A FACE AND A KIND. NEVER AN OUTFIT. What she is
                # wearing comes from the WARDROBE — the one thing that knows — not from
                # the request, so the picture always shows what she chose. (The old
                # rung/ceiling arithmetic is gone with the tiers, 2026-08-21: no clamp,
                # no gated asset, her choice is the whole answer.)
                try:
                    from urllib.parse import parse_qs, urlparse as _up
                    from harness.control import avatar as AV
                    q = parse_qs(_up(self.path).query)
                    face = (q.get("face") or ["calm"])[0]
                    kind = (q.get("kind") or ["still"])[0]
                    gesture = (q.get("gesture") or [""])[0]
                    if kind not in AV.KINDS:
                        self.send_error(400); return
                    outfit = AV.DEFAULT_OUTFIT
                    try:
                        from harness.control import wardrobe as _WD
                        outfit = _WD.resolve()["shown"]
                    except Exception as exc:
                        logger.warning("[avatar] wardrobe unavailable: %s", exc)
                    got = AV.resolve(face, outfit, kind, gesture)
                    if not got:
                        self.send_error(404); return
                    ap = AV.abs_path(got["face"], got["outfit"], got["kind"], got["gesture"])
                    # Containment on the RESOLVED path, the _ws_rel lesson: refuse rather
                    # than sanitise, and check where the path actually landed.
                    rt = os.path.realpath(AV.root())
                    if not os.path.realpath(ap).startswith(rt + os.sep):
                        self.send_error(403); return
                    ctype = "image/png" if ap.endswith(".png") else "video/webm"
                    self._send_ranged(ap, ctype)
                except Exception as exc:
                    logger.warning("[avatar] %s", exc)
                    _safe_error(self, 500)
                return
            if _base == "/v1/wardrobe/outfit":
                # HER CLOTHES, EACH ONE PICTURED. The panel could not show the four
                # outfits because /v1/avatar/file refuses a client-named tier — a rule
                # that was right when the ceiling gated her wardrobe and is now just
                # stopping her from seeing what she owns. This route names the outfit
                # explicitly; there is nothing left to gate, because her choice is
                # unclamped by design since 2026-08-02.
                try:
                    from urllib.parse import parse_qs, urlparse as _up
                    from harness.control import avatar as AV
                    q = parse_qs(_up(self.path).query)
                    outfit = (q.get("outfit") or q.get("tier") or ["mesh-top"])[0]
                    face = (q.get("face") or ["calm"])[0]
                    kind = (q.get("kind") or ["still"])[0]
                    outfit = AV.canon(outfit)      # an old t0..t3 in a URL is a rename
                    if outfit not in AV.OUTFIT_IDS or face not in AV.FACES or kind not in ("still", "loop"):
                        self.send_error(400); return
                    ap = AV.abs_path(face, outfit, kind)
                    rt = os.path.realpath(AV.root())
                    if not os.path.realpath(ap).startswith(rt + os.sep) or not os.path.exists(ap):
                        self.send_error(404); return
                    self._send_ranged(ap, "video/webm" if kind == "loop" else "image/png")
                except Exception as exc:
                    logger.warning("[wardrobe] outfit: %s", exc)
                    _safe_error(self, 500)
                return
            if _base.startswith("/v1/wardrobe/live/"):
                # A LOOK THAT IS ALIVE (2026-12-04). A made look can also have a live build:
                # an Avatar3 puppet rebuilt from that look's own video (live.json plus its
                # textures), installed under <avatar root>/live/<look id>/ by
                # tools/avatar_live_install.py. Path-style, not ?id=, because live.json names
                # its textures relative to itself and the renderer resolves them against this
                # URL. Same rules as /v1/wardrobe/look: only a made look, containment on the
                # RESOLVED path, refuse rather than sanitise. Absent → 404, and the room
                # plays the look's video exactly as before.
                try:
                    from harness.control import wardrobe as WD
                    parts = _base[len("/v1/wardrobe/live/"):].split("/")
                    got = WD.live_file(*parts) if len(parts) == 2 else None
                    if not got:
                        self.send_error(404); return
                    self._send_ranged(*got)
                except Exception as exc:
                    logger.warning("[wardrobe] live: %s", exc)
                    _safe_error(self, 500)
                return
            if _base == "/v1/wardrobe/look":
                # A LOOK SHE ASKED FOR. Same ceiling, same shape as the clip route: the
                # tier is looked up from the want row, checked, and only then is a path
                # built. A look above the ceiling 404s as if it were never made.
                try:
                    from urllib.parse import parse_qs, urlparse as _up
                    from harness.control import avatar as AV
                    from harness.control import wardrobe as WD
                    q = parse_qs(_up(self.path).query)
                    wid = (q.get("id") or [""])[0]
                    # NO CEILING (2026-08-21): a made look is hers to show, full stop.
                    row = next((w for w in WD.wants(state="made")
                                if w.get("id") == wid and w.get("file")), None)
                    if not row:
                        self.send_error(404); return
                    base = os.path.join(WD.root(), "looks")
                    # MOTION IF SHE HAS IT. `kind=loop` asks for the video grown from
                    # this exact still; absent, the still is served and the room shows a
                    # photograph rather than nothing. Same floor discipline as the grid.
                    want_loop = (q.get("kind") or [""])[0] == "loop"
                    name = (row.get("loop") if want_loop else "") or row["file"]
                    ap = os.path.join(base, name)
                    if not os.path.realpath(ap).startswith(os.path.realpath(base) + os.sep):
                        self.send_error(403); return
                    if not os.path.exists(ap):
                        self.send_error(404); return
                    self._send_ranged(ap, "video/webm" if name.endswith(".webm") else "image/png")
                except Exception as exc:
                    logger.warning("[wardrobe] %s", exc)
                    _safe_error(self, 500)
                return
            if _base == "/v1/wardrobe/file":
                # THE CEILING DECIDES, NOT THE URL. The client names a clip id; the tier
                # that clip carries is looked up here and checked against the operator's
                # dial before the path is ever built. A request for a clip above the
                # ceiling 404s exactly as if it did not exist — because as far as this
                # room is concerned it does not.
                try:
                    from urllib.parse import parse_qs, urlparse as _up
                    from harness.control import avatar as AV
                    from harness.control import wardrobe as WD
                    q = parse_qs(_up(self.path).query)
                    cid = (q.get("id") or [""])[0]
                    # NO CEILING (2026-08-21): an imported moment is showable by name.
                    row = next((c for c in WD.clips()
                                if c.get("id") == cid and c.get("have")), None)
                    if not row:
                        self.send_error(404); return
                    ap = os.path.join(WD.clips_dir(), row["file"])
                    rt = os.path.realpath(WD.clips_dir())
                    if not os.path.realpath(ap).startswith(rt + os.sep):
                        self.send_error(403); return
                    self._send_ranged(ap, "video/mp4")
                except Exception as exc:
                    logger.warning("[wardrobe] %s", exc)
                    _safe_error(self, 500)
                return
            if _base == "/v1/music/file":
                try:
                    from urllib.parse import parse_qs, urlparse as _up
                    q = parse_qs(_up(self.path).query)
                    rel = (q.get("path") or [""])[0]
                    from harness.skills import music as _mus
                    ap = _mus.resolve(rel)
                    if not ap:
                        self.send_error(404)
                        return
                    ext = os.path.splitext(ap)[1].lower()
                    self._send_ranged(ap, self._AUDIO_TYPES.get(ext, "application/octet-stream"))
                except Exception as exc:
                    logger.warning("[music] %s", exc)
                    _safe_error(self, 500)
                return
            # THE PERSONA AND CHARACTER WINDOWS (2026-11-26, harness/server/persona_routes.py).
            if _base == "/v1/setup/kit":
                from harness.server import setup_routes as _su
                code, res = _su.get_kit()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(json.dumps(res).encode())
                return
            if _base == "/v1/people":
                from harness.server import people_routes as _pe
                code, res = _pe.get_people()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(json.dumps(res).encode())
                return
            if _base == "/v1/hints":
                from harness import hints as _hn
                self.send_response(200); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(json.dumps(_hn.view()).encode())
                return
            if _base in ("/v1/persona/sections", "/v1/character/flow"):
                from harness.server import persona_routes as _pr
                code, res = (_pr.get_sections if _base == "/v1/persona/sections" else _pr.get_flow)()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(json.dumps(res).encode())
                return
            # THE COMPANION WINDOW (2026-11-26): who she is, bundles, and the file to save.
            if _base == "/v1/companion":
                from harness.server import companion_routes as _cr
                code, res = _cr.get_state()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(json.dumps(res).encode())
                return
            if _base == "/v1/companion/bundle":
                from urllib.parse import parse_qs, urlparse as _upc
                from harness.server import companion_routes as _cr
                _bn = (parse_qs(_upc(self.path).query).get("name") or [""])[0]
                _bp = _cr.bundle_path(_bn)
                if not _bp:
                    self.send_error(404)
                    return
                self._send_ranged(_bp, "application/zip")
                return
            if _base in ("/v1/launch", "/v1/launch/status"):
                from harness.server import launch_routes as _lr
                code, res = (_lr.get_launch if _base == "/v1/launch" else _lr.get_status)()
                self.send_response(code); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(json.dumps(res).encode())
                return
            fn = _json_routes.get(_base)
            if fn is not None:
                self.send_response(200); _cors(self)
                self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(json.dumps(fn()).encode())
            elif self._serve_console_static():
                pass
            else:
                self.send_error(404)

        # ── console statics on the gateway (dashboard lives here; daemon-independent) ──
        _STATIC_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css",
                         ".js": "application/javascript", ".svg": "image/svg+xml",
                         ".json": "application/json", ".mjs": "application/javascript",
                         ".map": "application/json", ".png": "image/png",
                         ".ico": "image/x-icon", ".woff2": "font/woff2"}

        _AUDIO_TYPES = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac",
                        ".ogg": "audio/ogg", ".opus": "audio/ogg",
                        ".flac": "audio/flac", ".wav": "audio/wav",
                        ".webm": "audio/webm"}

        def _send_ranged(self, fp: str, ctype: str) -> None:
            """Serve a file with Range support.

            WITHOUT THIS, SEEKING IS A LIE. A browser that cannot range-request will
            still play a track — it fetches the whole thing — so audio *appears* to
            work and then dragging the scrubber silently re-downloads from zero. It
            also means a 60 MB flac is read entirely into this process's RAM per
            request, on a box whose spare memory is deliberately reserved for WDDM.

            The stdlib handler gives none of this: the project uses raw
            BaseHTTPRequestHandler, not SimpleHTTPRequestHandler, and there is no
            206 anywhere else in the file."""
            size = os.path.getsize(fp)
            rng = self.headers.get("Range", "")
            start, end = 0, size - 1
            partial = False
            if rng.startswith("bytes="):
                spec = rng[6:].split(",")[0].strip()
                a, _, b = spec.partition("-")
                try:
                    if a:
                        start = int(a)
                        end = int(b) if b else size - 1
                    elif b:                       # suffix range: last N bytes
                        start = max(0, size - int(b))
                    if start >= size or start > end:
                        # RFC 9110: an unsatisfiable range is 416, not a silent 200
                        self.send_response(416); _cors(self)
                        self.send_header("Content-Range", f"bytes */{size}")
                        self.end_headers()
                        return
                    end = min(end, size - 1)
                    partial = True
                except ValueError:
                    partial = False
            length = end - start + 1
            self.send_response(206 if partial else 200); _cors(self)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "private, max-age=3600")
            if partial:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            # streamed in chunks, never slurped
            with open(fp, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(262144, left))
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except ConnectionError:
                        # THE BASE CLASS, not two of its three children (2026-08-24).
                        # This named BrokenPipeError and ConnectionResetError; Windows
                        # raises ConnectionAbortedError (WinError 10053) when a <video>
                        # seeks or the tab closes mid-range. It escaped to do_GET, which
                        # called send_error(500) on the dead socket and raised AGAIN:
                        # 654 double tracebacks in var/gateway.log for a thing that is
                        # not an error at all. ConnectionError covers all three.
                        return                    # the player seeked away; normal
                    left -= len(chunk)

        def do_HEAD(self):  # noqa: N802
            # Some media stacks probe with HEAD before ranging. Unimplemented, it
            # returned 501 and the player gave up before it ever asked for bytes.
            if self._guard():
                return
            self.do_GET()

        def _serve_console_static(self) -> bool:
            import os as _os
            path = self.path.split("?", 1)[0]
            if path == "/":
                # THE ROOM IS THE FRONT DOOR (2026-08-21). This served dashboard.html — the
                # July build-progress page — while the room was what he actually opened.
                # dashboard.html is gone; `/` goes where he goes.
                self.send_response(302); _cors(self)
                self.send_header("Location", "/room/"); self.end_headers()
                return True
            name = path.lstrip("/")
            # ── THE ROOM (2026-07-31) ────────────────────────────────────────
            # A built SPA is a directory — index.html plus hashed assets — and this
            # handler was single-flat-filename only, so it could not serve one at
            # all. Exactly ONE subdirectory is allowed, and the containment check
            # is done on the RESOLVED path rather than on the string: `..%2f`,
            # symlinks, and Windows short names all survive a substring check and
            # none of them survive realpath.
            if name.startswith("room/") or name == "room":
                if name == "room":
                    self.send_response(301); _cors(self)
                    self.send_header("Location", "/room/"); self.end_headers()
                    return True
                rel = name[len("room/"):] or "index.html"
                if rel.endswith("/"):
                    rel += "index.html"
                root = _os.path.join(_os.path.dirname(_os.path.dirname(
                    _os.path.dirname(_os.path.abspath(__file__)))), "console", "room")
                fp = _os.path.realpath(_os.path.join(root, rel))
                if not fp.startswith(_os.path.realpath(root) + _os.sep):
                    return False                      # escaped the room
                ext = _os.path.splitext(fp)[1].lower()
                ctype = self._STATIC_TYPES.get(ext)
                if ctype is None or not _os.path.isfile(fp):
                    return False
                with open(fp, "rb") as f:
                    data = f.read()
                self.send_response(200); _cors(self)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                # The room's assets are CONTENT-HASHED by vite (index-<hash>.js), so
                # a long cache is free and correct: a new build is a new name. Without
                # this the 161 KB bundle re-downloaded on every load.
                if "/assets/" in path:
                    self.send_header("Cache-Control", "public, max-age=31536000, immutable")
                else:
                    self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)
                return True
            # everything else: single flat filename only — no traversal, no subdirs
            if not name or "/" in name or "\\" in name or name.startswith("."):
                return False
            ext = _os.path.splitext(name)[1].lower()
            ctype = self._STATIC_TYPES.get(ext)
            if ctype is None:
                return False
            root = _os.path.join(_os.path.dirname(_os.path.dirname(
                _os.path.dirname(_os.path.abspath(__file__)))), "console")
            fp = _os.path.join(root, name)
            if not _os.path.isfile(fp):
                return False
            with open(fp, "rb") as f:
                data = f.read()
            self.send_response(200); _cors(self)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return True

    logger.info("[gateway] stdlib AGENT server on %s:%d (operation=serve)", host, port)
    # Pre-warm is OPT-IN (SP_GATEWAY_PREWARM=1) until the byteexact-on prefill is fast OR the LCP
    # rewind is proven byte-exact: with byteexact required, a pre-warm grinds the GPU ~5 min.
    import os as _os
    if _os.environ.get("SP_GATEWAY_PREWARM") == "1":
        _prewarm()  # background: hydrate the persona+tools prefix into the persist cache
    # KAIROS NEEDS A CLOCK. Her CHECK_IN branch asks "has the room been quiet for a while?"
    # — and silence is not an event, so nothing was ever going to ask it on her behalf. The
    # ticker only consults the POLICY (which says SILENT almost always); it reaches the
    # model only when the policy says speak. Guarded by kairos.enabled, so an operator who
    # has not armed her pays nothing.
    try:
        from harness.kairos import scheduler as _ks
        # WHAT SHE SAYS FIRST IS STILL SOMETHING SHE SAID. Registered before the ticker
        # starts, so no impulse can slip through unrecorded. `user_text=""` because there
        # was no user turn — that is the fact, and inventing one would put words in his
        # mouth in the record her journal is written from.
        _ks.on_spoke(_on_her_own_words)
        # A MODE STARTS ON A BOUNCE, once warm (2026-08-22): the scheduler can rebuild a
        # conversation from the day when a presence mode is armed and nothing is live yet
        _ks.set_seeder(_seed_kairos_from_day)
        def _warm_for_presence() -> bool:
            # PREWARM OFF MEANS NOTHING WILL EVER SET _WARM (2026-08-30): _prewarm()
            # is the event's only writer and runs only behind SP_GATEWAY_PREWARM=1.
            # _await_warm knows this; this closure did not — and since the scheduler
            # now holds ALL impulses on cold (not just the mode seed), a prewarm-off
            # profile would have muted her for the whole process lifetime.
            import os as _os_wp
            if _os_wp.environ.get("SP_GATEWAY_PREWARM") != "1":
                return True
            try:
                from harness.inference.backends import supports as _sup_w
                return _WARM.is_set() or not _sup_w("warm")
            except Exception as _swx:
                _swallowed(logger, "_warm_for_presence", _swx, lane="server")
                return _WARM.is_set()
        _ks.set_warm_ok(_warm_for_presence)
        # ── AND THE THING THAT TELLS A DECLINE FROM A HOLD (2026-09-11) ──────────────
        # `_generate` returns "" when `_longest_session()` is empty — the hold that stops
        # her speaking into a windowed disk rebuild. That empty string reached the last
        # gate and was recorded as "she had nothing to add after all": 927 rows, every one
        # with empty text, 77% of all drops before 09-02. The scheduler cannot see this
        # predicate and `worth_saying` is pure, so it arrives the same way the seeder and
        # the warm gate do. Same expression the hold itself branches on, deliberately —
        # two spellings of "is there a canon" is the bug this whole fix is about.
        _ks.set_canon_ok(lambda: bool(_longest_session()))
        _seed_kairos_from_day()
        # What the LAST gateway flushed on its way down comes back to the queue that is
        # read — this boot is the re-entry point for mode=all/kill, where resume()
        # never runs because the process it lives in died. Warm rows only; the file is
        # append-only and the marker row is the cursor (scheduler.reload_undelivered).
        _ks.reload_undelivered()
        _ks.start_ticker()
        # THE LIBRARIANS WARM UP (2026-08-22, D §4): the archive index refreshes in the
        # background now, so the first deep recall of the day is not a 40 s tool call.
        try:
            from harness.sidecar import archive as _arc
            _arc.warm()
        except Exception as _swx:
            _swallowed(logger, "_serve_stall_watch", _swx, lane="server")
    except Exception as exc:
        logger.warning("[gateway] kairos ticker not started: %s", exc)
    # THE ROOM, ON A TIMER. Started unconditionally; the thread itself re-reads
    # SP_AMBIENT every beat and does nothing while it is off. That is deliberate:
    # a watcher started only when armed would need a restart to arm, and an off
    # switch you have to reboot to use is not an off switch.
    # HOURLY BACKUP. Started unconditionally; the thread re-reads SP_BACKUP every
    # beat and does nothing while off, so turning it off does not need a restart.
    # Her state is gitignored by design, which means git is not a safety net —
    # something else has to be, and on 2026-07-31 nothing was.
    try:
        from harness.control import backup as _bk
        _bk.start()
        logger.info("[gateway] backup: enabled=%s every %.0fs -> %s",
                    _bk.ENABLED, _bk.INTERVAL_S, _bk.DIR)
    except Exception as exc:
        logger.warning("[gateway] backup not started: %s", exc)
    # THE BUNDLED FACE, ONCE. A fresh clone's avatar directory is empty and the room
    # draws the fallback SVG; `assets/avatar-default/` is one outfit across the seven
    # faces plus six gestures, and this lays it down the first time this set is seen.
    # It only ever fills gaps and it records the set id, so it cannot overwrite a
    # wardrobe and cannot hand back a gesture you deleted. THE GATEWAY is the one
    # caller: serve.py always starts it, `--gateway-only` goes through it too, and a
    # second call site is the duplicate this repo keeps paying for (AGENTS.md §0).
    try:
        from harness.control import avatar_seed as _seed
        _r = _seed.seed()
        logger.info("[gateway] avatar defaults: %s", _r)
    except Exception as exc:
        logger.warning("[gateway] avatar defaults not seeded: %s", exc)
    try:
        from harness.senses import ambient as _amb
        _amb.start()
        logger.info("[gateway] ambient eye: enabled=%s every %.0fs",
                    _amb.enabled(), _amb.interval_s())
    except Exception as exc:
        logger.warning("[gateway] ambient eye not started: %s", exc)
    # AND SOMETHING HAS TO WATCH THE DAEMON. On 2026-08-03 he wrote to her first thing and
    # got `[WinError 10061] ... actively refused it` — the daemon had died in the night and
    # nothing noticed, because serve.py Popens it and exits. `_do_restart` is passed in
    # rather than imported by the watchdog: the gateway owns the one restart door (it goes
    # through serve.py, so the profile and env guards still run) and a second relaunch path
    # is the duplicate this repo keeps paying for.
    try:
        from harness.control import watchdog as _wd
        _wd.start(_do_restart)
        logger.info("[gateway] watchdog: enabled=%s every %.0fs (restart floor %.0fs)",
                    _wd.enabled(), _wd.interval_s(), _wd.cooldown_s())
    except Exception as exc:
        logger.warning("[gateway] watchdog not started: %s", exc)
    # AND THE DAY NEEDS A CLOCK TOO. The kairos ticker asks "has the room gone quiet?"
    # every 15 s; nothing ever asked "has the day ended?". So the narrative had never been
    # written, the personality curator never ran on a schedule, world.refresh() was
    # reachable only by hand, and spine receipts were never flushed. Off unless the
    # profile sets an hour.
    try:
        start_consolidation_ticker()
    except Exception as exc:
        logger.warning("[gateway] day boundary not armed: %s", exc)
    # HOME ASSISTANT (2026-08-26). Self-disarming: no token, no thread. It carries the one
    # thing no sensor we can reach produces — whether he is asleep — and it must never be
    # able to stop the gateway coming up, so its own failure is a warning and nothing more.
    try:
        start_ha_poller()
    except Exception as exc:
        logger.warning("[gateway] home assistant not armed: %s", exc)
    # THIS HOME IS LIVE (2026-11-26): bundle.py refuses to move a live home's stores; a
    # reset/load from the room is scheduled and serve.py applies it before the next start.
    try:
        from harness import home as _home
        _home.claim_live()
    except Exception as exc:
        logger.warning("[gateway] home live marker not written: %s", exc)
    ThreadingHTTPServer((host, port), Handler).serve_forever()


def run(host: str = "127.0.0.1", port: int = 8800) -> None:
    """Start the agent gateway (zero-dep stdlib server with native /v1/chat + OpenAI surface)."""
    _run_stdlib(host, port)


if __name__ == "__main__":
    # ── WHERE IT LISTENS IS A DECISION, AND IT IS HIS (2026-08-26) ──────────────────
    # LOOPBACK IS THE SECURITY MODEL. `_origin_ok` returns True when there is NO Origin
    # header — curl, a script, the watch agent — so the origin check defends against a
    # BROWSER and nothing else. On loopback that is complete. Off loopback it is not: any
    # device that can reach this port can POST /v1/chat, which has shell access and file
    # write through the tool loop, read /v1/memory, and call /v1/shutdown.
    #
    # He asked for the LAN and accepted that, in his words: "I am the only one who uses
    # the network." So the default here is unchanged — 127.0.0.1, for anyone who runs this
    # framework and has not made that decision — and the knob is what carries it.
    #
    # SCOPING IS STILL DONE, because "the network" means ONE of his networks. This machine
    # is on Control (10.0.0.0/24, his) and also on 192.168.1.0/24, which is a GUEST
    # connection, plus three virtual switches. `0.0.0.0` would put her on all of them. The
    # bind is broad because loopback must keep working for the room; a firewall rule scoped
    # to the Control subnet is what keeps her off the network that is not his.
    # See docs/OFF-BY-DEFAULT.md and tools/lan_bind.py.
    run(host=os.environ.get("SP_GATEWAY_BIND") or "127.0.0.1",
        port=int(os.environ.get("SP_GATEWAY_PORT") or "8800"))
