"""G-SPAN-STEER — the span-steering dial is off by default, sent only to an engine that can take
it, marks exactly the persona and this turn's memory note, and the engine caps beta. OFFLINE.

2026-11-30, from Gemma4-Research A02 (RunPod, ~$1): +beta on the attention logits the GLOBAL heads
put on her persona's tokens is a dial. beta 2 over all 10 global heads follows the persona file's own
conventions harder and stays coherent; beta 4 breaks (leaked channel tokens, loops, the persona copied
into replies). The persona is worth only 0.03 nats past 8k tokens, so it is NOT a drift fix; its other
use is steering toward content the history does not carry (this turn's recalled memory).

  §1 OFF: no knob set -> the request body is untouched (same dict, no attn_spans, messages not copied)
  §2 the capability: an engine that does not declare `attn_spans` never sees a marker, armed or not;
     the sp-daemon declares it and a generic OpenAI endpoint does not
  §3 armed on an sp backend: the persona is wrapped in its markers inside the system message, the
     body carries attn_spans, the caller's transcript is NOT mutated, and stripping the markers gives
     back exactly the bytes that were sent before
  §4 the memory dial marks the LAST user message's recall note only (history notes stay unmarked),
     and app.py builds that note from span_steer's own constant
  §5 the real system prompt: load_agent_system() records the persona and the marker finds it inside
     system_bundle()'s content (a persona the marker cannot find is a dial that silently does nothing)
  §6 the profile: serve.build_env maps all four knobs, companion ships them OFF, and the cap is 3
  §7 the engine: the request fields exist in routes.rs, the hard cap is 4, beta 0/no field is the
     null floor in every served attention kernel (source), and the self-test is wired
     (skipped where engine/ is not in the tree). `SP_SPAN_SELFTEST=1` also RUNS the engine
     self-test (needs the CUDA build and a GPU): beta 0 bitwise == no span on all 10 kernels.

    python harness_tests/g_span_steer.py
"""
import copy
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from harness_tests._gate import sandbox, check, finish, omit, utf8_stdout  # noqa: E402

utf8_stdout()
PERSONA = ("# Who I am\n\nI am Kai. I speak plainly, I tease, and I mark my moods with [MOOD:x].\n"
           "When something changes me I keep it: [TRAIT:+curious].\n")
SB = sandbox("g_span_steer", persona=PERSONA)  # FIRST, before any harness. import
for _k in ("SP_SPAN_STEER_PERSONA", "SP_SPAN_STEER_MEMORY", "SP_SPAN_STEER_HEADS"):
    os.environ.pop(_k, None)

from harness.inference import span_steer as ss  # noqa: E402
from harness.inference.backends import SP_CAPS, OPENAI_CAPS, caps_for  # noqa: E402

G = "G-SPAN-STEER"
SYS = "You are someone.\n\n" + PERSONA.strip() + "\n\nYou have tools. ..."
NOTE = ss.RECALL_NOTE_HEAD + "  - he likes rain"


def _msgs():
    return [{"role": "system", "content": SYS},
            {"role": "user", "content": "earlier\n\n" + NOTE},
            {"role": "assistant", "content": "ok"},
            {"role": "user", "content": "now?\n\n" + NOTE}]


ss.set_persona_text(PERSONA.strip())

# ── §1 OFF ──────────────────────────────────────────────────────────────────────────
print("\n§1 off by default")
m0 = _msgs()
b0 = {"messages": m0, "max_tokens": 8}
out = ss.apply(b0, SP_CAPS)
check("no knob: the body is the same object", out is b0)
check("no knob: no attn_spans key", "attn_spans" not in out and "attn_span_heads" not in out)
check("no knob: the messages are the caller's own list", out["messages"] is m0)
os.environ["SP_SPAN_STEER_PERSONA"] = "0.0"
os.environ["SP_SPAN_STEER_MEMORY"] = "0"
check("knobs at 0.0 (what serve.py writes for off): still untouched",
      "attn_spans" not in ss.apply({"messages": _msgs()}, SP_CAPS))

# ── §2 the capability ───────────────────────────────────────────────────────────────
print("\n§2 the capability")
os.environ["SP_SPAN_STEER_PERSONA"] = "2"
os.environ["SP_SPAN_STEER_MEMORY"] = "1.5"
check("the sp-daemon declares attn_spans", "attn_spans" in SP_CAPS)
check("a generic OpenAI endpoint does not", "attn_spans" not in OPENAI_CAPS
      and "attn_spans" not in caps_for("openai", "llamacpp", True))
bo = ss.apply({"messages": _msgs()}, OPENAI_CAPS)
check("armed, but an openai backend: no attn_spans and no marker anywhere",
      "attn_spans" not in bo and all(ss.MARK_OPEN not in m["content"] for m in bo["messages"]))

# ── §3 armed on an sp backend ──────────────────────────────────────────────────────
print("\n§3 armed persona on the sp backend")
os.environ["SP_SPAN_STEER_MEMORY"] = "0"
m3 = _msgs()
before = copy.deepcopy(m3)
b3 = ss.apply({"messages": m3}, SP_CAPS)
sysc = b3["messages"][0]["content"]
check("armed persona is marked on an sp backend",
      b3.get("attn_spans") == [{"marker": "persona", "beta": 2.0}], b3.get("attn_spans"))
check("the markers wrap exactly the persona text",
      ss.open_marker("persona") + PERSONA.strip() + ss.close_marker("persona") in sysc)
check("the caller's transcript is not mutated", m3 == before)
check("stripping the markers gives back the unmarked bytes",
      [ss.strip(m["content"]) for m in b3["messages"]] == [m["content"] for m in before])
check("no heads knob: no attn_span_heads (engine default = every global head)",
      "attn_span_heads" not in b3)
os.environ["SP_SPAN_STEER_HEADS"] = "0, 3,x,5"
check("heads knob parses to a list of ints", ss.apply({"messages": _msgs()}, SP_CAPS)
      .get("attn_span_heads") == [0, 3, 5])
os.environ.pop("SP_SPAN_STEER_HEADS")
ss.set_persona_text("text that is not in the prompt")
check("a persona the marker cannot find sends no span (never a misplaced one)",
      "attn_spans" not in ss.apply({"messages": _msgs()}, SP_CAPS))
ss.set_persona_text(PERSONA.strip())

# ── §4 the memory dial ─────────────────────────────────────────────────────────────
print("\n§4 the memory dial")
os.environ["SP_SPAN_STEER_PERSONA"] = "0"
os.environ["SP_SPAN_STEER_MEMORY"] = "1.5"
b4 = ss.apply({"messages": _msgs()}, SP_CAPS)
check("memory span sent", b4.get("attn_spans") == [{"marker": "memory", "beta": 1.5}],
      b4.get("attn_spans"))
last = b4["messages"][3]["content"]
check("the LAST user message's note is wrapped, to the end of the message",
      last == "now?\n\n" + ss.open_marker("memory") + NOTE + ss.close_marker("memory"))
check("the history note is not", ss.MARK_OPEN not in b4["messages"][1]["content"])
check("the system message is not touched by the memory dial",
      ss.MARK_OPEN not in b4["messages"][0]["content"])
# (that app.py builds the note from RECALL_NOTE_HEAD is G-DAY-TRANSCRIPT's anchor; G-SRC-TRAP
# forbids a second gate reading app.py as a file)

# ── §5 the real system prompt ──────────────────────────────────────────────────────
print("\n§5 the persona is findable in her real system prompt")
for _k in ("SP_SPAN_STEER_PERSONA", "SP_SPAN_STEER_MEMORY"):
    os.environ.pop(_k, None)
try:
    from harness import agent  # noqa: E402
    agent.invalidate_system_prefix("g_span_steer")
    content = agent.system_bundle()[0]
    rec = ss.persona_text()
    # The sandbox may compose persona/ fragments rather than the seeded persona.md; either way
    # what matters is that what was RECORDED is what the marker then finds.
    check("load_agent_system recorded a persona", len(rec) > 20, "%d chars" % len(rec))
    w = ss.wrap(content, rec, "persona")
    check("the marker finds it inside system_bundle()'s content", w is not None)
    check("...and finds the persona, not something else",
          w is not None and (ss.open_marker("persona") + rec) in w)
except Exception as ex:  # noqa: BLE001
    check("system_bundle builds in the sandbox", False, repr(ex))

# ── §6 the profile ─────────────────────────────────────────────────────────────────
print("\n§6 the profile knob")
import serve  # noqa: E402
c = copy.deepcopy(serve.load_profile("companion"))
dec = c.get("decode", {})
# ABSENT IS OFF (2026-11-30). serve.build_env reads a missing key as 0.0, so the gate does too.
# It defaulted to 1 here and went red in the Kairos export, where the scrub turns this profile's
# name into `companion` — an external-engine profile that carries no steering keys at all.
check("companion ships the persona dial OFF", float(dec.get("span_steer_persona", 0.0) or 0.0) == 0.0,
      dec.get("span_steer_persona"))
check("companion ships the memory dial OFF", float(dec.get("span_steer_memory", 0.0) or 0.0) == 0.0,
      dec.get("span_steer_memory"))
try:
    env = serve.build_env(copy.deepcopy(c))
    check("build_env maps the persona dial (off = 0.0)", env.get("SP_SPAN_STEER_PERSONA") == "0.0",
          env.get("SP_SPAN_STEER_PERSONA"))
    check("build_env maps the memory dial", env.get("SP_SPAN_STEER_MEMORY") == "0.0")
    check("build_env maps the heads list (empty = every global head)",
          env.get("SP_SPAN_STEER_HEADS", "") == "")
    check("build_env maps the cap, 2 by default (A07: 3 buys nothing)", env.get("SP_ATTN_SPAN_BETA_MAX") == "2.0")
    c2 = copy.deepcopy(c)
    c2["decode"]["span_steer_persona"] = 2.0
    c2["decode"]["span_steer_heads"] = "0,1"
    env2 = serve.build_env(c2)
    check("an armed dial reaches the env", env2.get("SP_SPAN_STEER_PERSONA") == "2.0"
          and env2.get("SP_SPAN_STEER_HEADS") == "0,1")
except SystemExit as ex:
    check("build_env accepts companion", False, repr(ex))

# ── §7 the engine ──────────────────────────────────────────────────────────────────
print("\n§7 the engine")
ENG = os.path.join(ROOT, "engine")
CU = os.path.join(ENG, "src", "backends", "cuda", "cuda_forward.cu")
RS = os.path.join(ENG, "tools", "sp_daemon", "src")
if not os.path.exists(CU):
    omit("§7 the engine", "engine/ is not in this tree — it needs the engine source")
else:
    def code(path):
        """The file with comments blanked, so prose explaining the change cannot pass for it."""
        t = open(path, encoding="utf-8", errors="replace").read()
        t = re.sub(r"/\*.*?\*/", "", t, flags=re.S)
        return "\n".join(l.split("//", 1)[0] for l in t.splitlines())
    cu = code(CU)
    routes = code(os.path.join(RS, "routes.rs"))
    steer = code(os.path.join(RS, "span_steer.rs"))
    check("ChatRequest declares attn_spans", re.search(r"pub attn_spans:\s*Vec<", routes) is not None)
    check("ChatRequest declares attn_span_heads",
          re.search(r"pub attn_span_heads:\s*Vec<u32>", routes) is not None)
    check("the hard cap is 4 (A02's breakdown)",
          re.search(r"BETA_HARD_MAX:\s*f32\s*=\s*4\.0", steer) is not None)
    check("the default cap is 2", re.search(r"BETA_DEFAULT_MAX:\s*f32\s*=\s*2\.0", steer) is not None)
    check("beta is clamped to the cap before the engine",
          re.search(r"r\.beta\.clamp\(-cap,\s*cap\)", steer) is not None)
    check("the guard disarms on drop", re.search(
        r"impl Drop for SpanBiasGuard[^}]*span_bias_set\(self\.0,\s*&\[\],\s*0\)", routes, re.S) is not None)
    # /v1/score takes spans too (2026-12-01, Gemma4-Research A07): the measured dial's regression path.
    sc = re.search(r"pub async fn v1_score\((.*?)\n\}\n", routes, re.S)
    sc = sc.group(1) if sc else ""
    check("ScoreRequest declares attn_spans",
          re.search(r"pub struct ScoreRequest\s*\{[^}]*pub attn_spans:\s*Vec<", routes, re.S) is not None)
    check("score resolves through the same cap as chat",
          "span_steer::resolve(" in sc and "span_steer::beta_cap()" in sc)
    check("score refuses spans it could not arm (never scores the null floor by accident)",
          "none could be applied" in sc)
    check("score arms under its own guard, which disarms on drop", re.search(
        r"impl Drop for ScoreSpanGuard[^}]*span_bias_set\(self\.0,\s*&\[\],\s*0\)", sc, re.S) is not None)
    check("score disarms before the scratch is released",
          re.search(r"drop\(_span_guard\);\s*unsafe \{ kv::release_for_model\(scratch\) \}", sc) is not None)
    body = re.search(r"float g4_sb_add\([^)]*\)\s*\{(.*?)\n\}", cu, re.S)
    check("g4_sb_add exists", body is not None)
    if body:
        b = body.group(1)
        check("no spans -> the score comes back untouched (the null floor)",
              re.search(r"if \(c_g4_sb\.n == 0 \|\| win >= 0\) return s;", b) is not None)
        check("only queries past the span take it (A02: queries after the persona)",
              "qpos >= c_g4_sb.s1[i]" in b)
    for k in ("k_attn_decode_win_tiled_T", "k_attn_decode_win_tiled_v2_T", "k_attn_decode_split_T",
              "k_attn_decode_win_dyn_T", "k_attn_from_T", "k_attn_from_tiled_T",
              "k_attn_from_tiled_v2_T", "k_attn_v2", "k_attn", "k_pf_softmax"):
        mm = re.search(r"__global__ void (?:__launch_bounds__\(\w+\)\s*)?\n?" + k + r"\((.*?)\n\}", cu, re.S)
        check("served kernel %s adds g4_sb_add to its scores" % k,
              mm is not None and "g4_sb_add(" in mm.group(1))
    main_rs = code(os.path.join(RS, "main.rs"))
    check("sp-daemon --span-bias-selftest is wired", "--span-bias-selftest" in main_rs
          and "span_bias_selftest()" in main_rs)
    if os.environ.get("SP_SPAN_SELFTEST") == "1":
        exe = os.path.join(ENG, "tools", "sp_daemon", "target-wirecuda", "release", "sp-daemon.exe")
        if not os.path.exists(exe):
            omit("engine self-test", "SP_SPAN_SELFTEST=1 but no %s" % exe)
        else:
            r = subprocess.run([exe, "--span-bias-selftest"], capture_output=True, text=True, timeout=300)
            fails = [l for l in r.stdout.splitlines() if l.startswith("FAIL")]
            check("engine self-test passes (beta 0 bitwise == no span on every kernel)",
                  r.returncode == 0 and "SPAN-BIAS SELFTEST: PASS" in r.stdout, fails or r.stdout[-300:])
            check("engine self-test checked all 10 kernels x beta0",
                  r.stdout.count(": beta0 == none") == 10)

finish(G)
