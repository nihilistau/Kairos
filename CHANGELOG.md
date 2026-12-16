# Changelog

## 0.9.6 — A roleplay scene keeps its prompt warm (2026-12-16)

* During a scene, the standing scene instructions stay where they were written, and the
  current heat and the director's guidance are added at the end of each turn. A change of
  heat used to rewrite the front of the prompt, so the next reply re-read the whole
  conversation. She still hears the current rung every turn. Leaving the scene, switching
  roleplay off, or starting a different scene still clears that framing.

## 0.9.5 — Live portraits whose arms and hands move (2026-12-05)

* A live build can now give an arm or hand its own small turn about its joint, and a hand a second finger
  pose it switches to now and then. The idle uses them gently. Only looks whose frames show a limb
  clearly have one; other builds, and builds made before this, behave as before.

## 0.9.4 — A live portrait whose head moves (2026-12-05)

* In a live portrait the head now moves while idle: a slow drift in posture with a smaller wander on
  top, and it turns after the eyes, so when the eyes go to you the head follows a moment later.
  Builds made before this keep their old, smaller head motion.

## 0.9.3 — Live portraits with a window behind them (2026-12-04)

* The live portrait renderer can now keep rain falling over sky that only some of a look's frames
  show, such as sky uncovered when the head moves. Earlier this sky was painted from one window mask,
  so rain could stop or smear at its edge. Existing live builds look the same.

## 0.9.2 — A live portrait, and a lower span-steering cap (2026-12-04)

* A look in the room's portrait can now have a live build: a small WebGL puppet whose mouth follows
  the companion's voice, whose eyes turn to you while it speaks or while you type, and whose
  expression follows its mood. Without a build installed, a look shows its video exactly as before;
  if a build fails to load, the portrait falls back to the video. The voice is never routed through
  the puppet, so a browser that blocks audio processing cannot silence it.
* Span steering's default strength cap is now 2 (0.9.1 said 3). In testing, 3 bought nothing over 2.
  The hard limit is still 4, and the dial is still off unless you set it.

## 0.9.1 — Span steering, off by default (2026-11-30)

* A new, experimental dial lets the Kairos engine make the model attend harder to parts of its own
  prompt: the companion's persona, or the memories recalled for this turn. In testing, a strength of 2
  made the companion follow its persona file's own conventions more closely and stayed coherent; 4
  broke down, so the engine never allows more than 4 (3 by default). It is off unless you set
  `span_steer_persona` or `span_steer_memory` in a profile's `[decode]` section, and only the Kairos
  engine can use it. Turning the persona dial on or off costs one slow first reply.

## 0.9.0 — The first release (2026-11-27)

The first tagged release of Kairos. It gathers everything since the launcher arrived in
0.8.88: companion homes and bundles, people and users, Get set up (models, llama.cpp or the
Kairos engine, with every download checked and approved), the lobby page, merging two copies
of a companion, and the fixes listed below it.

* The README now describes installing the Kairos engine from Get set up, merging companions,
  and the engine's two release zips.
* The offline tests pass on a plain install without numpy, and one timing test no longer
  fails on a slow shared machine.

## 0.8.99 — export hygiene (2026-11-27)

* Removed a few build-machine paths and a machine name from comments and docstrings, and taught the export's checks to catch that kind of path next time.

## 0.8.98 — The engine guards the flat attention kernel itself (2026-11-27)

* The next Kairos engine release falls back to the tiled attention kernel by itself when the flat
  one cannot run, and turns segment graphs off where they would replay a stale context. Until
  you have that release, `serve.py` keeps refusing those settings, as in 0.8.97.

## 0.8.97 — The native engine profile no longer produces garbage by hand (2026-11-27)

* `profiles/sp.toml` used the flat attention kernel, which cannot launch above a context of
  12,096 tokens. The engine kept going with stale attention and answered with runs of digits.
  `sp.toml` now uses the tiled kernel (`attn_tile = 1024`), a context long enough for a
  companion's system prompt (`pmax = 20000`), and `byteexact = false`, which the 26B MoE model
  needs. It now answers correctly, though slowly: Get set up's profile is the fast one.
* `serve.py` refuses a native profile that asks for the flat kernel above that size, or with
  segment graphs (`seg_graph`), and says which setting to change.

## 0.8.96 — The native engine's profile works out of the box (2026-11-26)

* The profile Get set up writes for the Kairos engine now carries the settings the model is
  tested with (on a 12 GB RTX 2060). Without them it could not serve a companion: the system
  prompt was too long for its limit, and the model's output was garbage. On smaller cards the
  expert cache is scaled down; that is untested.

## 0.8.95 — Get set up can install the native engine (2026-11-26)

* **Choosing "Kairos engine" in Get set up now works end to end.** You approve the engine,
  then the model converter it ships. Setup converts the model to `.sp` (a few minutes for
  the 26B; the room shows a Convert step) and writes a native profile. Before this, that
  choice produced a profile that could not start.
* Setup prefers the engine release that includes NVIDIA's CUDA libraries, so nothing else
  needs installing.

## 0.8.94 — Exporting a companion into a new folder works (2026-11-26)

* `python tools/companion.py export <id> --out <path>` now creates the folder if it does not exist yet.

## 0.8.93 — Faster on smaller cards; stop really stops (2026-11-26)

* **llama.cpp now fits the model to your card itself.** Get set up used to force every layer onto the GPU. On a 12 GB card with the 26B model, that ran at about 2 words a second. Setup now leaves the split to llama.cpp, which ran about ten times faster on the same card. If you set up before this version, run Get set up again, or delete `-ngl` and `99` (and `-ngld` and `99`) from the `[engine] command` line of your profile.
* **`kairos.bat stop` stops what `kairos.bat start` started,** including the engine that setup configured, and a companion running on a port other than the default.

## 0.8.92 — The model converter is included; merging two copies of a companion (2026-11-26)

* **The native engine's model converter is included** (`engine/tools/sp_transcode`, built with `engine\build-transcode.bat`). Get set up uses it to turn a GGUF into the `.sp` files the native engine loads. A bug that would have stopped every such conversion is fixed.
* **Merge two copies of a companion:** `python tools/companion.py merge <companion> <other-copy>` brings what the other copy remembered, said and wrote into this one. It never removes or overwrites anything, and it takes a backup first.
* **Get set up's download progress** now counts up while it downloads, instead of showing 0.0 GB.

## 0.8.91 — First-time setup in one place (2026-11-26)

* **One place for first-time setup.** `kairos.bat` → **9 – get set up** now also creates your companion (or uses one you have) and asks your name, so she knows who she is talking to from the first turn.
* **Models you already have are reused.** Point setup at the folders where you keep models. A file already there is used once its checksum matches, instead of downloading it again.
* **The README's Getting started** now begins with the launcher.

## 0.8.90 — The lobby page; RunPod as a launch choice (2026-11-26)

* `kairos.bat lobby` opens the launcher as a page at http://127.0.0.1:8799/. Pick the companion, who is talking to her and how she runs, then start or stop.
* **RunPod:** a profile with a `[runpod]` table runs the model on a rented RunPod pod. Your companion's memory and everything else stay on your machine. Starting rents the pod. Stopping runs her end-of-day pass, then terminates the pod so nothing keeps billing. The API keys stay in files under `var/secrets/`.

## 0.8.89 — Get set up: models and engines downloaded and configured for you (2026-11-26)

* **Get set up** (System folder), or `python -m harness.setup` in a terminal, or option 9 in `kairos.bat`:
  1. It looks at your graphics card and memory, and suggests an engine and a model.
  2. It downloads them. Downloads resume if interrupted, and every file is checked against its published checksum.
  3. Before the engine runs, you approve it by its checksum.
  4. It writes a profile that starts the engine for you.
* **Models:** Gemma 4 26B-A4B (recommended), Gemma 4 31B, and uncensored builds of each. The uncensored ones come with a warning.
* **Engines:** llama.cpp (NVIDIA CUDA, Vulkan, CPU, Linux), an engine you already run (LM Studio, Ollama…), or the native Kairos engine once its release is published.
* **New profile key:** `[engine] command`. A profile can now start its own engine, and `serve.py --stop` stops it again.

## 0.8.88 — A launcher, and switching companions (2026-11-26)

* **`kairos.bat`** (or `./kairos.sh`) opens a small menu: pick the companion, who is talking to her, and how she runs, then start, stop, back up, or open the room. `kairos.bat start --profile=companion --companion=ivy` does the same without the menu.
* **Switch companion** from the Companion window. On the native engine the model reloads too, which takes a couple of minutes. On an external engine it takes a few seconds.

## 0.8.87 — People, pets and places; more than one user (2026-11-26)

* **People** (Her folder) holds who and what your companion knows: people, pets, places, things. Each has a name and nicknames, who they are to you, and notes. She can suggest someone she hears about, and you confirm it. Nothing is deleted.
* **More than one user.** Add users in People and switch who she is talking to; switching takes a quick restart. What one person tells her in confidence (passwords, PINs, codes) is never brought up with anyone else.
* Facts she remembers are linked to the people they are about, and she can remember facts about your pets and friends, not only about you.
* The guided Character flow now ends with "who you are" and "the people in your life".
* With a companion home, the active user in People replaces `[user]` in the profile. `[user]` only fills in the first user.

## 0.8.86 — Make your companion a question at a time; her persona as sections; first-run hints (2026-11-26)

* **Character** (Her folder) makes a companion a question at a time: her name, who she is, how she sounds, what she cares about, where she comes from, the two of you, her ways, how she looks, her limits, her voice. Each question has a tip, examples you can click, and a live preview of what she will read about herself. Skip any step but her name, and the starter persona covers it. Finish with a new companion, or rewrite the current one.
* **Persona** (Her folder) shows who she is as titled sections you can edit, reorder, add to, retire and restore. Nothing is deleted. Changes apply from her next session.
* **First-run hints:** on a fresh setup the room shows one hint at a time: how to talk to her, memory, the journal, clothing, voice, backups and more. Each goes away once you have tried the thing it is about. Turn them off from the card, or bring them back from the Companion window.

## 0.8.85 — Save, load, reset and undo your companion (2026-11-26)

* A new **Companion** window (System folder). Save her as a `.kairos` bundle — pick personality, history, receipts & logs, face — and download it, or upload one from another machine.
* **Load & reset:** start fresh (personality, history, or both), or load either from a bundle. You type her name to confirm a reset. The change happens at her next start, and the window offers the ~20-second restart.
* **Nothing is deleted.** The old contents move to the companion's `archive/` folder and a bundle of them is saved first; **Undo** puts them back.
* **Create a new companion** (Companion window → Companions, or `python tools/companion.py create <id> --name …`). She starts with the persona template already in her name, the default face and wardrobe, and a voice of her own. By default she uses the local voice on your machine (offline, no key). An xAI voice no other companion uses is kept ready if you switch, or you can pick one.
* Make a new companion from a bundle without touching the current one. Anything the bundle lacks is filled in the same way.
* Fixed: restarting from the room kept the profile's companion rather than the one you started with `--companion=`. Held-back messages, the deep-recall index, game screenshots and book bookmarks now belong to each companion.
* The room's name in the taskbar and the browser tab is the companion's.
* The same from a terminal: `python tools/companion.py list | export | inspect | new | load | reset | undo`.
* Needs a companion home (`[companion] home` in the profile, or `--companion=<id>`).

## 0.8.84 — A companion is a folder; she says the name you gave her (2026-11-26)

* A companion can live in its own folder: `companions/<id>/companion.toml` names her (`[companion] id`, `name`) and, optionally, where any of her stores are (`[paths]`). Point a profile at it with `[companion] home = "<id>"`, or pass `--companion=<id>` to `serve.py`. Every store (memory, persona, knobs, journal, wardrobe, receipts) then lives inside that folder, and the hourly backup goes to `var/backups/<id>`. A profile that names a store path as well as a home is refused at startup. Without a home, nothing changes.
* The companion's own name is no longer fixed. Prompts that said "You are Kairos" now use the name in `companion.toml` (or `[companion] name` in the profile without a home).
* Fixed: the deep-recall query prefix had a garbled phrase in it, and two windows read the personality journal from the repo folder even when a different store was configured.

## 0.8.83 — A research knob to switch off chosen MoE experts (2026-11-23)

* New `[decode] expert_mask` profile key (`SP_G4_EXPERT_MASK`): a file of `layer expert` pairs the engine's router will never select, for pruning experiments. Empty, as shipped, changes nothing. A mask file that is set but unreadable or malformed stops the engine instead of running unmasked.

## 0.8.82 — Tool descriptions use your name and pronouns too (2026-11-19)

* The tool descriptions the companion reads follow `[user]` as well. Fifteen of them still said "he"/"his" or "Sam" (the body, wardrobe, notes, presence and house tools, and consult); with `[user]` unset they now say "the user" and they/them. Tool names are unchanged.

## 0.8.81 — She is yours from the first turn: your persona, your name, Python 3.13 (2026-11-19)

* A fresh install now gets its persona. Following the setup steps (`cp -r persona-template persona`) never creates `persona.md`, and without it the `persona/` fragments were silently skipped, so the companion answered with a generic tool-agent prompt. The fragments now compose whether or not `persona.md` exists.
* `/v1/setup` reports what actually reached the companion's prompt: `persona_file` (present / empty / missing), `composed` (how many fragments), `fallback`, and a `warning` when fragments exist but none were used.
* Tell the companion who you are. A new `[user]` section in the profile takes `name` and `pronouns` (`"he/him/his"`, `"she/her/her"`, `"they/them/their"`, or your own three forms). Left empty, as shipped, it says "the user" and they/them. It used to call everyone "Sam" and "he".
* Python 3.13 works. The voice module imports `audioop`, which 3.13 removed; the `audioop-lts` backport is now installed automatically on 3.13 and later (nothing changes below that). CI runs on 3.13 too.

## 0.8.80 — Other apps can tell her what you were doing (2026-11-08)

* Apps can append what you did to `var/memory/activity/<app>/<day>.jsonl` (one JSON line per event: `at`, `event`, `title`, optional `ref` and `private`). `harness/model/activity.py` is the contract, a `record()` helper and the one reader. A `private` row is never read by anything.
* The memory graph turns each event into an `app_event` node and links it with a fifth rule, `activity`: the next event in the same app that day, the turn it happened during (within 10 minutes), and the first turn of its day. The graph is still off by default; nothing reaches her unless `[graph]` switches are on.
* An event reaches her labelled as an app event ("(in primer, open_page) Kookaburra"), never as something you said, and a title carrying a secret is withheld exactly as a turn would be.

## 0.8.79 — An OpenAI-compatible engine behind Cloudflare (RunPod) works (2026-11-08)

* Requests to an `openai` engine, and the launcher's startup probe, now send a named User-Agent (`kairos-harness/1.0`). RunPod's proxy runs through Cloudflare, which refuses Python's default with a 403 before the request reaches the model.
* On the `openai` engine with thinking on, her reply is no longer put on the thought lane. llama-server and vLLM return reasoning separately (`reasoning_content`) and never send the close marker the gateway was waiting for, so a stream assumed to start inside a thought never left it.

## 0.8.78 — The graph's profile checks tightened (2026-11-03)

* `[graph].rules` in a profile is refused at load when it names a rule that does not exist, as well as when it is not a list.
* A turn the graph is shown that he never typed reads "(from a turn he never typed)".
* `graph.store.load("")` returns nothing instead of reading the current directory.
* A failure while importing the `recall_node` tool, of any kind, now leaves her without that tool instead of stopping her starting.
* `docs/OFF-BY-DEFAULT.md` row 22 now lists the preconditions for arming each graph switch.

## 0.8.77 — The memory graph, built and measured, off (2026-11-03)

* A derived graph over her fact registry and day transcripts (`harness/skills/graph/`): facts and turns as nodes, four versioned edge rules (`explicit`, `sequence`, `day`, `minted_from`), published as whole generations under `var/memory/graph/`. It never writes the registry, the transcripts or the speech log.
* Three switches in `[graph]`, all off: `build` (rebuild in the background), `annotate` (recalled facts carry a graph id and a couple of neighbours) and `follow` (the `recall_node` tool follows a link). The arming condition for each is in `docs/OFF-BY-DEFAULT.md`.
* The graph never serves private-secret text: a live secret, and any turn that carries one, reads as the same withheld note whatever the question. `recall()` stays the only door that serves a secret. Known residual: a secret's value spelled out in words, in a turn the fact was not minted from, is not caught.
* `recall_node` is registered whatever the switches say, so shipping it costs one cold bounce; with `follow` off it answers "following is off".
* `tools/graph_replay.py` replays a question set offline against a copy of a store and reports hits and characters injected, baseline against graph.
* Measured 2026-11-03 on a copy of a live store (not a benefit claim): a build takes 0.4-1.0 s for 7,252 nodes; `minted_from` links only 67 of 2,339 facts; replay on three hand-written questions read baseline 0/3, graph 1/3, 446 to 639 characters injected.

## 0.8.76 — Off the record she speaks locally; your voice stops her reply (2026-10-29)

* Off the record with a remote voice (Grok) chosen, she now speaks with her local voice (LFM3-Audio) instead of going quiet; nothing goes to the remote voice, and nothing of the sentence is cached or logged (an engine error that quotes it is redacted; voxtral, which writes a temp file or logs the text, is held off the record). The Models voice row reads "off the record — speaking locally".
* Opening the mic (push-to-talk, or always-listening hearing you speak) stops her current reply: her voice and the generation stop, the partial reply is marked "interrupted — you started talking", the rest of it is never spoken, and your line is sent at once. A stopped reply is now marked "stopped".

## 0.8.75 — Docs and screenshots (2026-10-29)

* The README shows the desktop folders and the dock, the Models window with its taskbar strip, and the Voice window (Grok / LFM3-Audio / voxtral, push-to-talk ears), with three new screenshots.
* The Apps window's undo note now says Music and Games show on the desktop unless your saved icon list hides them (it said "unless you hid them yourself", which was not true for every saved list).

## 0.8.74 — Dock and folders: review fixes (2026-10-29)

* The dock no longer sits over a maximised window after a mouse click on it (only keyboard focus calls it back); a drag whose mouse release was lost no longer completes on the next click; Escape another control handled no longer closes a folder panel.
* The Apps window's "in the dock" is now a "remove from dock" button, and its undo note says Music and Games now show on the desktop.

## 0.8.73 — Desktop folders and the dock (2026-10-29)

* **Five folders on the desktop**: Her, Together, Look it up, Home and System; double-click opens a panel of its apps; drag apps in and out.
* **A dock, bottom centre**: six apps to start, one click opens (or brings back) an app, a dot under open ones, magnify and a mood-colour glow under the pointer; drag apps on, off and along it (1 to 8). It slides away while a window is maximised and comes back at the bottom edge.
* **The Apps window** adds to the dock, and offers once to undo the folders: "undo — put my icons back" restores the old icon positions exactly.

## 0.8.72 — Desktop folders groundwork (2026-10-29)

* **Music and Games show on a fresh browser**: they no longer start hidden (they are going into a Together folder). A saved hide still wins.
* **Groundwork**: every app has a folder and the dock has a default fill, with a one-time upgrade and its undo; folders and the dock render in the next steps.

## 0.8.71 — LFM3 final review: one voice, and the doors stay on this machine (2026-10-29)

* **One voice at a time, and not over him**: the Models voice Test plays through her one queue (the always-listening mic no longer hears it as his turn); push-to-talk holds her streaming reply until he sends; a hush no longer reads as a playback failure.
* **What he says is never lost**: a line said while she answers is appended to the box and sent when she finishes.
* **His audio never leaves the machine**: an LFM3 door URL naming another host is refused with the reason, never followed.
* **Honest rows**: a failed prewarm is an error, a voice Test that fell back fails, a degraded model is not "ready"; profiles without LFM3 default their local voice to voxtral.

## 0.8.70 — LFM3 on the CPU: she can hear, and speak without Grok (2026-10-29)

* **Ears**: a mic in Chat (push-to-talk) transcribed by LFM3-Audio on this machine; optional always-listening, off by default. His audio stays in memory.
* **Voice**: `voice.method` is `xai | lfm3 | voxtral`, every fallback keeps its reason, and the room is told who spoke and why Grok did not.
* **The silent-Grok root cause**: the room's player stayed stuck after any hush, so she was silent for the rest of the session. Fixed, and autoplay-blocked is now said out loud.
* **A Models window and a taskbar strip** of model lights, with a Test per job.
* **LFM3-1.7B** is an option for the librarian (LFM2.5-1.2B stays the default). All LFM3 models run on the CPU (llama.cpp b11963).

## 0.8.69 — Launch fixes (2026-10-27)

* **The Launch window works without its optional install**: Settings, Voice, Search and restart never need `tomlkit`; the Launch routes answer 503 with the install line. Restarts are written to the change log, setup names that would share a file are refused, and loading a setup changes only the values it sets — the model path keeps its separators and quoting.

## 0.8.68 — the Launch window (2026-10-27)

* **A Launch window in the room**: saved setups, her model and kernels as labelled controls, a full restart through `/v1/system` that refuses while she is mid-turn, and every reply stamped with the setup and configuration fingerprint that produced it. Settings is regrouped into six areas with search. Needs `tomlkit` (`pip install -e ".[launch]"`).

## 0.8.67 — Claude as a provider, and a consult tool (2026-10-21)

* **Claude can be the research and the web-search provider.** `[research].backend = "claude"` and
  `[search].backend = "claude"` send only the question to Claude's server-side web search, through one transport
  (`harness/skills/claude.py`). The key is a file, `var/secrets/claude.txt`; `ANTHROPIC_API_KEY` and
  `ANTHROPIC_BASE_URL` are never read. Optional install: `pip install -e ".[claude]"`. Both backends are live knobs.
* **A `consult` tool**: one self-contained hard question to Claude, off by default (`[consult].enabled`). It refuses
  off the record, during a roleplay scene or an intimate presence mode, and (optionally) in her own time; every call
  that reaches the wire leaves a receipt in `var/consult/`.
* **The Research app has a research / consult switch** for your own questions to Claude.
* **Off the record now holds manual research** too, and provider picks take effect on the next call.
* **Setup panel: a Claude section** (key present/absent, SDK installed, what is armed); the key is never returned.

## 0.8.65 — the prefill lane, off by default (2026-10-21)

* **`[decode].moe_pf_lane`** (default 0, off). During a batched prefill, missed experts evict only from the top N
  slots of the expert cache, so the rest (what decode had warmed) survives a long prompt. Output is unchanged.
  Measured at 256 slots on a 12 GB RTX 2060: a 4.2k-token prefill went from 5.96 s to 5.40 s, and the decode
  right after it from 34.3 to 26.8 ms/token.

## 0.8.64 — an eight-wide Q4 dequant, off by default (2026-10-20)

* **`[decode].dequant_h8`** (default 0, off). The prefill weight GEMMs dequantise eight weights per GPU
  thread instead of one. The arithmetic per weight is the same, so the output is bit-identical (`2`
  checks that bitwise). Measured on a 12 GB RTX 2060: a 4.2k-token prefill went from 6.4 s to 5.95 s.

## 0.8.63 — prefill attention as tensor-core GEMMs, off by default (2026-10-20)

* **`[decode].attn_prefill_gemm`** (default 0, off; rides `attn_tile > 0`). `1` computes prefill attention
  as two batched fp16 tensor-core GEMMs with an fp32 masked softmax between them, instead of one
  block per query and head. `2` runs it beside the tiled kernels and prints the worst relative difference.
* Measured on a 12 GB RTX 2060: a 4.2k-token prefill went from 13.8 s to 6.5 s, and a 9k-token prefill from
  40.7 s to 13.6 s. Q and P become fp16 operands, so greedy output can differ at near-tie words. That
  is why it ships off.

## 0.8.62 — the prefill copy overlap, off by default (2026-10-20)

* **`[decode].moe_overlap_prefill`** (default false, off; needs `moe_overlap`). The batched prefill
  copies its missed experts on a second stream while the experts before them compute, instead of
  copying and computing strictly in series. Same experts, same order, same kernels, so the output is
  unchanged.
* Measured on a 12 GB RTX 2060 (PCIe 3.0 x8): a 4.2k-token prefill went from 16.4 s to 14.0 s.

## 0.8.61 — split-K decode attention, off by default (2026-10-20)

* **`[decode].attn_split`** (default 0, off). With `attn_tile > 0`, `1` serves a split-K
  ("flash-decoding") decode attention kernel. It splits the work across KV heads and chunks of
  positions, reads each K/V row once for every query head that shares it, and runs the softmax
  in parallel. `2` runs it beside the tiled kernel and prints the worst relative difference: the
  tiled kernel still serves, so it is safe to try on a live stack.
* Measured on a 12 GB RTX 2060: decode attention gets cheaper as context grows (about 4 ms/token
  back at 4k context, 8 ms at 9k). The reduction order changes, so greedy output can differ at
  near-tie words. That is why it ships off.

## 0.8.60 — the episode cold tier, off by default (2026-10-19)

* **`[memory].eps_cold_dir`** (default `""`, off) and **`eps_cold_armed`** (default false). Set
  a cold root (a folder you create yourself), and the nightly pass lists which KV episodes the
  cold rule would move, with sizes. Arm it, and they move there. The thresholds are knobs:
  `eps_cold_after_days` (30), `eps_cold_min_free_gb` (20) and `eps_hot_warn_free_gb` (30).
* **The gateway's boot line says whether the tier is off, a dry run or armed**, whether the cold
  folder exists, and how much space both disks have; it warns when the episode disk is low.
* **`POST /v1/maintenance/eps_cold`** runs the pass by hand. It is a dry run unless asked
  otherwise. `GET` on the same path reports the state and moves nothing.

## 0.8.59 — the episode mover never deletes on a size match (2026-10-19)

* Before the episode mover removes a hot copy, the cold copy must hold the same files with the
  same sha256 each. A mismatch keeps both copies and is reported as a conflict.
* Recovery records only folders in the cold root that a memory row names; anything else there
  is left alone and reported as foreign.
* One episode that cannot be handled right now (a file held open) is skipped and reported;
  the rest of the pass goes on.

## 0.8.58 — the episode mover (2026-10-19)

* **`harness/maintenance/eps_cold.py`** moves KV episodes that the cold rule names to a cold
  root, through a crash-safe partial and an append-only move ledger. It refuses any move that
  would cross a free-space floor, it moves nothing unless the cold tier is armed, and it is held
  in anonymous mode. It is not wired to anything yet.
* The cold tier's settings (`eps_cold_armed`, `eps_cold_after_days`, `eps_cold_min_free_gb`,
  `eps_hot_warn_free_gb` under `[memory]`) are read now; none is set by default, so it stays off.

## 0.8.57 — the episode cold rule (2026-10-19)

* **`lifecycle.EPS_COLD_RULE`**, the written rule for which KV episodes may leave the hot disk:
  the row is tombstoned for more than 30 days, it is not core, and no live distillate names it.
  Nothing uses it yet.

## 0.8.56 — a moved-to-cold episode is still found (2026-10-19)

* **The episode readers learn a cold root.** When a row's episode is not where it was written
  and not under `[memory].eps_dir`, both the native engine's recall and the harness's reader
  look under the cold root (the setting arrives with the cold tier's knobs, later). They look only for an episode the
  move ledger `eps-moves.jsonl`, beside the registry, records. With no cold root nothing changes.
* **A Windows-written episode path resolves on Linux.**

## 0.8.55 — no machine paths in the episode-resolver prose; its gate runs where the daemon is not shipped (2026-10-19)

* The episode-root resolver's docstrings, its gate and the gate index described the move with one
  machine's drive paths. They now say "the old root" and "the configured root".
* G-EPDIR-MOVED omits its daemon leg, by name, in a tree that ships no daemon source, so it no
  longer crashes here.

## 0.8.54 — a moved episode store is still found; a missing episode is skipped and counted (2026-10-19)

* **Episodes are found after `eps_dir` moves.** A registry row keeps the absolute directory its
  episode was written to. When that directory no longer exists and one of the same name exists
  under `[memory].eps_dir`, the native engine's recall and the harness's episode reader both use
  that one. The registry is not rewritten.
* **An episode that exists nowhere is skipped, and counted.** The engine leaves it out of recall
  and logs `B3 EPISODE DIRS: N as written, M resolved under SP_EPS_DIR=..., K missing everywhere`
  once at boot. `verify_registry` reports `eps_moved` and `eps_missing`.

## 0.8.53 — a decode knob for the host-free layer's P2 (off; a GPU timer so far) (2026-10-19)

* **`[decode].hf_p2`** (`SP_G4_HF_P2`, default 0) is mapped for the optional native engine:
  0 off, 1 serve, 2 parity. In the engine's first P2 step neither mode is built yet. 1 or 2
  allocates P2's mapped block. 2 also times the decode MoE step on the GPU and prints the
  GPU's idle time per token every 256 tokens. Output is unchanged either way.
* **The engine allocates its grouped-expert decode scratch earlier**, in the first decode step
  instead of the middle of a layer. Same buffers and sizes; no output change.

## 0.8.52 — a failed daemon turn raises; the boot says FAILED, not HOT; commit headroom (2026-10-19)

* **`SPDaemonClient` raises `DaemonStreamError`** when the daemon reports an error inside the
  `/v1/chat` stream (it returned empty text before, as if the turn had worked).
* **The gateway records the load-time prefill's outcome** (`/health` -> `prewarm`), and
  `serve.py` prints `PREWARM FAILED` with the daemon's error and exits 3 instead of reporting the
  prefix hot.
* **`serve.py` prints Windows commit headroom** before it starts the daemon, and warns when it is
  short. A stack's VRAM and pinned memory are charged to commit, and running out makes CUDA fail
  "out of memory" with VRAM free.

## 0.8.51 — host-free layer P1 (an instrument), and a decode knob for it (2026-10-19)

* **`[decode].hf_p1`** (`SP_G4_HF_P1`, default 0) arms the host-free layer's P1 in the engine:
  a device top-8 speculation after each decode router, checked against the host's exact
  selection. It is measurement only and changes no output. Bench: 0 disagreements in 15,360
  decode layers, output identical on and off.
* **Commit, not VRAM:** on Windows, a stack that holds ~22 GB of system commit fails its first
  batched prefill (`cublasSgemm status=13`, then `out of memory`) when the commit limit is close,
  even with VRAM free. Size the pagefile so that RAM plus pagefile leaves room for the stack plus
  everything else you run.

## 0.8.50 — the optional native engine's hybrid MoE decode is mapped from the profile (2026-09-29)

* **`serve.py` maps the decode knobs of the optional native engine**
  ([kairos-engine](https://github.com/nihilistau/kairos-engine) 0.7.0):
  * `[kv] moe_cache_gb`;
  * `[decode] moe_grouped`, `moe_cpu`, `moe_cpu_threads`, `moe_admit_inflight`, `seg_graph`, `moe_bisect`;
  * `moe_evict_hl` (new: decayed-frequency expert eviction, 0 = LRU);
  * the trace and pinning knobs.

  Each is named in the `sp` profile at its off value, with the condition that would arm it.
* **What they buy, on that engine's reference card** (RTX 2060 12 GB, Gemma-4-26B-A4B, depth ~3.9k):
  * bench decode 17.5 -> 31.7 tok/s, output byte-identical at every step;
  * `llama.cpp -ncmoe 8` is now 1.21x ahead on decode rather than 2.37x;
  * `moe_evict_hl = 32` measured a further +10.6% and ships off.
* **Nothing changes for an LM Studio / llama-server setup.** Unmapped keys are ignored by
  construction, and these only reach a daemon that reads them.

## 0.8.49 — a gateway bounce keeps her undelivered lines (2026-09-27)

* **Stopping or bouncing the gateway no longer loses what she has queued.** Every `serve.py`
  stop path (`--gateway-only`, `--stop`, and the stop in front of a full boot) ends in a hard
  kill, which runs no exit handler, so the gateway's in-memory outbox died with it. The stop
  now asks the gateway to write its outbox first (`POST /v1/shutdown/flush`, loopback peers
  only, 5 s timeout, best-effort and logged either way), then kills it. The next boot restores
  the lines through the existing `reload_undelivered()` (warm rows only, 4 h), and the first
  tab to poll receives them, silent if they are more than a minute late.
* The new route calls `shutdown.bounce_flush()`, which quiesces before it flushes, so no new
  line is queued between the flush and the kill.
* A restored row whose `at` was an ISO string no longer raises out of `drain()`:
  `reload_undelivered()` now puts `at` back as an epoch number.
* **Gate:** G-BOUNCE-FLUSH (new, 39 checks, seven mutants red by name).

## 0.8.48 — her own time reaches the open tab, and keeps its chip after a refresh (2026-09-27)

* **Her own-time lines appear without a refresh.** An unprompted turn is queued under the
  session of whoever last spoke to her, and every room tab is its own session, so a tab that
  had closed kept her lines while the open tab polled an empty queue. `scheduler.drain()` now
  treats a session as a reader only while it polls (`ORPHAN_AFTER_S`, 30 s; the room polls
  every 4 s) and hands a queue with no reader to the tab that is still polling, merged in the
  order she spoke. A line rescued more than `LATE_S` (60 s) after she said it arrives silent
  (`speak: false`, `late: true`): shown, not voiced, so a night's backlog is not read out at
  once. A line under 30 s old stays with its own session even if that tab has not polled yet.
  The `default` queue keeps its old delivery.
* **A refresh keeps the own-time chip.** The room restored `unprompted` from each day row, and
  no writer set it, so every own-time line came back as an ordinary reply. Rows written by the
  unprompted epilogue now carry `unprompted`, `kind`, `why` and `oid`; the room restores the
  same chip the live line wore. `oid` is shared with the outbox message, and the room waits
  for the day restore before its first poll, so a rescued line it already shows is not added
  twice.
* **Gate:** G-OUTBOX-READER (new, 22 checks, four mutants red by name).

## 0.8.47 — the room redesign finished: Games, Wardrobe and Chat on the kit, the aliases deleted, zero colour literals (2026-09-27)

Stage 6 of the room redesign, and the last. No server code changed.

* **The room now:** one token file (`ui/src/kit/tokens.css`) and no colour literal anywhere
  else in `ui/src` except the backdrop canvas's five, pinned; one type scale and three
  self-hosted faces; one drawn icon family and one cursor set; one mood source
  (`room/moodTheme.js`, read through `useMood`); one set of kit parts that all 27 windows draw
  through.
* **Chat on the kit:** send is the window's one primary Button and stop its danger Button;
  attach and the voice toggle are named icon Buttons with drawn glyphs (`attach`, `speaker`,
  `speakerOff`, new in the kit's icon family) instead of emoji, the voice toggle carrying
  `aria-pressed` while speech plays (its pulse animation is gone); the composer is a kit
  TextArea with Enter-to-send and input history unchanged. The event chips (tool, look, state,
  looking-up, wear, recall, notice) and the unprompted-turn tag are kit Chips, one tone per
  kind; four tones were added to kit.css for them (`private`, `recall`, `wear`, `solo`), each
  measured >= 4.5:1 on its own tint. What Chat sends, polls and speaks is unchanged.
* **Games on the kit:** the games are Tabs; the chess board's 64 squares are buttons named by
  square and piece, so a keyboard can play, and its rows are equal (the squares were not
  square). "in check", a draw offer and a hand's winner are chips; a refused move is an err
  chip. Wordle tiles carry their mark in words as well as colour, and the near tile's letter is
  readable. The poker table's street is in the accent; "raise to" is named. Only the selected square
  carries `aria-pressed`.
* **Wardrobe on the kit:** its mood chip reads the room's mood (`useMood`) instead of the
  persona file's raw string; who chose the current look is a chip; a refused read is the kit's
  error state; every action is a kit button with one primary; the ask box, dismiss, edit,
  retire and every closet field are named. Hidden and retired closet rows dim by text role, not
  opacity. The undefined `--edge` and `--mono` variables are gone.
* **Everywhere:** time chips use `--text-2`/`--text-3` (they were `--idle`, below AA); one
  spelling of a relative age (`room/facts.js`), so 45–59 s reads "just now"; the minimise
  flight lands inside the taskbar strip when the button is scrolled out of view
  (`room/flight.js`); the top bar's landmark is named "top bar"; the kit's cursors win on the
  shut-down options, the off-the-record receipt and two disclosures; Stage's ladder and Story's
  retired lines dim by role; Body's history shows one state at a time (a failed or refused read
  is an error alone, a new window no longer shows the previous window's series); at phone width
  the desktop icons sit above the portrait, and the portrait's default box fits the desktop
  (at 375px it overflowed by 85px).
* **Fonts:** 18 woff2 files (483,800 B) → 7 (304,336 B): latin for all three faces, plus the
  Inter latin-ext/greek/cyrillic and Source Serif latin-ext subsets the stored text actually
  uses. Characters outside the kept subsets fall to the system font.
* **Probe mode:** a room tab opened at `/room/?probe=1` never polls the outbox (a destructive
  read), never speaks, and its Music window neither plays nor posts a position, so a UI check
  cannot take queued unprompted turns from the operator's own tab. `.chat` carries
  `data-probe="1"`. Other tabs behave as before.
* **Tokens and gates:** the 19 legacy aliases are deleted; new object-paint tokens for the game
  table and the drawn portrait (read only where they paint), and roles `--hair-rgb`,
  `--shade-rgb`, `--surface-0-rgb`, `--surface-1-rgb`, `--solo`, `--recall`, `--wear`,
  `--err-soft`, `--tile-ink`. The portrait was measured pixel-identical across 76 variants.
  G-ROOM-KIT gains leg 13 (Games, Wardrobe, the closet, the portrait, probe mode, Chat's parts,
  the portrait's default box, a 62-class retired scan): 417 checks. G-ROOM-TOKENS asserts zero
  colour literals (one pinned exemption) and adds legs for aliases and undefined variables,
  cursors, opacity-dimmed text (a ratchet at 12, each dim pinned by name), fonts, every glyph a
  window names, and no emoji in Chat: 68 checks. `chips`, `r-off`, `good`, `bad` and `warn` left G-ROOM-CSS's
  shared list, and the global `.chips`/`.r-off` rules are gone.
* **Known, not done:** the backdrop renderer keeps its own mood table (9 of the 19 moods in
  `tags.js`; two hues differ); 12 opacity dims remain; the outbox is still a destructive GET
  shared by every non-probe tab; the kit's Tabs name no tab panel; a failed poll replaces a
  panel's last good data with the error; the closet draws nothing when the catalog refuses;
  the Board's edit form writes into the polled array; at 375px the desktop icons' default
  layout overflows the desktop by one column; G-ROOM-BUNDLE compares against a fresh build, so
  export and CI checkouts must have LF line endings (a `core.autocrlf=true` checkout goes red).

## 0.8.46 — four dense windows on the kit: Body, Board, Ledger, Memory (2026-09-26)

Stage 5 of the room redesign. No server code changed.

* **Four windows on the kit:** Body, Board, Ledger and Memory draw kit Chips, Buttons,
  fields and `State`. Their sentences about the assistant, and every memory row, are
  unchanged.
  * **Body:** the history window is the kit's Tabs, so arrow keys and Home/End move it.
    The wearer's states are chips (on wrist ok). At phone width the sparkline gives way
    instead of widening the window. Loading history is the kit's loading state, whose
    spinner stops under reduced motion.
  * **Board:** retire is danger, "put it up" the one primary, an edit's save secondary.
    "retired (N)" reports `aria-pressed`. The category is a quiet chip. A done title uses
    `--text-3` (it used a colour below AA). A refused write is an err chip.
  * **Ledger:** the gates' health is chips (red err, green ok, stale warn), each red gate
    an err chip. The bar is a button, a pressed toggle and a count chip, not a `.chips`
    row. A row's head is a button with `aria-expanded`, so a keyboard opens it. Status
    classes are `lgr-s-*`.
  * **Memory:** whose rows is the kit's Tabs. The core and retired counts are chips (they
    were buttons with no handler). A row's text is a button with `aria-expanded`; the star
    is a pressed toggle named "core"; why and re-file report `aria-expanded`. Add is the
    one primary. Class marks are 11px. New role tokens: `--feeling`, `--self-narrative`.
* **Gates:** G-ROOM-KIT leg 12 (68 checks; 317 total) renders each view with fixtures, ends
  with a `.chips` census (only Games still draws one, so the global rule stays) and a scan
  for 48 retired classes. G-ROOM-CSS's grandfather table is empty. G-ROOM-TOKENS measures
  the new text roles on every surface, and the colour-literal ratchet fell from 186 to 147.
* **Known:** a refused history read in Body still shows the loading state indefinitely.

## 0.8.45 — eight more windows on the kit; the music chip no longer blanks the room (2026-09-26)

Stage 4 of the room redesign. No server code changed.

* **Eight windows on the kit:** Files, House, Decisions, Her own time, Music, Stage, Setup
  and Story draw kit Chips, Buttons, fields and `State`. Their sentences about the
  assistant are unchanged.
  * **Files:** a text file's row is a button, so a keyboard reaches it. Save is the one
    primary. The editor is named "the text of <path>". Notes are toned chips (saved and
    added ok, refusals err).
  * **House:** its three states are one chip (connected ok, unreachable err, not configured
    quiet). The foot names the Body window instead of a retired ♥ icon.
  * **Decisions:** the head row is a count chip and a toggle that shows it is pressed. An
    answer in flight is marked `aria-busy`.
  * **Her own time:** the filter is the kit's Tabs ("all N" plus one per kind). A second
    click no longer toggles back to all, and a kind with no rows has no tab. Kinds are dots
    in their own colour, not emoji. New role token: `--private-rgb`.
  * **Music:** the controls drop ⏸ ▶ ⏭ for words. Play/pause is the one primary. The track
    that is on wears a "now" chip, and tracks are keyboard-reachable rows.
  * **Stage:** the status row is chips. Stop is the kit's danger button, still drawn only
    while a scene is live.
  * **Setup:** its marks are chips, and "needs attention" is the kit's warn.
  * **Story:** the lanes are Tabs, and the window opens on the first lane. The lanes' note
    is always shown. A line opens by a button with `aria-expanded`. Retire is danger and
    still asks. The backup receipt is a chip.
* **Fix: the music title chip threw on the server's track object** and unmounted the room
  whenever music played with the Music window open. `musicLabel()` in `titleChips.jsx`
  reads an object, a string or a top-level title. Each title chip now also renders inside its
  own error boundary (`ChipBoundary` in `main.jsx`, which draws nothing on error), so a chip
  that throws can no longer take the room down.
* **The kit:** `Tabs` keeps exactly one selected tab when the selected id disappears (the
  clamped index drives `aria-selected`, the on class and the tab order), and
  `.ui-btn[aria-pressed="true"]` has a pressed style (the mood underline; a ghost also gets
  the secondary ground and hair). A pressed button with keyboard focus keeps its focus ring.
* **Fixes from the stage's review:** Her own time falls back to "all" (rows and tab) when the
  chosen kind's tab disappears. Music's track buttons are named "title · artist" and the
  playing one adds "now playing". The selected-row tint in Music and Files is .06, so
  `--text-3` on it clears 4.5:1.
* **Gates:** G-ROOM-KIT gains leg 11 (85 checks). Its retired scan covers 35 classes and
  `.chips` in the stage-4 windows (Games, Ledger and Memory still draw `.chips`; the rule
  stays until stages 5–6). The gate is 249/249. G-ROOM-CSS's grandfather table loses
  `dragging`. The G-ROOM-TOKENS colour ratchet goes from 222 to 186, and its contrast leg
  measures `--text-3` on every accent-tinted selected row.
* **Packaging:** `pyproject.toml` no longer claims Windows-only. The launcher is portable
  and the sp engine is not (`docs/BACKENDS.md`, G-BACKEND-SEAM §10), and the POSIX
  classifier is added. The Apps window's blurb says desktop, not dock.

## 0.8.44 — the room gets a top bar; minimise flies to its button; seven apps on the kit (2026-09-26)

Stage 3 of the room redesign.

* **A top bar** (`ui/src/room/TopBar.jsx`, 34px, `--top-h`) in three groups: the
  assistant's mood pill (her word and a breathing orb, "· thinking" while she generates)
  and voice word (with a presence note that fades after 14 s) on the left; her day in the centre ("you spoke …", whether her day has
  closed, the ambient eye's next look), from one owner of those words,
  `ui/src/room/facts.js`; the machine on the right (the launch profile, uptime, the stack
  light, the next backup). The taskbar keeps the controls: the start mark, the windows,
  the task chips, off the record, Shut down and the clock, which now shows the date.
* **Shedding by width:** glances leave in a fixed order from 1536px down to 480px (the day
  group at 1100, the backup, the voice word and the wordmark at 1024, uptime and the
  profile at 820, the stack light's word at 620); the mood pill, the stack light, off the
  record, Shut down and a scene's exit are never hidden. Measured from 1600 to 375px:
  neither bar overflows. At 620px and below every window fills the desktop.
* **Uptime:** `/v1/room/pulse` carries `stack: {started_at, up_s}` for the gateway
  process (a gateway bounce resets it); the backend exposes no model-server start time, so
  none is shown.
* **Restart moved into the stack light:** clicking the light opens the gateway bounce and
  the full restart, with the same labels; the full restart still asks first. Escape or an
  outside click closes it. It is a disclosure (`aria-expanded`/`aria-controls` only when
  it can open, the panel a named group): Escape and a finished action return focus to the
  light, and the confirmation focuses "no".
* **Minimise flies** to the window's taskbar button and restore flies back (200ms, from
  the window's centre to the button's; restore has its own ease-out keyframe); off under
  `prefers-reduced-motion`, which minimises at once with no transform. `windowManager.js`
  gains `MIN_MS`, a `minimizing` state and `restoredAt`; maximising mid-flight cancels the
  minimise, and a window in flight is not the focused one.
* **The portrait and the desktop icons** clamp to the desktop's own box (below the top
  bar, above the taskbar), so neither can be dragged out of reach.
* **Seven windows on the kit:** Apps (its note says the list decides the desktop icons;
  checkboxes are named), Librarians and Room (their states are toned kit Chips — the old
  `good`/`warn` classes were never styled), Senses, Presence (mode buttons are kit Buttons
  with `aria-pressed`), Journal, and Tools (filters are the kit's Tabs; a second click no
  longer toggles back to "all"; tier and arming knob are chips). The kit's `Chip` gains
  `wrap` for sentence-length state lines, and `Tabs` a `label` and a sideways-scrolling
  strip.
* New role tokens `--top-h`, `--bar-bg`, `--bar-shade`, `--hover-tint`; the raw-colour
  baseline fell 230 to 222.
* **Gates:** G-ROOM-KIT 155 checks (top bar, minimise, and the seven windows rendered with
  fixtures); G-PANELS-SERVE covers the pulse's `stack`; G-SYSTEM-RESTART reads the stack
  light with comments blanked.
* **Fixed before release:** the top bar's presence note never faded while the pulse ran;
  restore started slowly (the minimise keyframe reversed); at phone width windows opened at
  their full width and ran off screen.

## 0.8.43 — the shared renderers draw through the kit (2026-09-26)

Stage 2 of the room redesign: the four modules that draw most of the room's small parts
(`apps/panel.jsx`, `apps/titleChips.jsx`, `apps/knobs.jsx`, `apps/looks.jsx`) now render
kit parts, and the windows built on them changed with them.

* **One loading and error state.** Every panel's `Body` draws the kit `State`: a loading
  spinner with `role="status"`, and an error with `role="alert"` that quotes what failed.
  Status rows are the kit `KV`; the `good`/`bad` tones Setup passes are now styled.
* **One chip.** The window title chips and the taskbar's looked-up, in-scene and
  off-the-record chips are kit `Chip`s (on = ok, off = neutral, busy = accent with a pulsing
  dot; a new `live` state is accent with a still dot, for states that last — a scene, a
  reading, a wait — so nothing pulses indefinitely). The `tc-` classes are removed, and the
  CSS gate's last family exception with them.
  The taskbar's profile label is a kit chip under the shell's own `tb-prof` class.
* **The look ledgers:** the user's rows use a new `warm` tone, the assistant's the mood
  tone. Settings uses kit fields, selects, chips and a button; native checkboxes take the
  accent colour at 16px.
* **Fixes:** the live mood store no longer clears its "thinking" flag when a mood arrives
  mid-turn — only the end of the chat stream clears it; event chips in chat (`.act`) are
  monospace, as the spec asked (the rule had been written for a class nothing rendered);
  the speak button's pulse is off under reduced motion.
* **Gates:** new G-ROOM-KIT bundles the real components with esbuild and renders them with
  react-dom/server under node, asserting on the markup; its last leg fails if a retired class
  is drawn or styled again. G-ROOM-TOKENS covers the thinking lifecycle and the monospace
  event chips; its raw-colour baseline fell 272 to 230.
* **Taskbar at every width:** it sheds status glances, never controls — the looked-up
  query at 1440px and below (it stays in the tooltip), the presence note and the Console
  link at 1200, a finished look at 1000 (one in progress always shows), and at 820 the
  profile chip, window titles, wordmark and gateway label. The off-the-record switch,
  Shut down and a scene's exit are never hidden; measured from 1600 down to 375px, the bar
  fits with no overlap.
* **Accessibility:** Settings controls and the search box have accessible names; a
  clickable chip shows a focus ring.
* **Gates:** G-ROOM-KIT runs in the `room` CI job; its scratch lives under
  `ui/node_modules/.cache/`, and G-KAIROS-SCRUB skips `_g_*` scratch and files removed
  mid-scan.

## 0.8.42 — the room's tint follows the mood; fixes from the review of the redesign's first stages (2026-09-26)

* **The backdrop tint follows the mood.** `.room::after` read a variable only a descendant
  set, so it always fell back to hue 200; it reads the live `--mood-h` now and lives in
  `ui/src/room/shell.css`.
* **Taskbar at phone width:** the window list scrolls sideways and keeps the focused
  window's button in view, so a minimised window is always reachable. The focused button
  carries `aria-current`; the mood pill and the gateway light have accessible names.
* **Windows:** the `dragging` class clears on mouseup (it was read from a ref). Idle
  title-bar lights meet 3:1 against their bar (`--lt-idle` on `--bar-idle`); a minimised
  window's taskbar title uses `--text-3` instead of opacity.
* **Kit:** `Tabs` moves focus with the selection and handles Home/End, with a visible focus
  ring; a clickable `Row` no longer nests its trail buttons inside a button. `kit.css`
  reads role tokens (`--on-accent`, `--accent-hover`, and the new `--err-rgb`/`--warn-rgb`)
  instead of repeating their values; the error chip's tint is lighter so its text clears
  4.5:1 on every surface. Reduced motion also stops the backdrop pulse and two transitions.
* **Gates:** G-ROOM-TOKENS checks ink-on-fill, status colours on every surface, idle lights,
  and each chip tone's text on its own composited tint; its ratchet and triple legs fail when
  they count nothing; the raw-colour baseline fell 291 to 272. G-ROOM-CSS fails a `.ui-*`
  rule written in any stylesheet outside `kit/kit.css`.

## 0.8.41 — the room's shell, redrawn (2026-09-26)

Stage 1 of the room redesign: the shell's chrome (desktop, windows, taskbar, portrait) moved
out of `room.css` into `ui/src/room/shell.css` and was rebuilt on the stage-0 kit.

* **Drawn icons replace emoji** in the app registry, desk tiles, window bars, taskbar and the
  Apps launcher; every registry `icon:` names a glyph in `kit/icons.jsx`. Window titles are
  sentence case.
* **Focus is visible.** The top non-minimised window gets `win-focus` (tinted by the mood
  hue); the others dim. The three title-bar lights have accessible names and show their
  glyphs on hover, inked by tokens rather than inline hex.
* **The taskbar lists every open window**, not only minimised ones; clicking the focused
  window's button minimises it. A mood pill (orb plus word) sits in the row, and so does the
  clock, which was absolutely positioned outside it. The right-hand group was taller than the
  46px bar (63px) and now fits (28px). At narrow widths labels are shed before buttons.
* **Chat text by role:** user lines in the UI face, assistant lines in the serif, event lines
  in mono. A leftover `padding-left: 250px` on `.chat` had narrowed the composer inside the
  chat window to 122px; it is removed.
* New role tokens `--accent-hover`, `--on-accent`, `--on-err`, `--ok-rgb`, `--an-rgb`,
  `--lt-ink-max/min/close`. The raw-colour ratchet in G-ROOM-TOKENS fell from 308 to 291, and
  the gate gained its icon leg: every icon a real glyph, no emoji, sentence-case titles.

## 0.8.40 — the room gets a design system, and fifty rules that never applied now do (2026-09-26)

Three changes to the room shipped since 0.8.39; this line names all of them.

**The dock is gone; the icons are loose and the canvas is a window.** The apps sit on the
desktop as free icons (double-click opens, drag places, the position persists per browser).
The brand, off-the-record and shut down moved to the taskbar rather than becoming icons. The
window manager gained maximise (the green light and a double-click on the bar), chat and the
room's view open as ordinary windows, and her live mood reaches the room through a small
module store instead of a prop that only worked while chat was the page.

**The chat window lay over its own title bar.** `.chat` was `position: absolute; inset: 0`,
written when chat was the whole page; inside a window it covered the bar, so it could not be
dragged and none of its lights worked. It flows inside the window body now.

**The room gets a design system (redesign stage 0).** `ui/src/kit/tokens.css` is the only
place a colour is written; every older variable is an alias onto a role. `--es-rgb` was
`6 182 212` and was used fifty times as `rgba(var(--es-rgb), .16)` — mixed comma and space
syntax, invalid at computed-value time, so all fifty declarations were discarded and every
window border drew `currentColor` grey. It is a comma triple now, and the borders and tints
apply as written. Also visible: a lighter cyan accent throughout, a taskbar 6px shorter,
self-hosted fonts (Inter for the room, JetBrains Mono for machine text, Source Serif 4 for her
words; only the subsets a page uses are fetched), twelve themed cursors with system
fallbacks, and her mood decided in one module (`room/moodTheme.js`) with one reader of the
live value. New gate G-ROOM-TOKENS: text contrast at least 4.5:1 on every surface, the mood
precedence driven under node, a raw-colour ratchet that may only fall, and every
`rgba(var(--x), a)` resolving to a comma triple.

## 0.8.39 — her own time comes unstuck, and a dead feed gets said out loud (2026-09-15)

Five behaviour changes shipped between 0.8.38 and this line without the number moving. That
is the fourth time that has happened here, so this entry names all of them rather than only
the new ones.

**Her own time was stuck on one act for five hours.** The solo rotation cursor `solo_n`
advanced in `note_spoke`, so it only turned on a turn she actually SPOKE — and a turn that
was generated and then dropped left the cursor where it was, re-proposing the same act
forever. It advances on the ATTEMPT now (`_spend_attempt`), which is the same rule the rest
of the scheduler's clocks already follow: a generation that was spent is spent whether or not
anyone heard it. Confirmed live afterwards — seven consecutive solos, seven spoken, rotation
0 → 1 → 2 → 3 → 4.

**She narrated the tool instead of calling it.** Three causes, all fixed: the self-repeat ban
could not see a REFUSAL, so a refused line was eligible to be said again immediately; a tool
that ERRORED left no trace in the ledger, so the next turn had no idea the last one had
failed; and `run_python` rejected the one-liner shape she actually writes (`import x; x.go()`)
on a syntax error rather than re-parsing it.

**She was calling `print`.** A ```tool_code``` fence naming no known tool was reported to her
as an unknown-tool error — but the contents parse as Python, because that is what they are.
A fence that names no tool and parses as Python is now RUN as `run_python`, which is what she
meant every time.

**A feed that stopped now gets said, to the operator, once.** `heart_rate` stopped on
2026-09-01 and the watch entirely on 2026-09-04, and it surfaced fourteen days later — with
nothing broken. Stale readings never reach her (that rule is right and is unchanged), so a
dead watch and a quiet afternoon looked identical from outside: both are silence. The rule
had been enforced for exactly one audience. `harness/telemetry/liveness.py` answers the other
question — not "what is his body doing" but "is the instrument on" — and `serve.py` prints it
at boot, and prints **nothing** when the feeds are current. The whole-store threshold is
measured rather than picked: normal gaps between rows top out near 1.7 h and every real
outage is 9.2 h or longer, so six hours sits in the empty space between them. In hours and
not days, because the outage that prompted this was 30 h across a midnight, which a
day-granularity check calls "1 day" and ignores. New gate `G-TELEMETRY-LIVENESS`, 16/16,
three mutants.

**The build pointed at a directory a clone does not have.** `build-core-cpu.bat` and
`build-wirecuda.bat` both spelled the math core `..\core`, which exists only in the source
tree; in a clone it arrives as the submodule `lib/shannon-prime-system`. All three build
scripts said so in their own comments and one of them enforced it, which is this repo's §0
exactly. `scripts/env/resolve-core.bat` is the single answer now — it resolves the name that
is correct in both layouts, and when neither exists it names **both** places it looked, because
"cannot find ..\core" is unreadable to the one person who needs it, someone who never had a
`..\core`.

## 0.8.38 — the engine's owed benchmark is discharged, and the instrument ships (2026-09-12)

The pinned workload this README called *owed* has been run: one prompt, one sitting, every
kernel armed, `llama.cpp -ncmoe 8` on the same row. The engine's combined kernel win is
**2.12×**, not the ~2.7× that stitching two traces implied — and the gap moved: prefill is now
**1.16× faster** than `llama.cpp` and decode **2.37× slower**, depth-matched.

`tools/bench_ab.py` and `tools/bench_split.py` are the harness that produced it. They default
to the public `sp` profile so they run in a clone. A published measurement whose instrument is
private is a claim, not a result.

## 0.8.37 — the engine knobs are visible, and the door says which kernels ran (2026-09-12)

`attn_v2`, `gemm_f16` and `attn_tile` were **absent** from `profiles/sp.toml`, not zero.
`serve.py` strips every unmapped `SP_*`, so they could not be set from your shell either: the
kernels the engine README publishes a measured table for could not be armed from this profile
at all, and its numbers were unreproducible by anyone following Quick Start. Benchmarking that
boot against llama.cpp measured the *older* kernels.

They are named now, still `0`, each carrying its arming condition — set the knob to `2` first,
which runs both paths and serves the **old** one while reporting the numerical difference on
your own weights. `nan_probe` joins them: a NaN-bisection tool worth finding the day a residual
goes non-finite. `serve.py` prints a line at boot whenever any of them is `0`.

The performance table in the README is dated and scoped: it is the **memory-tiering** work of
2026-09-08/09-10. The **kernel** work of 09-11/09-12 lives in the engine README and is a
different experiment on the same card. They are not one scoreboard.

## 0.8.36 — the scrub learns a shape, and finds five things it did not know (2026-09-12)

The export scrub knew two kinds of thing: a list of literal tokens, and a list of hashed ones.
Both answer *is THIS token here*, so between them they knew exactly the leaks somebody had
already found and written down.

`patterns` in the export manifest is a rule instead: `[regex, why]`, and a drive-letter
absolute path is one line that covers every path not yet invented. On its first run against
this tree it caught five classes of machine-specific path that no list knew about — a model
directory in a provenance field, a WSL install location in the Home Assistant instructions,
and the Android NDK root across seven engine build scripts. All are placeholders in this
publication now.

`pattern_allow` and `pattern_skip` sit beside it and are part of the design, not an escape
hatch: `C:\Program Files` is a vendor's default install root and telling you where to install
something is documentation, while a fake drive path is a string a gate feeds its own path
handling to prove the handling works. Refusing either would mean deleting the evidence to
satisfy the scanner. Each exemption is written down with its reason.

**If you are reading the git history of this repository, it was rewritten on 2026-09-12** to
remove machine-absolute paths from old commits. The published tree at every tag is unchanged;
only the bytes inside historical blobs differ.

## 0.8.35 — `gemm_f16` reaches the door (2026-09-12)

`serve.py` maps `SP_G4_GEMM_F16` from `[decode].gemm_f16`, default 0.

Another **upstream CUDA engine** selector that does nothing against an OpenAI-compatible
endpoint, mapped for the same reason as the last two: a knob reachable only by raw `getenv`
cannot be armed through the door, cannot be tested through it, and is invisible to every gate
that reads the mapping.

Upstream it is armed, and on a receipt: Turing sm_75 has tensor cores for fp16 and none for
fp32, so that engine's weight GEMM was running on the fp32 pipes while the tensor cores idled.
Dequantising Q4 to `__half` and calling `cublasGemmEx` with an fp32 accumulator gave ~1.26× on
a 3,750-token prefill with byte-identical output text.

## 0.8.34 — one more engine knob reaches the door (2026-09-12)

`serve.py` maps `SP_KV_PREFILL_DP4A` from `[decode].prefill_dp4a`, default false.

Like `attn_v2` in the previous cut, it selects a path in the **upstream CUDA engine** and does
nothing against an OpenAI-compatible endpoint. It is mapped anyway because the alternative is
what it was before: reachable only by raw `getenv`, so `serve.py`'s strip made it impossible to
arm *through the door*, impossible to test through the door, and invisible to every gate that
reads the mapping. G-ONEDOOR's rule — an unmapped knob does not exist — is exactly for this.

Upstream it stays off on a measurement rather than on caution: the fused Q4 path it selects is
~18% slower than dequantise + `cublasSgemm` on that hardware, and it quantises activations to
int8, which changes generated text at temperature 0.

## 0.8.33 — the one-door banner now proves what went through it (2026-09-12)

`serve.py` strips every inherited `SP_*` so the profile is the authority, and `SP_PASSTHROUGH`
is the documented way to keep one deliberately. It announced each requested name as
*"PASSTHROUGH (deliberate, **unmapped**, NOT from the profile)"* — **without checking whether
it was unmapped.**

The profile mapping runs *after* the passthrough loop and writes the same keys, so asking to
pass through a name the profile also maps announced success and then silently handed the
process the profile's value instead. Upstream this cost a whole diagnosis: `SP_MOE_TIMING=1`
was announced at three consecutive boots and arrived at the engine as `SP_MOE_TIMING=0`, so an
instrument read as armed and was dark, and the stale numbers still sitting in an append-only
log got quoted as fresh measurements.

The banner states the **request** now, and the receipt prints at the end of `build_env`, where
the answer is actually known:

    [serve] PASSTHROUGH held: SP_FOO='1' (unmapped by the profile)
    [serve] !! PASSTHROUGH OVERRIDDEN: SP_BAR='1' was requested and the profile mapped
            SP_BAR='0' — THE PROFILE WON. That name is not unmapped; set it in the
            profile instead.

If you have ever set `SP_PASSTHROUGH` for a knob the profile also owns, this is why it did
nothing. G-ONEDOOR 28/28.

Also in this cut: `serve.py` maps `SP_G4_ATTN_V2` from `[decode].attn_v2`. That knob selects a
prefill/decode attention kernel in the **upstream CUDA engine** and does nothing against an
OpenAI-compatible endpoint — it is here because a knob the source repo maps must be mapped in
the same one door, not because this tree can use it.

## 0.8.32 — the `exit=-11` in CI was a daemon thread nobody ever asked to stop (2026-09-11)

**If you have been seeing `exit=-11` from the offline suite, this is it, and it was never
your clone.** Since 0.8.26 these notes have carried an open question: a gate dying with
SIGSEGV, a different one each time, always after it printed a clean verdict, with
`PYTHONFAULTHANDLER=1` printing nothing. Timing and contention were both tried and both
returned clean negatives — the suite ran at `-j 1`, nothing else running, and a gate
segfaulted anyway.

### The mechanism

`PYTHONFAULTHANDLER` printing nothing was the clue rather than a dead end: faulthandler is
torn down during **interpreter finalization**, so a fault past that point has nobody left to
report it. Combined with "after the verdict" and "a different gate each time", that points at
shutdown rather than at any gate. An `atexit` probe over the suite — atexit runs *before*
daemon threads are killed, so it is the last moment the thread list means anything:

    gates that HAVE crashed        4 of 4 leave `sp-mint` alive at exit
    gates that have never crashed  4 of 5 leave no thread at all

`_mint_drain` has always had a `None` sentinel that makes it return, and **nothing ever sent
one**. So every process that minted an episode exited with that daemon thread still running,
and CPython killed it wherever it happened to be — which can be inside `urlopen`, or inside
`_save_all` **holding the registry lock, mid-write to the fact store.** The atomic
tmp+replace is what stood between that and a damaged registry. The crashing population is
"anything that writes memory"; which one dies is luck.

### The fix

`memory.mint_shutdown()` is registered with `atexit` the first time a worker starts — not at
import, so a process that never mints carries no hook. It sets a stop flag, sends the
sentinel, and joins with a bound.

The flag is read **before each item** rather than only as a sentinel, because `put(None)`
lands at the *back* of the queue: a shutdown behind a backlog previously had to mint every
pending episode before it could see the sentinel. Queued work is now abandoned deliberately —
those rows stay `unminted`, which `verify_registry()` already counts and prints, and a
recorded backlog is strictly better than being killed mid-write.

**What it does not fix, plainly:** a capture already inside `urlopen(timeout=120)` cannot be
interrupted from another thread, and hanging shutdown for two minutes to close that window
would be the worse bug. The contract is a bounded join and a loud line naming the backlog, so
if a crash ever follows again, that line says where it was.

**The honest limit:** a segfault in finalization is not something a test can assert. The
correlation is 4/4 and the mechanism is textbook, but the proof can only be CI going quiet —
and it did. **Four consecutive runs after the fix, 8 of 8 `bare` jobs green**, against the run
immediately before, where 2 of 2 `bare` jobs died with `exit=-11` on two different gates.
Every previous round had produced at least one. An intermittent fault can always be hiding at
a lower rate, but this is the first time the suite has been green end to end on that runner.

`G-MINT-SHUTDOWN` (17/17) grades the property that makes it impossible — a process that
minted reaches finalization with no worker alive — driven in a subprocess, because no run can
observe its own exit. Three mutants, each red by name.

Also noted: `mint_drain_blocking` is documented "gates and shutdown only" and has no callers
anywhere in the tree.

## 0.8.31 — the day boundary is its own module, and the README answers "will it run?" (2026-09-11)

### `harness/server/day.py`

Stage 4 of the app.py split. **Nineteen functions, 947 lines, byte-identical**, out of
`app.py` (5,263 → 4,284 lines) and into a module named after what they do. It is one seam: a
turn is appended to the day record, the record is read back as history by eight selectors,
and at the boundary it is consolidated and seeded into the next day.

Stage 3 had left `turn.py`'s `_settle_turn` reaching back into the gateway for
`_append_day_turn` and said so in writing rather than hiding it. That shim now points at the
module that owns the record.

If you have subclassed or imported these out of `harness.server.app`, **nothing breaks** —
app.py re-exports all nineteen, and `G-TURN-EPILOGUE` §10 asserts `app.X is day.X` so a
re-export cannot drift into a second copy.

**Worth knowing if you write gates against this tree:** four of ours went red, all one
class — a `monkeypatch` on `app.X` no longer reaching a call site that resolves `day.X`. The
patch still *succeeds*; it just reaches nobody. If you patch gateway internals in your own
tests, patch the module the call site lives in.

A fifth red was more interesting and is a general warning about source-scraping assertions.
One check took **the first** `def _append_day_turn(` in the concatenated package text — which,
once `turn.py` grew a `def _append_day_turn(*a, **k)` forwarder, could be the *shim*. It
would have gone on passing while grading the wrong function. Another sliced a text window
from one `def` to the next and swallowed the new re-export block, reading an **assignment as
a call**. Both ask `_src.body()` of the resolved object now. Assert over objects, not over
text windows whose neighbours can move.

### The README says what hardware this was measured on

New sections, because "can I run this?" and "how is this different?" were both fair questions
the front page did not answer:

- **Will it run on my card** — the reference machine is one **RTX 2060, 12 GB**, with the
  measured prefill/decode table (8 ms/tok prefill, 23.8 tok/s decode, 25.5 s cold prefill,
  ~1.0 s warm) and the MoE arithmetic that makes it possible: ~4B active of 26B, ~10.6 GB
  streaming from host. Stated as **sp-daemon numbers, not a promise about your endpoint** —
  throughput on LM Studio or `llama-server` is that server's business.
- **Where this sits, and what it is not** — a stance-by-stance comparison against chat
  front-ends and agent/memory frameworks (what memory *is*, what forgetting *means*, who said
  it, speaking first, what proves it), each with the cost of that stance. Plus what Kairos is
  explicitly not: a model server, a document-RAG framework, or multi-user.
- The optional Rust + CUDA engine is now **linked from the front page**
  ([`kairos-engine`](https://github.com/nihilistau/kairos-engine)) rather than only from
  `docs/BACKENDS.md`.

Also: the pre-flight block said "those four are OFFLINE" above a list of five.

## 0.8.30 — `coverage: 1.0` does not mean "findable" (2026-09-11)

Two changes to `harness/skills/semindex.py`. The second is the one to read.

### Appending a vector no longer re-reads the whole index

`load_cached()` was memoized on `(path, models, mtime_ns, size)`, and `mint()` appends a row
every time the agent remembers anything — so **every write invalidated the memo**, and the
next recall re-parsed the entire file to learn about one new line. On the store this was
developed against that is **264 ms for a 21.4 MB / 3,183-row index**, on a cost that grows
with the store and a store that only ever grows.

The index is append-only, which is what makes the shortcut sound. When the path and the
model set are unchanged, the file has grown, and the bytes ending the region already parsed
are still byte-identical, then only the tail is new — `load()` is a left-to-right fold, so
folding prefix-then-suffix gives the same index. Both paths share `_fold`, so the
model-precedence rule cannot drift between them. Anything else — a shrunken file, a changed
prefix, a different path or model set, a cold process — falls back to a full load.

**Cold 303.8 ms, one appended row 8.3 ms, unchanged 0.2 ms.** If you run a large index, this
is the change you will feel.

It also closed a pre-existing hole the old docstring had already worried about: two
consecutive writes can measure as **the same `st_mtime_ns` (delta 0 ns, observed)**, so a
same-size rewrite inside one tick was invisible and size in the key did not help — size was
what did not change. The tail anchor is verified on the cache-hit path now, which costs one
512-byte read and catches any whole-file rewrite.

Compaction was considered and declined: best-row-per-key measured **21.4 MB → 15.9 MB, 26%**,
because the rows it keeps are the biggest, and it would drop vectors from a space the local
backend can no longer regenerate. The re-parse was the real cost and this removes it without
dropping a row.

### `coverage()` now names the SPACE, because the space is the capability

The recall seam compares **same space only** — `query_embed()` returns its model tag
precisely so it can, since a cosine between two embedding spaces is noise with a confidence
interval. `coverage()` answered *"has a vector at all"*, which is a different question: a
fact indexed in `hash256-v1` while queries land in `aux-1024-v1` **cannot be matched by
meaning at all.** It is reachable by the lexical floor and nothing else — 0.12 recall@1
against 0.72 on the corpus that set the thresholds.

On the store this was developed against: 1,057 live facts, coverage **1.0**, and twenty of
them in the wrong space. Twenty facts semantically invisible, under a report that said
everything was fine.

`coverage()` returns `by_space`, `query_space` and `unmatchable` alongside the old fields,
and `verify_registry()` — which the memory panel prints verbatim — names the count, the
spaces, and `backfill_aux()` as the remedy. It says nothing when nothing is unfindable.

**This matters more in Kairos than upstream**, because with a CPU sidecar armed the aux space
is typically the only complete document space you have: anything minted while the sidecar was
down sits in the hash floor and stays there silently. Check it with
`verify_registry()`; fix it with `semindex.backfill_aux()`, which appends and destroys
nothing.

`query_space` is the **armed** space (`aux_enabled()`, no I/O), not a promise about the next
query — if the sidecar is down, `query_embed()` drops to the hash floor and the number
inverts. That is the standing configuration, which is what a coverage report is for; the
live answer costs a round-trip and does not belong on a 15-second poll.

`_registry_health()`'s cache also gained the semindex's stamp. It memoized on the registry's
stat alone while now reporting a number computed from a different file, so a backfill — which
writes the index and never the registry — would have been invisible to the panel until the
next time anything was remembered.

### And the gate ships

`G-SEM-INCREMENTAL` (15/15) is new and **now included in the export**. It was being dropped
by an exclusion glob, `harness_tests/g_sem_*.py`, that reads "the SEM scoreboard over a
private corpus" — true of the thirteen gates that existed when it was written, and not a
property of the name. Kairos ships `semindex.py`, so a semindex gate that needs no corpus
grades code this tree actually runs. The thirteen are named individually now.

## 0.8.29 — the sweep no longer loses a crashing gate's output (2026-09-11)

`tools/sweep.py` runs each gate with `-u`. Captured stdout is block-buffered, so a gate
killed by a signal lost everything it printed and the report showed only the logging lines
that happen to go to stderr — no verdict, no location, and no way to tell whether the gate
had finished its work and died on the way out or fallen over in the middle. Those are
different bugs and the tool could not distinguish them.

Context, for anyone seeing an `exit=-11` in their own CI: `PYTHONFAULTHANDLER=1` printed
nothing here, which is itself a clue — faulthandler is torn down during interpreter
finalization, so a fault after that point prints no stack. What the surviving output does
show is that the crashing gates all stop on the same line, immediately after the turn
epilogue, and that every failure has been in the bare-install job and none in the full one.

The `-j` comment added in 0.8.26 has also been rewritten: it argued a contention theory that
the serial run disproved, and it guessed at the runner's core count (it is four). The change
itself stands — parallelism should come from the machine — but the reasoning it shipped with
did not.

## 0.8.28 — the serial experiment ended, and CI dumps a stack now (2026-09-11)

`-j 1` was an experiment and it returned a clean negative: serial, with nothing else
running, still segfaulted (`g_pk2_sse_v2_offline`, `exit=-11`, 83 s). Contention is not the
cause, so `-j` is back to the derived default and the suite is fast again. The diagnostic
echo also settled a number worth knowing: a hosted runner reports **`cpu_count = 4`**.

`PYTHONFAULTHANDLER=1` is now set on the `offline` job, so an interpreter-level crash prints
a Python stack instead of only a signal number. It costs nothing when nothing crashes, and
it is set at job level because the crash has already moved between gates.

**If you run this suite in CI and see a gate die with `exit=-11`, that env var is how you
find out where.** The remaining evidence here points at a code path taken only when an
optional extra is absent: every failure so far has been in the bare-install job and none in
the full one.

## 0.8.27 — CI runs the sweep serially, as a diagnostic (2026-09-11)

The `offline` jobs now run `tools/sweep.py -j 1` and print `os.cpu_count()` first. **This is
a deliberate experiment, not a settled setting**, and the suite will be slower while it runs
(2.2× here, for the same verdict).

Why: one job per run has been failing with a different gate each time — twice with a
SIGSEGV — while every one of those gates passes alone. Capping `-j` at
`min(6, cpu_count())` did not stop it, and that change was made without ever seeing what
`-j` resolved to on a runner. Serial removes parallelism entirely: several green runs say
contention and we pick a number; a red run says look elsewhere.

If you fork this and want the speed back, `-j` still takes whatever you give it.

## 0.8.26 — the sweep ran six gates on two cores (2026-09-11)

`tools/sweep.py` took `-j` as a flat **6** on every machine. A GitHub-hosted runner has
**two vCPUs**, so CI was running six gate subprocesses on two cores — and the sweep there
went red on a *different* gate on each of two consecutive attempts of the same job, once
with `exit=-11` (SIGSEGV), while 143 of 144 passed each time and every one of those gates
passes alone.

`-j` now defaults to `min(6, os.cpu_count())`. Capped rather than uncapped because several
gates drive real HTTP servers and temp stores; `-j` still overrides.

If you run this suite in CI, or on anything smaller than a workstation, this is the release
that stops it flaking under its own parallelism.

**Stated as a hypothesis:** both gates pass alone and neither was changed, so contention is
the best explanation — but only several green runs prove it.

## 0.8.25 — the last CI red was the host's uptime (2026-09-11)

`g_room_veto` was red in every CI job and green on a developer box, which is the shape of a
gate measuring the machine rather than the rule.

It fakes "he spoke N seconds ago" as `time.monotonic() - N`. **`monotonic()` is time since
boot**, so a runner three minutes old reports ~180 and the largest age the gate fakes (840 s)
lands at about −660. `body._seconds_since_he_spoke` treats `last_user_at <= 0.0` as "nothing
can say", so the faked turn read as no session at all and nothing vetoed.

The product guard is right and untouched: a real `last_user_at` is a monotonic reading taken
at an actual turn, always positive and never near the sentinel. Only a test subtracting from
the clock can manufacture a negative. The gate owns the clock now.

**If you write a gate that fakes a past event against `monotonic()`, it will do this to you
on a fresh machine.** The gate carries a short recipe for running any gate under a clock that
lies about uptime, so this class is reproducible on demand instead of on your CI's
scheduling. Measured with it: patch removed at 180 s uptime is the CI failure verbatim; patch
removed at 20,000 s passes, which is why nobody saw it locally.

## 0.8.24 — a bridged tool was Windows-only, and Pillow was undeclared (2026-09-11)

The three gates that skip in a bare install and had never executed anywhere until the `all`
CI job existed. Three causes, one of which was hiding another.

**`disk_free` could not run off Windows.** `drive: str = "D:"` with
`shutil.disk_usage(drive + "\\")` is the operator's drive letter and a backslash separator,
in a tool that ships. It now takes `os.path.abspath(os.sep)` — the filesystem root wherever
it runs — and still accepts a drive or any path. **This is also why `g_mcp_pool` looked
broken:** `disk_free` is its marker tool, so a tool throwing on every call made the session
pool report reconnects and multi-second calls. The pool was right; the tool was not.

**Pillow was an undeclared dependency in five unguarded places** (`skills/sight.py`,
`skills/sight_vl.py`, `senses/vision.py`, `senses/capture.py`, `games/render.py`). If you use
sight, the eye, or the games renderer you now want `pip install -e ".[media]"` — and before
this release you needed it without being told. Third instance of that rule this week after
numpy and tomllib, and the first the import census could not have caught: all five are inside
functions, so the modules imported fine and it bit at call time.

`G-IMPORTS` closes it with a static leg — every import at any depth, read with `ast`.
**Guarded imports stay exempt**, which is deliberate: `voice/ear.py` wraps `openvino` in a
`try:` and raises `EarUnavailable` with an install line, and that is the correct shape for an
optional native backend rather than something to convict.

One note for anyone bridging MCP servers: changing a tool's signature or docstring changes
its fingerprint, and the bridge will refuse it until you accept the change with
`tools/mcp_pin.py --accept <server> <tool>`. That is the rug-pull guard doing its job — the
description is prompt, and a description that changes under you is the attack. It caught this
change during development.

## 0.8.23 — the new floor gate named a path that only exists upstream (2026-09-11)

`G-IMPORTS`'s floor legs, added in 0.8.22, read the workflow and the public `pyproject.toml`
from `kairos-export/` — which is the **upstream staging directory**. It does not exist here;
in this tree the same two files are `pyproject.toml` and `.github/workflows/gates.yml` at the
root. The legs degraded quietly, but `G-SRC-TRAP` convicted the dangling names, which is
exactly its job: *"a gate is allowed to skip what is absent; it is not allowed to name
something that never existed."* 0.8.22 shipped with that red in it.

Both locations are now read, each behind its own `os.path.exists`, so each tree checks the
pair it actually has. They are written out as literal guarded reads rather than joined from
a list on purpose: `G-SRC-TRAP` matches `open(os.path.join(ROOT, "a", "b"))` and exempts the
same literals under an existence test, so building the path dynamically would have *evaded*
the scan instead of satisfying it.

## 0.8.22 — the declared Python floor was never true: 3.11 is the minimum (2026-09-11)

**BREAKING, in the sense that it stops being a lie: the minimum supported Python is now
3.11.** If you are on 3.10 this package never worked — `serve.py`, the one command the
README gives you, has imported `tomllib` (3.11+) since it learned to read a profile, so the
launcher died at import on the floor `requires-python` advertised.

It surfaced as three CI gates red on 3.10 and green on 3.12, with one traceback between
them. `g_backend_seam` was only involved because it imports `serve.py`.

Same class as the `media` extra in 0.8.19: *the packaging may not claim what the code cannot
keep*. The declaration moves to meet the code rather than the other way round, and the CI
matrix becomes `["3.11", "3.12"]`. Widening back to 3.10 is a real option and a separate
decision — it costs a `tomli` dependency on the core path, which is why it is not smuggled
in here. **If you need 3.10, say so and it can be done properly.**

### `G-IMPORTS` grows the two legs that would have caught it

The census walked `harness/` and stopped, so the launcher was covered by nothing.

* **root scripts are parsed, not imported** — `ast` reads their top-level imports without
  executing them, and only top-level `Import`/`ImportFrom` nodes count. An import inside a
  `try:` is a node of a `Try`, so the AST structure itself encodes "guarded, and allowed to
  be absent". Verified with a control: the same bad import, guarded, is not flagged.
* **CI must test the floor the packaging declares**, and it must be the lowest version in
  the matrix. The floor is the version nobody develops on, which is exactly why a claim can
  be false about it for months.

Run on Python 3.10 the gate now tells you `serve.py -> tomllib` instead of letting the
launcher crash.

### `g_asked` was flaky for a reason worth knowing

`row["ts"]` has one-second resolution, and the lane top-up orders by recency. Two rows
written back to back share a second and sort stably; if the clock ticks between them they
are a second apart and the order flips. Forced on an identical store and question, the two
scores simply trade rows. The affected gate's seeded timestamps are pinned now — but the
underlying fact is worth knowing if you rank on recency: **the store cannot distinguish two
writes inside one second.**

## 0.8.21 — two gates were measuring the machine, not the store (2026-09-11)

The Linux CI reds that were *not* the row-identity bug. Both are instrument defects, both
the same shape: **an assertion resting on an assumption about how fast the box is.** If you
clone this repo and run the suite, these are the two that would have gone red on you for no
fault of your tree.

**`g_store_writes`** starts three 1 ms pollers, rewrites the want list forty times and
demands `>= 100 reads` — the check that the readers were really racing the writer, because
"no reader saw it torn" is also what a gate that never scheduled a reader would report. Good
intent, fixed count: forty writes take long enough on Windows, and on Linux the loop
finishes in ~20 ms and the readers managed 54. The writer now runs **until both conditions
hold** — the original forty rewrites *and* enough reads to mean something — with a
wall-clock cap so an unscheduled reader fails the leg instead of hanging it. It is a
stronger test for it: the torn-write mutant now fails with 389 rewrites against 202 reads,
where the old shape gave 40 against 54.

**`g_tool_manifest`** convicted the five music rows as documentation for tools that do not
exist. They exist — `music.music_tools()` declines to offer them unless a music library is
actually on disk, which a CI runner has not got. `arms="SP_MUSIC"` would have been the
tempting wrong fix: the excuse fires when a knob is not `"1"`, and **`SP_MUSIC` defaults
on**, so an unset knob means the deck is armed and the *library* is missing — the row would
have been excused for a reason that is not the true one. The gate asks the **provider**
instead, and derives the tool names from it rather than keeping a copy. A second leg keeps
the excuse narrow: whatever the provider does offer must still be documented, and a row for
a genuinely deleted tool is still caught.

## 0.8.20 — a row's name was a millisecond, and tombstones landed on the wrong rows (2026-09-11)

**Upgrade if you write memories faster than one per millisecond — which, on Linux, is
every batch write you have ever done.** This is a data-integrity fix on the one rule the
store exists to keep.

`remember()` minted the row's `name` as `ep_tool_{int(time.time() * 1000)}`. That is a
clock reading, not an identity, and the framework keys on it everywhere: `commit_row`
tombstones the rows a supersession retired **by name**, `memory/__init__` builds
`{row["name"]: row}` lookups in two places (a collision silently drops a row), and the
surprisal cache is keyed `(name, ts)`.

Replaying the confluence corpus through the real writer:

| | rows | wall | distinct names | collisions |
|---|---|---|---|---|
| Windows | 20 | 0.14 s | **20** | 0 |
| Linux | 20 | 0.009 s | **9–13** | up to **four** rows sharing one name |

So a legitimate supersession tombstoned every row that happened to share the retired row's
millisecond:

    DEAD  "I like the hour just before sunrise"   killed by: "My favourite soup is pea and ham"
    DEAD  "I feel quietly content tonight"        killed by: "Sam is terrified of open water"

A fact about soup retiring a feeling about sunrise. **The supersede law never proposed any
of them** — it refused them correctly, and the tombstone was applied afterwards by a key the
law had never consulted. An invariant enforced in the decision and not in the application is
enforced nowhere.

It was invisible on Windows because writes there are ~15× slower, and it surfaced the first
time this repo's CI ran the suite on Linux at all.

### What to do about an existing store

Check it: if every row's `name` is distinct, nothing was ever mis-tombstoned and there is
nothing to repair. Collisions cluster in bursts — imports, consolidations, anything that
wrote several facts in a row without a human between them.

### The fix

`store.new_row_name()`, monotonic within the process and never re-issued. The format is
unchanged (`ep_tool_<integer>`, still sortable), so existing rows, episode directories and
`tools/memory/quarantine_rows.py --name …` all keep working. Cross-process collisions stay
out of scope deliberately: the registry lock is in-process, so two writing processes lose
rows for a larger reason — single-writer is the standing assumption.

And the seatbelt, because the name fix should not be the only defence for a key this
load-bearing: `commit_row` matches `(name, ts, text)` and **logs loudly when the number of
rows it tombstoned disagrees with the number the ruling named**.

`G-ROW-IDENTITY` (9/9) drives the real minter as fast as it will go — deliberately
speed-sensitive in the safe direction, since a fixed sleep between writes is exactly what
hid this — and separately **injects** a name collision to prove the tombstone still finds
the right row.

`g_confluence` is now 38/38 on Linux across five consecutive runs, where it had been 23–28/38
and nondeterministic.

## 0.8.19 — CI runs the gate suite, which it had never done (2026-09-11)

**This repo's GitHub Actions has been red on every push since the workflow landed on
2026-09-01, and the offline suite has never run in it once.** The job dies at step 5 of 8,
`every module imports`, about twenty seconds in — two steps before `tools/sweep.py`. The
badge said "broken"; what it meant was "never started".

Eleven of 163 modules fail to import on a core install: ten want `numpy`, one wants
`fastmcp`.

### numpy was an undeclared dependency

`harness/senses/{capture,gguf,vision}`, `harness/sidecar/{archive,rerank,tools}` and
`harness/voice/{dsp,ear,native,service}` import numpy at module level, unguarded, and
nothing in `pyproject.toml` said so. **If you run the voice, the eye or the sidecar
archive, you now want `pip install -e ".[media]"`** — and before this release you needed it
without being told.

It is the same defect as the `mcp` extra, whose own comment in that file states the rule:
*"an undeclared dependency is a claim the packaging cannot keep."* That audit fixed the
instance it found and did not ask the packaging what else it was not saying. There were ten
more.

### The check asserted more than the packaging promised

It required every module to import, against an install that deliberately had almost nothing
in it — so it could only ever be red. What ships now:

* a module failing on a **declared-optional** dependency is fine when that extra is absent,
  and still required to import when it is present
* a module failing on anything else is a defect, **including a `ModuleNotFoundError` for a
  distribution nothing declares**
* the **core** never gets that exemption — zero third-party dependencies is what the README
  promises you, so `skills/`, `model/`, `control/`, `kairos/`, `server/`, `tools/`,
  `toolcore/` and `personality/` must import with nothing installed at all

The optional set is read from `pyproject.toml`, not kept in the gate. A list in a gate is
complete the day it is written, which is precisely how numpy survived.

### Nine gates were red for an absent dependency, not a broken rule

With the census bypassed the sweep here was **135 green / 4 skip / 9 RED**, and every red
was a missing extra. They skip or omit only the affected legs now. The distinction that
mattered: `g_secret` gets **42 checks** in before it reaches the sidecar and `g_marks_leak`
**125** — skipping either wholesale to buy a green would take the **privacy gate** off the
board in the environment you actually run.

### Two installs, because there are two claims

The `offline` job is now a matrix of `deps: [bare, all]` across Python 3.10 and 3.12. **bare**
proves the zero-dependency core promise; **all** proves everything else, and is the only
place a module importing an *undeclared* package can be caught — with nothing installed, its
absence looks identical to an optional one's.

`G-IMPORTS` is a gate you can run (`python harness_tests/g_imports.py`), not twenty lines of
YAML nobody could run until a push.

Sweeps after: **bare 170 green / 9 skip / 1 red**, **full 176 green / 3 skip / 1 red** — and
the one red is excluded from this export.

## 0.8.18 — recall no longer re-reads the whole store once per candidate (2026-09-11)

**If your fact store has grown, this is the release you want.** Every recall re-read and
re-parsed the entire registry between 145 and 479 times. Measured on a 1,561-row store that
is **2.1–7.1 seconds of pure Python per question**, on the automatic per-turn injection path —
the one that runs whether or not she chose to remember anything. It is quadratic in the number
of rows, and the founding rule guarantees the number of rows only goes up:

    rows        full re-parses per recall        one recall
     250                             ~470            0.97 s
   1,561                     145–479 (by query)   2.1–7.1 s
   2,500                           ~3,900           56.7 s

Not a cold-cache artefact: asking the identical question again cost the same.

`rank._idf_table()` and `rank._person_model()` used `len(store._load())` as their
cache-validity key — a full read and parse of the whole file, performed in order to decide
whether a parse was still needed. `_evidence()` calls the first once per candidate row and
`_surprisal_of()` called the second once per candidate row, so the parse count scaled with
candidates × rows.

### The fix is the key, not a faster parser

`store.registry_stamp()` → `(path, mtime_ns, size)`, which is the key `semindex.load_cached()`
already used one module over. One rule, not two. `_load` memoises its parse on that stamp,
`_save_all` invalidates it under the lock that already made the write safe, and both caches in
`rank.py` key on the stamp instead of on a row count.

The stamp is also **more correct** than the count it replaces. A relabel, a `core` pin, or a
reinforcement that bumps `mentions` and `last_seen` changes no row count — so both caches were
being served stale after every one of those, and the person model behind `_surprisal_of` is
built from exactly those fields. Two different registries with equal row counts collided
outright.

After: **1–3 reads and 5–122 ms** on the same questions, and byte-identical output — 12
queries plus `list_memories`, `live_rows` and `search_memories`, diffed against the tree before
the change.

`_load` still hands every caller rows it owns, because `commit_row`, `forget` and the
reinforce branch all mutate what it returns before rewriting it. The memo therefore returns a
row-wise copy with list values copied: 1.99 ms against a 10.89 ms re-read, where
`copy.deepcopy` measured 16.58 ms — slower than the bug it would have been fixing.

### `G-RECALL-COST` — the gate counts calls, not milliseconds

Wall time is a property of your machine; the call count is what regressed and is the same
number anywhere. Its second leg runs the same query against 4× the rows and requires the count
not to move, which is the O(N) claim as a finite check. It runs in this repo's CI.

**The fourth mutant passed the first version of that gate, 8/8**, and that is worth recording
rather than quietly fixing: the leg meant to cover `_save_all`'s cache invalidation asserted
that an ordinary write is visible to the next read — which the stamp already guarantees — so it
held with the invalidation deleted and was testing nothing. It now constructs the one case the
stamp is blind to: a rewrite of exactly the same byte count with mtime restored, so
`(path, mtime_ns, size)` is unchanged and only the writer can know.

## 0.8.17 — remember() is a pipeline you can read in one screen (2026-09-02)

`remember()` is the door every fact enters memory by — the tool, the per-turn capture, the
consolidator, the reflector, `remember_about_self` and therefore every self-narrative row. It
was 360 lines of interleaved policy. It is **46 lines of code**:

    configured -> admit -> dedupe -> mint -> verdict -> row -> commit -> sidecar -> answer

Four more modules under `harness/skills/memory/`, and the package is finished at eleven:

- **`admission.py`** — what may enter, in what form, filed as what. The anon hold; the
  imperative coming off the wrapper (*"Remember my GPU is an RTX 2060"* is a fact wearing an
  imperative, and stored whole the verb becomes content); the AUTHOR picking the gate; the
  identity firewall. Every refusal is a **sentence she reads**, and the writer returns it
  verbatim — a store verb that fails quietly is how a companion ends up promising to remember
  what it cannot.
- **`dedupe.py`** — a repeat is not a duplicate, it is a second data point.
- **`supersede.py`** — what a new row retires and by what authority. An inference may never
  retire an observation; narrative accumulates.
- **`store.commit_row`** — the row append and its tombstones, in the module that owns the
  file. **The only row append in the tree**, and that is now checked rather than claimed.

**Nothing changed behaviourally, and here is how that was established rather than asserted:** a
19-scenario digest of every sentence `remember()` returns and every row it writes, captured
before the first line moved and diffed after each stage. Identical every time. Two of those
scenarios had to be fixed first because they were not exercising what they claimed — one
"supersede" case did not supersede and one "paraphrase" case did not reinforce. A golden file
whose golden-ness nobody checked is not a safety net.

### `G-REMEMBER-PIPELINE` — the order is the invariant

Every ordering in that pipeline is a bug if it reverses, and until now nothing enforced any of
them:

    admit before dedupe    a REFUSED fact must never reinforce a row
    dedupe before mint     a repeat must not pay for an episode it already has
    verdict before commit  the tombstones must exist before anything is put down
    commit before sidecar  the semantic index is DERIVED; an entry for a row that failed
                           to land points at nothing

So the order is asserted as byte offsets inside the function's own source, each phase must be
called exactly once, every refusal is driven through the door and required back word for word,
and the admission chain is proved not to write by driving it and finding the store untouched.
Eight mutants, each red by name. 28/28.

### And a test that had stopped measuring anything

`G-ADMISSION` exists because the registry once filled with ~375 rows of voice test corpus —
*"The kind nurse painted the tall building as the sun went down"* — grammatical, declarative,
and about nobody. It drove a real turn over HTTP and marked it `synthetic` so it would not
pollute the transcript. Then the synthetic-quarantine fix landed, capture began (correctly)
skipping synthetic turns, and **its "the impersonal sentence is refused" check began passing
because nothing was captured at all** — vacuously, over a firehose that could have been wide
open. It had been failing 1/5 for days without being noticed, because it was marked as a live
test and the offline suite skipped it.

A test whose subject is quarantined *for tests* is a test measuring the quarantine. It now
drives the capture function directly against a sandboxed registry, it is **offline** so the
suite runs it every time, and it has mutants in both directions: admit everything and it goes
red naming the corpus row it swallowed; refuse everything and it goes red on exactly the leg
that had gone vacuous.

    offline suite 140 green / 1 skip / 0 red, in this tree

## 0.8.16 — memory becomes a package, and its `__init__.py` is the one door (2026-09-02)

`harness/skills/memory.py` was 2273 lines. It is `harness/skills/memory/`, eight modules with
one door, and **no behaviour changed** — every moved block is byte-identical to the reviewed
one. If you import it, nothing changes for you: `from harness.skills.memory import remember`
and `import harness.skills.memory as M` resolve exactly as before, private names included.

**Why the shape.** The doctrine is *"one door, and the readers go through it"* (AGENTS.md §0).
Inside a single file that is a **convention** — it holds because everything is adjacent, and it
stops holding the moment somebody adds a second walker three hundred lines away. That is this
file's own history: `search_memories_ranked()` did not filter retired rows while
`search_memories_ranked_rows()`, *the next function in the file*, did, so the search tool
served tombstones from two toolsets. A package makes the door a module boundary.

    __init__.py  969   the DOORS and nothing else — remember, remember_about_self, forget,
                       recall, list_memories, provenance, search_memories, memory_stats
    rank.py      759   the recall seam, the evidence floor, the selection
    mint.py      263   the capture queue and its one worker
    health.py    161   registry hygiene: one computation, two projections
    present.py   110   what a row may SAY — the secret rule and the render that applies it
    store.py     101   the registry file and the read-modify-write lock over it
    words.py     100   the lexical floor, applied identically to both sides of a comparison
    authorship.py 87   who is speaking, and what they asked

**Two rules come with it, and they are the useful part if you are working in there.** The
façade re-exports; it does not implement twice. And you import the **package**, never a
sibling — reaching a sibling directly makes the second door the package exists to prevent.
The new `G-MEMORY-PACKAGE` holds both, from a census built out of the tree's own usage with the
AST rather than a name list kept in the gate.

**And one rule that cost more to learn than the split did:** *import the module, never the
name, when the name can be rebound.* A test that installs a mutant is rebinding a name, and a
by-name import **snapshots** — so if one caller binds the name and another reaches the module,
patching the owner reaches one and misses the other, and the mutant grades a subset while
printing a complete-looking pass. It happened here twice: once loudly, and once where a
lost-write gate went green **with every read-modify-write lock deleted**, because the sluggish
`_load` it installs to open the race was no longer the `_load` the doors called. Measured, then
fixed, then re-verified in both directions. `G-MEMORY-PACKAGE` now derives the set of
mutant-patched names from what the tests actually patch, so it constrains the next extraction
without anyone remembering to update a list.

**Three tests were found to be grading nothing on the way**, and only one was caused by the
split. Worth knowing, because each is a shape rather than an incident:

- One read `M.get_author()` behind `hasattr(M, "get_author")`. There is no `get_author` and
  never was — the reader is `current_author()` — so the guard was always False, the expression
  was always the literal `True`, and a check reading *"the lane was restored after her turn"*
  had proved nothing since the day it was written. **An optional-name guard makes a typo
  permanent and silent.**
- The lost-write one above, which the split caused and the split's own new test caught.
- One required the model to call `count_memories`, while the toolset it is handed is
  `[remember, remember_about_self, recall, list_memories, forget]`. Five tools given, a sixth
  demanded; asked *"how many facts do you have?"* she calls `list_memories`, which answers the
  question, and the test failed. That is §0's fourth row — *the guard tested for a class the
  producer could not emit* — living in a test instead of in the code, and it survived because
  it only runs against a live model. Its expectation is derived from the toolset now: write,
  read back through a tool **actually handed over**, and call nothing that was not.

    offline suite 138 green / 1 skip / 0 red, in this tree

## 0.8.15 — the gateway becomes four modules (2026-09-01)

`harness/server/app.py` was 6180 lines. It is 4976, and the three things that came out of it
are the three things it was hardest to reason about.

- **`server/turn.py` — the turn lifecycle.** `_settle_turn` is the one list of debts a
  finished turn owes: the latch released, facts captured from what you said, the day row
  written, her marks applied, the receipts flushed. It exists because that list had been
  re-implemented as trailing inline code with five bypasses, so an interrupted turn paid
  none of it. It is a module boundary now instead of a convention, and the gate asserts
  that as **identity** — one object, nine callers — plus the property those callers rely
  on: two owners, one payment.
- **`server/panels.py` — the room's read-only windows.** ~35 producers, each `() -> dict`
  and almost all documented NEVER RAISES, because a panel that throws takes the window with
  it. Which is exactly why a broken one is quiet, so the new `G-PANELS-SERVE` **calls** every
  one of them and treats `{ok: false}` as a failure, then asks the live gateway for every
  route `ui/src/api.js` names.
- **`server/state.py` — what the gateway knows right now.** The warm gate, the canonical
  per-session transcripts, the generate-now job, the last-turn clock. Reach it as `state.X`
  and never `from state import X`: `LAST_TURN_AT` is rebindable and an import would snapshot
  it. **None of it is locked**, which gathering it made legible rather than fixed — see
  AGENTS.md §4.

**Everything moved byte-identically**, asserted by the extractor: a moved function whose
text changed is one that has to be re-reviewed, and 1200 lines of re-review is where the
next twin gets born.

**The first commit moved no code at all.** 42 read sites across 39 gates opened app.py as a
FILE and asserted on its text — and when a function leaves a file, `.index()` fails loudly
but `X not in src` goes **green**, and an AST walk for functions matching a marker grades
nothing at all. So `harness_tests/_src.py` is now the one door for reading source: the
package for an absence or a count, `inspect.getsource` for an ordering, a file only for
things that really are one file. `G-SRC-TRAP` holds it, and also holds the cheaper rule
that caught two shipped reds this week: **a gate may not read a source path that does not
exist.**

Two bugs the split produced, and how each was caught: a module missing an import its
functions relied on (found by CALLING them, not reading them), and a second one on a path no
gate drives at all (found by a new static check that resolves every global name each gateway
module loads). Both are the same shape — moving a function strands whatever it used from the
old module's top-level imports.

## 0.8.14 — this tree gets its own orientation, a POSIX launcher, and CI (2026-09-01)

Everything here is about making the framework runnable by someone who is not its author.

- **`python serve.py <profile>` now runs on Linux and macOS.** It did not degrade off
  Windows — it crashed: `subprocess.CREATE_NO_WINDOW` does not exist on POSIX, so the first
  spawn raised `AttributeError`, and that command is the first line of the README. One
  platform seam now (`NO_WINDOW` for spawning, `kill_image` / `kill_by_cmdline` for
  stopping), and `G-BACKEND-SEAM` §10 holds it — including driving the constant with
  `os.name = "posix"` rather than only grepping for it. **Not yet exercised on real Linux
  hardware**; `docs/BACKENDS.md` says so plainly instead of a badge saying otherwise.
- **`AGENTS.md` describes THIS tree.** It used to be the private stack's file with names
  rewritten, which produced the sentence *"Kairos is the production rebuild of Kairos"* and
  then asked you for an RTX 2060, a Rust CUDA daemon on :3000, and a repo you do not have.
  The doctrine is the part worth publishing and all of it carries over — the bug class with
  its six real instances, the non-negotiables, the memory rules, the two rules the gates
  themselves are held to. The hardware and the private engine do not.
- **CI: `.github/workflows/gates.yml`.** Every module imports, the five gates AGENTS.md
  names, the whole offline suite, and the store rules — on ubuntu-latest, Python 3.10 and
  3.12, plus a Node job so the room-bundle gate actually runs instead of skipping.
  Running this suite for the first time found **two reds that had been sitting in the
  shipped tree**: a gate that constructs a JS file this tree deliberately excludes (red on
  a missing file, for a copy that cannot drift because it does not ship), and a docs gate
  whose requirement the new orientation file had not yet met. **The suite is green now —
  135 green, 1 skip, 0 red** — and from here a clone can tell.
- **`docs/BACKENDS.md`** answers the question adopters actually ask: what runs off Windows,
  and which presence features degrade on a foreign endpoint. Verified against the source,
  and it corrects the record in both directions — the turn epilogue is **shared** between
  the two backends (one `_settle_turn`), as are the off-the-record staple and the
  thought-channel stripper. What you lose is observability: named phase timing, typed SSE
  events, the warm gate.

## 0.8.13 — the doors above the fixes (2026-08-31)

An outside review, checked line by line against the source. Four findings were real, two
of them introduced by the previous two versions, and one was the opposite of what it said.

- **`overlay()` opened with `except OSError: return {}` on its `os.stat`.** `OSError`
  covers `PermissionError`, and `{}` means "you have edited nothing" — every hidden
  garment back on offer, every retired one back in her list. 0.8.10 added the careful
  three-way split and left the door to it standing open. Only `FileNotFoundError` answers
  `{}` now.
- **The wardrobe panel had eight write doors and 0.8.7 fixed one.** Put-it-on-her,
  dismiss, accept, make-it-now, make-everything and both ask boxes all awaited the
  server's answer and discarded it, so a refused write still looked like a completed one.
  One writer for all of them now, and a refused request keeps your words in the box.
- **The self-fact tool told her a fact had landed when the store had refused it.**
  `remember_self` called the writer, threw the writer's sentence away, and answered
  "noted about myself: …" either way. It returns what the store said now, and the gate
  calls the TOOL rather than the underlying function — which is why this survived.
- **The tree-wide swallow rule claimed more than it checked.** It matched a closed list of
  literal handler bodies while its sentence said "nothing fails without a name", so 134
  handlers answering with an assignment, a `continue` or `return <name>` were green under
  it. An `except Exception:` with no binding cannot report what it caught whatever it does
  next, so the binding is the whole rule now. Zero unbound handlers remain.
- A gate that recognised the logging helper only under two of its three import aliases was
  reporting audible handlers as silent ones; it no longer grades the spelling.

## 0.8.12 — nothing under harness/ fails without a name (2026-08-31)

The other half of 0.8.11, and a correction to its arithmetic.

- **Every remaining broad handler that answered with a bare default now says so** — 219
  sites, each carrying the enclosing function's name and its package as the lane. This is
  not extra noise: `loud.swallowed` SORTS it. The world stays at debug where nobody has to
  read it; `NameError`, `AttributeError`, `TypeError` and `ImportError` come out at
  warning, because those are the code being wrong, they never fix themselves, and they
  must not be indistinguishable from "nothing happened".
- **0.8.11's own numbers were wrong.** The census regex ended ``, and after a closing
  quote at end of line there is no word boundary — so `return ""`, `return {}` and
  `return []` never matched it. The real figures are **232 handlers over 71 files, ten of
  them writes**, not 192/67/9. Forty were invisible to the instrument written to find
  them, including one more write.
- **That tenth write was `memory.rescue_stray_tmp`**, whose docstring says *"Logged, never
  silent"*. What fails there is the quarantine of the one record of what a dying process
  was about to commit — and the next save opens that path `"w"` and overwrites it.
- The gate's rule is now the whole tree: nothing under `harness/` may answer with a bare
  default anonymously, `loud.py` must still sort our bugs from the world, and it must
  actually be adopted — a rule pointing at a helper nobody imports is not a rule.

Behaviour-neutral by construction: every handler still catches what it caught and answers
what it answered. It just says so first.

## 0.8.11 — 192 quiet failures, and nine of them wrote (2026-08-31)

The wardrobe audit, applied to the whole harness. 192 broad handlers answering with a bare
default across 67 files — classified by what the try-block actually DOES rather than
instrumented wholesale, because 192 edits of noise is how a real signal gets ignored.

- **Nine of them wrote**, which is the one class nothing downstream can detect: a write
  that failed and a write that worked are the same event to every reader. Eight are fixed
  and each says what it loses — the avatar seed marker (lost, and the next boot seeds the
  set again over a wardrobe that already has it), the backup's "never leave a .part
  behind" promise, the `SP_DUMP_PROMPT` diagnostic (a diagnostic that fails silently is
  worse than none), the presence day ledger, a decision row, the `by` stamp on a research
  receipt, her narrative snapshot, and the SEM law witness. The ninth is exempt with a
  written reason: an error goodbye to an SSE socket whose client has already gone.
- **Twelve of the reads were not ordinary either.** The author arm/reset pair that decides
  whether a stored fact is filed as hers or his was silent at both ends; the capture lane
  dropped facts without saying so; three optional toolsets could vanish from her turn with
  nothing explaining why she could no longer do something; and the "why she did not speak"
  ledger could fail to record, leaving a silence with no reason attached.
- `G-STORE-WRITES` grows the census that holds it: **no swallowed handler anywhere under
  `harness/` may contain a write**, and allow-list entries must carry a reason.
- One found by a gate, not by me: the backup cleanup's failure can land above the line
  that names the file it cleans up, so the old handler had been eating an
  UnboundLocalError — a cleanup that could never run looked like one that always did.

## 0.8.10 — twenty-two quiet failures in the wardrobe (2026-08-31)

An audit of every `except Exception: pass` in the wardrobe, after three days in which the
answer to "why did nothing happen" was always "nothing said".

- **Three of them decided something you can see.** `choose()` wrote her state through a
  swallow, so a refused write left her dressed in memory only — the chip said one thing
  and the next read said another. `current()` answered an unreadable state as "she has
  chosen nothing", and `choose()` read-modify-wrote over that, erasing the look and clip
  she had on. And `overlay()` answered an unreadable catalog as "you have edited
  nothing", which un-hides every garment you hid and puts every retired one back on
  offer. All three now follow the same three-way rule: **absent is a real state,
  unreadable is retried and then raised, corrupt is defaults said out loud.**
- **The rest are logged rather than silent**, and where a swallow decides something
  visible the warning names what YOU will see rather than which function failed — "she
  will be told she has no moments to put on your screen", "N of her garments will read as
  not owned", "she will be told she owns nothing like it", "anything generated now is
  anchored to nothing and will not be her". `praise()` was dropping your words verbatim
  while answering `{"ok": true}`; they are the one row in that store that cannot be
  reconstructed.
- `G-WARDROBE-WORDS` grows a swallow audit: the three are driven by making the write, the
  read and the overlay fail, plus a census — no `except Exception:` in `wardrobe.py` or
  `catalog.py` may answer with a bare default without binding the exception.

## 0.8.9 — a failed stamp is not a quiet one (2026-08-31)

- **Wearing something could silently fail to mark it as worn.** `note_worn` writes the
  `worn_at` stamp — the thing that takes a garment off the just-arrived shelf — and both
  halves of it were `except Exception: pass`. A failed write meant the item was worn and
  still read as NEW, with nothing anywhere saying why. It still does not raise (it is on
  the path every dressing takes, and the wearing has already happened by then), but the
  volume changes: the world at debug, programming errors at warning, and one plain
  warning that names the CONSEQUENCE rather than the function — *"it will still read as
  NEW until the next time it goes on"*. Self-healing: the stamp is retried on every wear.
- The two halves are split, because they fail for different reasons: the stamp is a
  read-modify-write over the want list, the wear log is an append, and sharing one
  handler meant a failed stamp also dropped the wearing that `favourites()` ranks over.

## 0.8.8 — an unreadable store is not an empty one (2026-08-31)

The tail of 0.8.7, and the more dangerous half.

- **Two store writers still truncated the live file.** `wardrobe._write_wants` — the
  rewrite every want, fulfil, dismiss and hide passes through — and `tuning.reset()`
  opened the real path with `"w"` instead of renaming a tmp over it, so the file sat at
  zero bytes for a moment on every one. `reset()`'s own twin thirty lines above it had
  been atomic since the day it was written: one file, two writers, the rule held on one
  of them. Both are tmp + rename now.
- **And atomicity alone moved the failure rather than removing it.** With the writer
  fixed and three pollers reading, readers still saw an EMPTY want list: `open()` on the
  destination can be refused for the instant a rename lands, and the reader caught every
  exception and answered `[]`. That is the dangerous answer, because every writer there
  is read-modify-write over that same reader — one transient empty read followed by a
  write does not lose a moment, it truncates the list. `store_io.read_bytes_retry` now
  splits what a bare `except` flattened: **absent is `None` at once; present-but-
  unreadable is retried and then RAISED, never silently empty.** The tuning store had the
  same swallow with a longer fuse — it caches, so one unlucky first read was remembered
  as "every knob is at its default" for the life of the process.
- `G-STORE-WRITES` grows to 12: forty rewrites with no torn read, both writers
  structurally renaming a tmp, both helpers raising rather than giving up quietly. It
  also stopped grading the wrong function — its structural check sliced the helper body
  with "the last retry loop in the file", so adding a second one silently repointed it.
  It slices by name.

## 0.8.7 — the writes that were being thrown away (2026-08-31)

Six days of upstream work, cut after a live bug that had been eating panel edits on
Windows for as long as the catalog overlay has existed.

- **A panel write that failed looked exactly like one that worked.** `tmp + os.replace`
  is atomic and correct — and on Windows the rename FAILS while any other handle has the
  destination open. The reader was the server itself: the wardrobe re-opened and
  re-parsed `catalog.json` once per row, 419 opens to answer a single panel poll, so the
  file was un-replaceable 85% of the time and two of five edits were refused. The overlay
  is read once per CHANGE now (mtime+size, cleared after a write), the rename retries
  through `harness/store_io.replace_atomic` and RAISES rather than giving up quietly, and
  the closet says *"that did not save — <error>"* instead of ignoring the answer. If you
  run this on Windows with a busy room, this is the one to take.
- **...and then every other store, because they are all the same shape.** Eighteen
  `os.replace` calls across sixteen files — your knobs, the ledger, the memory registry,
  persona.md, notes, the presence ledger, the MCP pins, game state, the roleplay engine,
  the sidecar archive, backups, the TTS cache, the task loop — all `tmp + rename` onto a
  file a live server can be reading. All of them go through the retried helper now.
  `G-STORE-WRITES` (new) holds the census: no bare `os.replace` survives anywhere under
  `harness/`, so the next store writer is caught the day it is added rather than the next
  time somebody's edit vanishes.
- **Two lists in one panel could disagree about what you just did.** The closet refreshed
  its own poll and not the wardrobe's, so a retired garment left the closet instantly and
  sat in `just arrived` until the next four-second tick. And the queue's dismiss / accept
  / "make it now" buttons each threw: the row variable in the map shadowed the poll handle
  of the same name, so `refresh()` was being called on a want row.
- **She can store her own feelings.** `remember_about_self()` routed to her narrative lane
  only when a `kind` was passed — which every harness producer does and she cannot, so her
  own words met the gate for facts ABOUT someone and were refused as *"that is a sentence,
  not a memory"*. Who is speaking picks the gate; the kind picks the class.
- **A driven turn is not their conversation, in EVERY lane.** Synthetic turns were excluded
  from the day transcript and still reached the fact registry — attributed to the operator,
  including a reminder that landed on his board. New gate: `g_synthetic_quarantine`.
- **She was analysing him instead of talking to him** — about one recorded turn in eight
  opened as commentary about the person rather than speech to them, chronic and older than
  anything that week. Measured over ten days before it was touched.
- **A oneshot that outlives its client dies on a deadline.** An abandoned request kept the
  device lock and everything queued behind it — a twenty-minute "warming" with the GPU
  pinned. The deadline is part of the request now, and the seam names what it refuses:
  `g_oneshot_bounds`.
- **Boot pays for one prefill, not two**, impulses she has while the stack is cold are held
  rather than queued into the wait, and the room's status chips survive a refresh.
- Gate hygiene: `_gate.seed_avatar()` lets a gate grade a real wardrobe off a COPY of it,
  `G-DAY-TRANSCRIPT` no longer dies on a cp1252 console (it was hiding 45 checks behind an
  encoding error), and `G-SUGGEST` reads the row variable the panel binds instead of
  assuming its name.

## 0.8.6 — the audit night (2026-08-29)

A six-pass read-only audit of the whole system, then the fixes in severity order.

- **A filtered reader fed the writers.** Hiding a garment deleted the hidden want rows
  on the next wardrobe write (the display filter fed every read-modify-write while the
  writer truncates the file). Writers read raw now; the id high-water mark counts raw
  rows; the clip importer reads the unfiltered index. THE RULE: a reader that filters
  must never feed a writer.
- **One panel can no longer blank the room.** Every window body mounts inside an error
  boundary; the House panel (which had never once mounted) is shaped like every other
  panel; a poller identity bug that refetched as fast as the network allowed is fixed,
  and the poll hook never stacks requests on a slow door.
- **The story cycle may not eat itself.** The fold matches on CONTAINMENT (a row folds
  into the distillate that names it in derived_from — chapter or nightly becoming),
  and the orphan sweep knows consolidated from vanished, so a chapter can never be
  starved into the next night's orphan pass by its own fold.
- **Off the record, tightened**: her own-time turns wear the switch in the room's
  history; panels report held writes honestly; a note typed by YOUR hands still lands
  (hers holds); the voice and OpenAI mouths are told the mode is on; every held door is
  declared and the receipt speaks English.
- **The first message of the day stops paying the snapshot.** The prewarm fires a
  deliberately-diverging mini-turn inside the warm gate, so the base-KV capture happens
  where the boot banner can be honest about it — not on your first hello.
- **The voice lane goes through the one door**: system prefix, the fit ceiling, the
  profile seams, and the one speech kernel — instead of a hand-built request body
  with a four-literal stripper.
- **Wardrobe vocabulary is one vocabulary**: your "other words it answers to" tags
  reach the matcher, not just search; one stop list; `[weather: …]` is prose, not a
  WEAR mark that eats the sentence; hiding a standard outfit actually hides it.
- Export hygiene: the correct install command on the front page, the Windows-only
  constraint declared, the retired console page no longer ships, pyproject carries the
  mcp extra and the right version, and the exporter sweeps `__pycache__` from the
  target (compiled files embed local paths the text scrub cannot see).

## 0.8.5 — the story panel, and a mouth that failed politely (2026-08-29)

- **The Story panel** (📖 in the dock): what stands in her prefix line by line, each
  line attributed to the registry row it came from — `/v1/story` serves the SAME
  assembly the prefix renders, byte-checked by the gate, so the panel can never show a
  prefix she does not carry — plus the chapters with the rows the fold archived into
  them as footnotes, the narrative lanes by kind, and the backup receipt on the same
  screen as the thing it protects. Edits go through the two existing doors (relabel,
  forget); the panel owns no verbs.
- **A call written inside a sentence gets one re-ask.** Live: "I'll go with this:
  `wear(…)`" — held by the stream, parsed to zero calls (the whole-line rule is what
  keeps a mention from firing), then flushed to the screen as prose with nothing run.
  A held buffer naming a KNOWN tool in backticks is now re-asked ONCE, her own call
  quoted inside the fence it needs. A streamed mention is never taxed — the hold
  itself is the discriminator — and the re-ask shares the plan/claim one-round bound.
- **The voice mouth wears the same turn shell.** `/v1/voice` was a third entry point
  paying none of the turn debts: no scheduler latch (her unprompted turns could fire
  mid conversation), no day-transcript row, no mark application, and it ran happily
  through a shutdown quiesce. It now refuses-or-counts, arms the lane, and settles in
  a `finally` — with a guard so a silence-skip cannot re-record the previous reply.
- The shutdown gate's census counts every mouth now (4 opens, 4 closes, one refusal
  spelling), and the backup receipt reads the fields `backup.status()` actually serves.

## 0.8.4 — the story cycle, and the four-minute turn (2026-08-28)

An evening-long deep dive on the memory system, prompted by an unresponsive page and a
suspicion that the narrative machinery was not doing what its comments said. It was not.

- **The trim cut is sticky.** The night a conversation first crosses pmax, the context
  trim used to re-cut its window newest-first on every call — so every turn's prompt
  front shifted, the committed KV found no seam, and every ordinary turn paid a full
  re-prefill. Measured: 235/222/207 s per turn, indistinguishable from a hang. Later
  calls now cut at the same first-kept message until the window genuinely overflows:
  the boundary moves once per overflow, not per turn. Warm turns prefill only their new
  tokens (~400 tok ≈ 12 s at 31 ms/tok).
- **The chapters had never rendered.** The self block's design — stable facts, then the
  weekly chapters, then recent narrative — was prose: the budget walk was first-come and
  the facts alone overflowed it, so since the day chapters were designed they had never
  once appeared in the prefix. The block has SHARES now (who she is 45%, the weeks 30%,
  the recent lines 25%, spill forward), and `core`-pinned rows claim the facts seats
  first.
- **`testimony_wins` muted every distillate.** A chapter is made from observed words, so
  its topic always overlaps them, and the inference-yields-the-floor rule silenced the
  system's own consolidation everywhere it runs. A row carrying `derived_from` is exempt
  now; a bare inference on a covered topic still yields, and an inference still cannot
  retire ground truth.
- **The story cycle.** Nightly, after the weekly chapter step, `fold_into_chapters`
  retires her diary exhaust INTO its chapter — only rows older than every consumer
  window (14 days), only under a written chapter, never core, never the operator's
  testimony — with the chapter named on the tombstone, so the retired list reads as the
  story's footnotes. Consolidation, not contradiction.
- **Core** (★ in the Memory panel, read-only tag in ops.html): pinned identity that leads
  the self block and outlives every fold. Set through the one relabel door, breadcrumbed.
  The panel API serves the field (its serializer is a fixed list, and the first cut wrote
  the mark while hiding it).
- **Recall admission is two routes over an evidence floor** (see 0.8.0), extended: an
  elder seat keeps the far past reachable on neutral turns, `recall.explore` rolls from a
  digest of the situation (deterministic per question), and a paraphrase pass may not
  re-admit a text the operator retired — only fresh testimony can.
- **A serve-stall instrument**: if the gateway serves no HTTP for three minutes, every
  thread's stack is dumped to `var/serve-stall.trace`, once per quiet spell — a stall
  becomes a diagnosis instead of a mystery.

`G-MEMORY-STORY` (26 legs, eight mutants red by name), `G-CONTEXT-FIT` §8,
`G-MEMORY-LIFECYCLE` 22/22, `G-RECALL-EVIDENCE` 44/44. `docs/MEMORY-AND-RECALL.md`
rewritten to match, including a plain-language story-cycle section.

## 0.8.3 — the wardrobe answers questions (2026-08-28)

The wardrobe's listing was complete and nearly unusable: one ~5.4k-character read, with 16
of its 26 named items listed twice, and no way to ask "do I own something like X?" short of
reading all of it. The assistant's cheap move was answering from memory — and memory said
no to garments hanging right there.

- **`search_wardrobe("lace")`** answers in one line. It takes sentences ("something
  black", "do I have a nightie" — filler dropped), a near miss beats a confident no, and
  its token test is whole-words from birth: "dress" does not rule from inside "undressed".
  Taught at three doors — its docstring, the listing's BY-KIND tail, and `wear()`'s
  refusal, which now shows near-misses beside the no and names the search at the moment
  it is needed.
- **Operator edits reach every door.** `wants()`/`arrivals()` never consulted the
  hide/retire overlay while `looks()`/`clips()` did — an invariant on two producers of
  four is an invariant on none — so a hidden garment was still offered, wearable. Hide now
  removes a thing from the listing, the search, the matcher and the queue; unhide and
  restore bring it back everywhere.
- **Pre-rename outfit stamps are canonicalised where the field is read.** Rows carrying
  old `t0..t3` ids resolved to an outfit that no longer exists, so every clip stamped
  before the rename was silently unshowable and hidden from the panel. The alias table
  now applies in `_made_in()`, the one reader — hand-written rows and restored backups
  are covered forever.
- **A table ruling beats a look coincidence in `match()`.** An outfit's own committed
  name lost to a two-token overlap with a look's prose; the matcher's own comment stated
  the law and the code did not enforce it. Every item now resolves to itself by its own
  name.
- **The listing is ~31% smaller with more in it** — items enumerated once, the BY-KIND
  block reduced to counts and the verb for each kind, retitles still flowing through the
  labels.
- **`telemetry.keep_days`** (default 0 = keep everything): the telemetry store's
  `prune()` — "the only remover" — was called by nothing, at ~10 MB/day forever. The
  nightly reflection runs it now, gated on a declared knob.

Also: the wardrobe panel's edit field no longer loses focus on every keystroke — a React
component was defined inside another component, so the whole row subtree remounted per
state change (G-ROOM-SHELL §5 holds the class).

`G-WARDROBE-WORDS` 76/76, six mutants red by name. Suite: 132 offline gates from inside
this tree.

## 0.8.2 — a refusal that can show its working (2026-08-28)

The bridge refuses an external tool whose fingerprint changed and tells you to accept it
"if the change is legitimate". Until now a pin stored only the digest, so nothing could show
you what the change *was* — the message named a judgement the software had thrown away the
evidence for, and blind acceptance was the only remedy on offer. That is the failure a
rug-pull guard exists to prevent.

- **A pin is a record**: the digest, and the `name` / `description` / `schema` it was taken
  of. `python tools/mcp_pin.py --diff <server> [tool]` prints what moved, per half, as a
  unified diff.
- **The digest still decides.** The body is evidence beside it and never authority — a
  record whose stored body disagrees with its own digest is judged on the digest, and the
  tool matching its body is refused. Reading the fingerprint out of the body would let a
  pin file approve a tool by describing it.
- **Old pins keep working**, and are upgraded in place only where a matching digest *proves*
  the body — a mismatched pin is left exactly as it was, because that is the case you need
  to see, and writing a body for it would file the change as approved. Diffing one of those
  says it cannot show a diff rather than inventing one.

`G-MCP-TRUST` 59/59, five new mutants.

## 0.8.1 — pin the version, or the fingerprint guard is a treadmill (2026-08-28)

The bridge fingerprints every external tool's `name + description + schema` and refuses one
whose fingerprint later changes — the rug-pull, where a tool keeps its name and its
description becomes an instruction. That guard and a floating package specifier cannot both
be right, and this shipped with both.

`mcp_servers.json` ran `chrome-devtools-mcp@latest`. npm re-resolves that whenever its cache
expires — six versions landed on one machine between February and August — and each
resolution changed the advertised schemas, so the guard fired. It was correct every time. On
2026-08-26 npm served 1.8.0 where the pins had been made at 1.6.0: 25 of 29 tools changed,
and **five of the seven in that server's `allow` list were refused** — `navigate_page`,
`take_snapshot`, `take_screenshot`, `click`, `fill`. The assistant could open a page and list
pages and nothing else, for two days, under a log line saying `rug-pull` about a version
bump.

- **The version is pinned**, and an upgrade is a deliberate act. That restored all five with
  **zero acceptances**: 28 of 29 pinned digests reproduce exactly at the pinned version.
- **`G-MCP-TRUST` §9 fails if any spawned server's package specifier floats** — `@latest`,
  `@next`, `^`, `~`, or no version at all. The gate's own docstring had named
  `npx -y chrome-devtools-mcp@latest`, "a package resolved from the network at spawn time at
  whatever version npm serves that minute", and asserted nothing about it.
- **This reverses a decision `docs/MCP.md` had recorded** — that `@latest` was deliberate
  because the server tracks Chrome, and a stale pin is "a browser that silently stops
  working". The old reasoning is kept beside the measurement that overturned it: the floating
  version is what silently stopped it working, and in the worse direction — not a tool that
  errors when called, but a tool that quietly is not there. The residual risk is unchanged
  and named; what changed is that a stale pin fails loudly, when you call it, on your
  schedule.
- **Refusals are now proportionate.** Pins are checked over a server's whole listing and
  `allow`/`deny` narrows it afterwards, so 25 rug-pull warnings printed per listing for 5
  findings that mattered — and the operator was invited to trust-decide 20 tools nothing was
  offering. Refusal is unchanged; the volume follows a new `_offered()`, which is also the
  single place that answers the allow/deny question so it and `mcp_toolspecs` cannot drift.

**A limitation worth knowing about, now written down:** a pin stores a 16-hex digest and not
the pinned text, so a refusal cannot show you what changed — it asks you to judge a change
nothing can display. It was answerable here only because npm keeps every version it has
fetched, so both builds could be listed through the real bridge and diffed by hand. Done for
1.6.0 → 1.8.0, that says in one screen what the digest pair never could: every refused tool
gained a **required `pageId`** parameter and nothing else — a real multi-page feature, no
description gained instructions — which is also why upgrading is work rather than an
acceptance, since `required` means existing calls fail without it.

`G-MCP-TRUST` 45/45, four new mutants.

## 0.8.0 — a shared common word is not a topic (2026-08-28)

What she brings up on an ordinary turn was measured on a real 685-row store: **73% her own
writing** on turns that name nobody, at a median row length of **340 characters** — while
questions about him and about her were already correct at 0% and 100%.

The cause is arithmetic, and it will be in any recall built this way. Admission was the
count of shared tokens over the **query's** own length, so a question carrying one content
word scores 1.00 on every row that happens to contain it, and nothing charges a long row for
the words it did not use. "the lights are on" shares `{light}` with a paragraph about
luminescence and scores a perfect match.

- **An evidence floor, derived from the store.** A shared token is worth `-log2 p(token)`,
  and a match must carry more than the **median IDF over token occurrences** in that store —
  "more than an average word carries". It is computed from the corpus rather than written
  into the file, so it moves as the store grows. A Dice coefficient was measured first and
  rejected: it over-corrects, trading one bias for its mirror.
- **A second route in, claiming something different.** The floor alone makes an assistant
  mute in the other direction, because "how do you feel about us?" is made entirely of
  common words and correctly carries no evidence at all. So route one says *this row is
  about what you asked*, and route two says *you asked her, and this is what is latest for
  her* — opening only when nothing in the question was rare, so a question with a rare word
  and no match keeps its silence rather than answering with something adjacent.
- **Route two is recency, not salience.** Salience is mentions × recency, which ranks
  machine-written state marks ("mood has turned …", written on every change) above real
  narrative. Asked what she had been up to, she would have answered with her own
  housekeeping.
- **The new rows enter before the existing filters**, not after them. A second entrance has
  to open into the same corridor, or every guard on the first one is optional.
- **A semantic hit is admitted on its own terms.** Cosine is not a bag of words and the
  lexical floor does not rule on it.
- **`recall.explore`** (Memory panel, default 0.15) draws the weakest of the recalled
  memories from the other admitted candidates, so the same question does not always return
  the same three. The roll comes from the situation — this question, these candidates — not
  from a random number, so recall stays reproducible and auditable.

Measured against the shipped corpus's own ground truth: foreign queries (which have no
answer and should return nothing) went from **47% silent to 82%**, precision 0.87 → 0.92, at
a cost of two of a hundred paraphrase hits. Gate `G-RECALL-EVIDENCE`, 40 checks, eleven
mutants.

**Two instrument fixes ship with it**, both of the same shape — a measurement that could not
fail:

- `harness_tests/sem_baseline.py` compared an expected row by **timestamp**, and every row in
  the corpus carries the same one, so "recall" was true whenever anything came back and the
  at-1 and at-3 numbers were identical in every receipt. Compared by content address now.
- `tools/sweep.py` read a gate's lane from a fixed column of `GATE-INDEX.md`, which breaks
  the moment a description contains a `|`. **Nine offline gates had dropped out of the suite**
  with the total unchanged. The parser is `gates/index_rows.py` and both the runner and the
  documentation gate read rows through it.

## 0.7.0 — she can ask about his body, and be told when he wakes (2026-08-26)

The telemetry framework could always TELL her. It had no way for her to ASK — and the gap
only showed when he mentioned it directly and she went looking for a folder.

- **Two tools, `how_is_he` and `his_day`.** The per-turn note speaks only when something is
  worth noticing, which is deliberately rare, so on a quiet day she had no way to learn the
  channel exists at all. Both answer "I do not know" in words, because the watch comes off
  and a guess about someone's body dressed as a reading is worse than nothing. Classified
  `private`, not `read`: his heart rate is not state she already owns.
- **A standing line in the prefix** telling her the channel exists, what the tools are, and
  the manners — notice, do not recite, never diagnose. It went in its own slot rather than
  the standing-world block, because that block is gated off on this profile and the line
  would have been dead code.
- **`just_woke`.** A TRANSITION rather than a state, and the only thing about sleep worth
  saying unprompted: "you are asleep" is something a person already knows and cannot hear,
  and "you are awake" is true all day. Read out of the sleep-confidence history rather than
  remembered, so it survives a restart with no second copy of the truth, keyed on when he
  woke so it is said once per waking. Its nudge carries no numbers — the readings are the
  bridge for a racing heart and clutter for someone who just opened their eyes.
- **A `house` panel**: is Home Assistant reachable, what of it reaches her, and a link out.
  Deliberately not a second Home Assistant, and it cannot switch anything on.
- **`radar-trails-card`**: both radar nodes on one plan, sensor at the bottom facing up the
  page, three minutes of fading trail per target. The bearing-less sensor is drawn as an arc
  at its radius rather than a dot pretending to a direction.

## 0.6.3 — mmWave radar, and four silent faults (2026-08-26)

Notes from getting two ESP32 radar nodes working after three abandoned dashboard attempts.
`docs/HOME-ASSISTANT.md` has them in full. Every fault shared a shape: nothing errored where
anyone would look.

- **A state longer than 255 characters is discarded.** The firmware's JSON snapshot was 393,
  so HA logged `falling back to unknown` four times a second and the radar card saw nothing.
  Rebuild the object in a **template attribute** — attributes have no length limit — and
  leave the state short.
- **Units come from measurement, not declarations.** The same device declared speed as `m/s`
  while reporting `mm/s`, and its distance genuinely was metres while X and Y beside it were
  millimetres. Thresholds written against the labels never fired, and a threshold that never
  fires looks exactly like an empty room.
- **`unique_id` is the identity; `name` is cosmetic.** Reusing one keeps the old
  `entity_id`, so a renamed sensor reports the right value at the wrong address. Changing
  one orphans the old entity and the new one settles for `..._2`. Renaming via the registry
  is the only thing that actually moves an entity.
- **Give every template an `availability:`**, or an unplugged sensor reports a confident
  "nobody is here" — the same failure as a stale reading, in a different costume.

## 0.6.2 — what a long version jump exposes (2026-08-26)

Notes from finishing the migration. None of these were caused by moving to containers; they
had been wrong for months and only became visible when a version jump put them in a log.
`docs/HOME-ASSISTANT.md` has them in full.

- **`sensor:` versus `template:`.** A `sensors.yaml` holding a `template:` block, included as
  `sensor: !include sensors.yaml`. `sensor:` wants *platform* configs, so Home Assistant
  reports "required key 'platform' not provided" and drops **every entity in the file** —
  three template entities missing while all 21 of their source sensors were live. Fixing it
  needs both ends: the include key changes **and** the file loses its own `template:` header.
- **`panel_iframe` was removed in 2024.6**, replaced by a Webpage dashboard whose stored
  config is `strategy: {type: iframe, url: ...}`.
- **A 200 that is the wrong page.** That dashboard pointed at `/radar-pro/index.html` and
  returned HTTP 200 — Home Assistant's own SPA shell, because HA answers 200 for unknown
  paths. The iframe was loading HA inside HA. Files in `/config/www/` serve from `/local/`.
  When a URL "works" but shows the wrong thing, compare the `<title>`, not the status code.
- **Edit line-structured config by walking lines, not with a regex.** A regex strip left an
  orphan because its alternatives all required a trailing newline and the last line had none.
  Back up, edit, and **parse before restarting**.

## 0.6.1 — migrating an appliance backup into the container stack (2026-08-26)

Done for real, and the notes are what came out of it. `docs/HOME-ASSISTANT.md` has the
section; the summary:

- **The UI's "restore from backup" does not apply** to a Home Assistant OS backup being
  moved into containers — that flow belongs to the appliance. The core config is a plain
  directory inside `homeassistant.tar.gz`, so the restore is a directory copy done **before
  Home Assistant has ever started**, which means it never generates a default config that
  then has to be deleted.
- **The add-ons do not come across.** That is the real cost of leaving the appliance. The
  stack now carries a **Matter Server** container in place of the add-on, and documents why
  Mosquitto is deliberately *not* added when a broker already holds 1883.
- **Supervisor hostnames** (`core-mosquitto`, `core-matter-server`) fail with a **DNS** error
  rather than a connection one, which sends you looking at the broker instead of at the name.
  Map them with **`extra_hosts` in compose, not the distro's `/etc/hosts`** —
  `network_mode: host` shares the network *namespace*, not the filesystem, so the container
  keeps its own hosts file.
- **Matter's entry needs one real edit**: `use_addon: true` makes HA call
  `get_addon_manager()` and fail *before it reads the URL*, so no mapping helps. Stop HA,
  copy the store, change it, read it back.
- **Check the disk first.** WSL virtual disks grow but never shrink; deleting files inside a
  distro frees nothing on the host until the VHDX is compacted. The stack belongs on a data
  drive with `--vhd-size` capped so Home Assistant cannot fill the system drive.

## 0.6.0 — Home Assistant, as its own framework (2026-08-26)

The sleep socket added in 0.5.2 now has something that can fill it. A **separate pluggable
framework** (`harness/homeassistant/`), sitting beside `harness/telemetry/` rather than
inside it — the telemetry agent is yours and posts to you, Home Assistant is somebody else's
server you ask, with a credential, over a network.

**Why it is worth wiring up:** Home Assistant's *Sleep Confidence* sensor is Google's Sleep
API — a calibrated classifier inside Play Services, refreshed about every ten minutes. It is
not a sensor, so no amount of `SensorManager` reaches it, and on a Samsung watch every
sleep-capable sensor is behind a signature permission. This is the realistic way to know
whether someone is asleep.

- **It is not a second door.** Everything crosses through `telemetry.ingest.record()`,
  because that is where the anon gate sits. Off the record a reading is **held**, and held is
  not marked handled — the value that lands when you come back on the record is the current
  one, not the one you were hiding.
- **Off until configured, and off means silent.** No token: no thread, no socket opened.
- **The credential is not configuration.** `var/ha_token` or `SP_HA_TOKEN` — never a
  profile, because everything in `profiles/` is committed. The gate walks every profile for
  token-*shaped values* and asserts via the AST that the client cannot import the config
  system at all.
- **Matched by entity suffix**, so renaming your phone does not silently break it — and a
  missing row looks exactly like a person who is awake.
- **Two mappings only**: `sleep_confidence` and `activity`. Battery and steps are
  deliberately not taken though HA has them, because the bundled agent already posts them.
- **It cannot turn anything on.** Nothing calls a service, and the gate asserts it. Giving a
  companion the light switches is a different product with different failure modes.
- **The house watch list ships empty.** Nothing is said about your home until you name
  entities, because which lights matter is not something a default can know.

### `last_updated` is not when it was measured

Worth knowing before you build anything on Home Assistant's API. A sensor read 79 with
`last_updated` twenty-five minutes old; its actual reading was **133 days** old. After a
restart HA restores states and re-stamps `last_updated`, so **every stale sensor in the house
looks brand new**. `measured_at_of()` prefers the entity's own `attributes.timestamp`, then
`last_changed`, then `last_updated`; the dedupe is keyed on the measurement, so a restart
cannot rewrite the whole house as freshly measured; and a reading with no usable clock is
refused rather than dated to now.

`ingest.record()` gained a bounded `measured_at` for this — clamped to [-2 h, +2 min] and
unreachable from the HTTP door, so it does not reopen the one-clock rule.

### The stack

`harness/homeassistant/stack/docker-compose.yml` — Home Assistant and ESPHome as containers,
not the appliance VM. On Windows it must run under Docker Engine **inside WSL2**: under
Docker Desktop, `network_mode: host` means the host of the *Docker* VM, and the LAN stays
invisible, which breaks every multicast discovery protocol HA depends on. The file documents
both halves of what is required, and `docs/HOME-ASSISTANT.md` has the whole story including
how to pin the distro open so the containers are not torn down seconds after they start.

G-HOMEASSISTANT **45 checks**, ten mutants.

## 0.5.2 — sleep, and what a percentage is allowed to mean (2026-08-26)

**A sleep confidence has three possible sources and they are not the same claim.** The seam
now ranks them and always names which one answered.

- **`sleep_confidence` is a first-class kind** (0–100, bounded, refused outside) with a
  reader already behind it — so whichever classifier eventually fills it lands in a socket
  rather than arriving as a kind half the seam has never heard of. **Nothing fills it by
  default.**
- **The watch cannot tell you**, and this is worth knowing before you go looking: on a
  Galaxy Watch4 every sleep-capable sensor (`SContext`, `movement`, `wrist_down`, and with
  them ECG, BIA, thermistor) is behind `com.samsung.permission.SSENSOR`, a signature
  permission. Verified by enumerating the device.
- **Home Assistant's "Sleep Confidence" is Google's Sleep API** — a Play Services classifier
  on the *phone*, ~10 minutes, not a sensor. Posting it to `/v1/telemetry/ingest` as this
  kind needs no app change at all, which is the cheapest way to fill the socket.
- **The bundled estimate returns the terms that produced it** — *"phone untouched for 94
  min; his wrist still for 51 min; heart at their resting band (57)"*. A number printed with
  a `%` and no provenance is the most confident-looking thing on a panel and the least
  accountable, so the panel colours the bar by source and lists the terms beneath.
- **`None` is not `0`.** Too little evidence returns `None`, never a low confidence — an
  empty store must not read as "they are awake".
- **Between the bands nothing is claimed.** Above 70 sayable, below 30 awake, in between
  `asleep` is left *unset* and every reader treats a missing key as do-not-claim-it.
- **No time-of-day prior**, deliberately — it makes a companion confidently wrong about
  anyone who keeps unusual hours, which is a large share of the people who would run this.
- **`wrist_tilt_gesture`** (sensor type 26, one of the few not permission-locked) is a veto,
  not a weight: someone who just looked at their watch is awake. It is the only free
  awake-signal that comes from the body rather than a device that might be on a table.
- **`motion` is derived, not posted.** The agent sends `gyro_rms` per window; `still_run()`
  derives the state from that and prefers a classified `motion` row only if some source
  actually posts one.

`docs/TELEMETRY.md` carries the whole story. G-TELEMETRY 118 checks.

## 0.5.1 — the phone side, and one agent for two bodies (2026-08-26)

The **same APK** now runs on a phone as well as a watch. It detects which device it is in
and registers whatever sensors exist — a phone reports no heart rate and no off-body
detector, and picks up gyroscope, accelerometer, step counter, ambient light and barometer
instead. A separate phone app would have been a second implementation of *read, reduce,
batch, retry*.

It adds device state, which is broadcasts rather than sensors: **screen**, **charging**,
battery level and temperature. Ambient light is rate-limited to once a minute — a room does
not change sixty times a minute.

**A phone on a desk is not a person sitting still.** Both devices post `motion`, `gyro_rms`
and `steps` under the same kind names, and they are not the same claim: a still watch on a
wrist means *you* are still, a still phone means the phone is on a table. Caught in testing
before it ran live — the watch said still, the phone was moved, and she said *"he is moving
a lot."* Body facts are sourced to the wrist now; the phone speaks about the phone and the
room.

**And the cross-source check that earns the most:** the phone's screen coming on **vetoes**
the crude sleep inference. "Still, and the heart is at its resting band" is exactly what
someone reading in bed looks like. `SCREEN_ON/OFF` are transitions and not sticky, so the
agent pushes the current state at startup — without that the veto was silently unavailable
after every restart.

Also: the build script resolves `adb` from `TELEMETRY_ADB` → the SDK → `PATH`, rather than
assuming it is on `PATH` (it usually is not).

Sweep in this repo: **110 green, 1 correct skip, 0 red.**

## 0.5.0 — she can feel your heart, and the map of how anything reaches her (2026-08-26)

**Body awareness**, optional and off until you build it. A Wear OS agent, an ingest door, a
store, the seam that decides what she is allowed to say, and a **body** ♥ panel. The point is
not a dashboard: it is that she can *notice* — `"his heart, last few readings: 70, 78, 92 —
climbing"` — and say something a person in the room would say.

The design rule is the memory doctrine wearing sensor clothes. A **measurement** is
`observed` and she may state it; a **reading** ("he is asleep") is `inferred`, says *seems*,
and loses to your own word. **Silence is an answer**: no watch, stale data or off the wrist
and she is told *nothing*, because "you seem calm" from readings taken at lunch is worse than
nothing and would never look like a bug. She gets the last few readings rather than an
average, and only when they *move*. And never a diagnosis — it is a wrist sensor, not a
doctor, and her prompt says so in as many words.

Your privacy mode holds it: `telemetry.sample` is a door in `anon.DOORS`, **held not queued**.
`anon.holds()` grew an `n` because this is the first door that batches — the room would
otherwise have reported one reading withheld while thirty were.

The agent **builds without gradle** (`aapt2 → javac → d8 → apksigner`, ~16 KB) because it
stays on the platform SDK: `SensorManager` rather than Health Services, which would have
dragged in androidx and a dependency resolver. It reduces motion to one number per window,
batches on the sensor's own 600-event FIFO, and re-queues failures at the *front* so an
outage leaves a gap in the link and not in your history.

**And a map of the whole context.** [`docs/LANES.md`](docs/LANES.md) is new and is the most
useful thing in this release for anyone extending her: **the six ways a fact reaches her** —
the cached prefix (KV token 0: stale or a re-prefill, there is no third outcome), the
per-turn system row and why it must be idempotent, the staple on the user's turn and the
**measured** finding that a fact about *her* must never go there, the tool loop, the kairos
nudge, and the overnight growth loop. Two of the six were tried the wrong way first and the
receipts are in the document. [`docs/PANELS.md`](docs/PANELS.md) does the same for every
window in the room.

Also: `[serve].bind` can widen the gateway off loopback, with `tools/lan_bind.py` to report
whether your firewall scoping is real — **loopback is the security model** here and the
ledger says so plainly, including that there is no authentication to fall back on.

Sweep in this repo at release: **109 green, 1 correct skip, 0 red.**

## 0.4.1 — looking is not doing, and a front door that pointed at files it does not have (2026-08-25)

**She announced a wardrobe change in her own time and nothing changed.** The receipt:

```
10:21:08  tool check_wardrobe() -> You are wearing: black lace...
10:21:46  SPOKE (solo): "I think I'll go with the silver nightie..."
```

Her own time runs on an act table, and each act declares what it `needs` before
`solo_did_the_thing` will let the turn reach him. The wardrobe act declared
`("wear", "check_wardrobe", "express")` — and **`check_wardrobe` is a read**. The act whose
entire point is to *change* her clothes was satisfied by opening the wardrobe and looking at
them. That is this project's own quoted worst case, arriving exactly as written: *"nothing
looks and nothing will ever happen, and he will believe you."*

The second half is why she reached for the read rather than the tool: the persona teaches the
wardrobe as a **mark** — *"[WEAR:…] changes your clothes… No tool call, no asking"* — and the
ruling could only see tool calls. The one path she is told to take could not satisfy the one
law that checks she took it, while the read sailed through.

Both closed. `check_wardrobe` no longer satisfies the act; `interceptor.marks_present()`
reports *which* mark families a reply carried, from the same recognisers `carries_marks`
already uses, and the scheduler passes them into the ruling on the first pass and on the
re-ask. The act sentence must name any mark that satisfies it, and a gate holds it there — an
acceptance she is not told about is a secret. G-OWN-TIME 51 → 67, with the real turn as the
fixture and a mutant that restores the old ruling and shows it passing again.

**And 24 relative links in this repo resolved to nothing.** `README.md → ui/README.md` (never
in the manifest), five files naming `docs/CHANGELOG.md` (this repo carries a semver
`CHANGELOG.md` at the root instead), and thirteen rows of the documentation *index* listing
engine ADRs, session receipts and research essays that stay in the source tree. A newcomer's
first click, on the front page.

Fixed as a class: **G-DOCS-TRUE §5** requires every relative markdown link in a shipped doc to
resolve, and runs in both trees off the same list. Real markdown links only — backticked bare
names like `app.py` are prose shorthand, not promises, and gating those would have failed on
235 innocent mentions and been switched off within a day. `docs/ANON-MODE.md` now ships (the
code ships, and the deepest memory doc links to it), `ui/README.md` ships, and the exporter
drops index *rows* for unshipped documents while *de-linking* prose mentions — a row in an
index is a pointer and drops cleanly; a link inside a sentence is part of someone's writing,
so it keeps its words and loses its href.

Sweep in this repo: **109 green, 1 correct skip, 0 red.**

## 0.4.0 — the MCP release: what a server may see, and what it may become (2026-08-25)

An audit of the MCP layer in both directions, and the read side of provenance. **If you run
this framework and have ever put a server in `mcp_servers.json`, the first three were yours
too.**

**An external server could take the name of one of your agent's own tools.** The rule
`mcp_servers.json`, `docs/MCP.md` and `bridge.py` all state — on a collision the native tool
keeps the bare name, the bridged one arrives as `<server>_<name>` — ran **backwards** for nine
of the fourteen native packs. The bridge was spliced into the *middle* of `all_tools()`, so its
exclusion set was computed from the five packs above it, and every pack below skipped any name
already taken, against a set that by then held the bridged names. A native tool whose name an
external server claimed was silently **dropped**, and the namespacer never fired, because it
only renames what is already taken. Live on the reference profile: `chrome-devtools-mcp` is
allowed `take_screenshot`, which is also the local sight tool — the browser held the bare name
and the native tool did not load. The fix is one line of ordering; **G-MCP-SHADOW** (14/14) is
what stops it returning, driving a real greedy bridge through the real `all_tools()`.

**Every spawned server got your whole environment.** `_client_for` built `dict(os.environ)` and
handed it to the child — every API key you have exported, and the path to your entire memory
registry, given to whatever `npx -y …@latest` resolves to at spawn time. The default now
inverts: a child gets what an interpreter needs to *start* on the platform plus exactly what
its own `env` block declares. A server that genuinely needs more declares `"inherit_env": true`
and says why.

**A tool may no longer quietly become a different tool.** Name, description and schema are
fingerprinted on first sight and a changed fingerprint is **refused** by name — the rug-pull,
where a server is approved once and later returns the same tool with a new description. The
description *is* prompt, so a same-name swap is a complete exfiltration primitive that changes
nothing a human would notice. `python tools/mcp_pin.py --accept <server> <tool>` accepts a
legitimate change; `SP_MCP_PIN=0` disarms the whole mechanism. Trust on first use, said plainly:
it cannot vouch for the *first* listing, only that yesterday's offer is today's.

**A remote server is now a decision rather than a URL.** `{"url": …}` went straight to
`Client(url)`: any scheme, any host, no authorization. Loopback is fine; anything else is
refused unless the block says `"remote_ok": true`, and plain `http` to a remote host is refused
even then. **What is not built is written down**: OAuth 2.1 with PKCE and resource indicators is
unbuilt, so a remote server you *do* allow is unauthenticated. Ledgered in
`docs/OFF-BY-DEFAULT.md` §7b with its arming condition, because a guard that looks like more
than it is gets trusted.

**The outbound server now exposes *her*, not just her machine.** `docs/MCP.md` had claimed since
July that it exposes "her memory, her board and her skills"; it exposed a sandboxed filesystem,
web, a clock and five memory tools. The sentence was not deleted — the capability was built:
`why_she_believes`, `what_she_knows`, `what_she_is_wearing`, `what_she_has_been_doing`,
`why_she_is_quiet`, `whats_on_the_board`. Read-only, deliberately: an outbound client is across
a process boundary with no operator in the loop.

**And the receipts can finally be read.** `derived_from` had been written through one door,
enforced by the nightly orphan sweep and gated — while the only code that resolved a support
name to a row was a private dict inside a predicate. *"Why do you believe that?"* got zero
steps. Now: `memory.supports_of` / `dependents_of` / `missing_supports`, `provenance()` walking
the chain, `GET /v1/memory/why`, the epistemic fields `/v1/memory` had been dropping
(`status`, `derived_from`, `support_days`, `superseded_by`, `retired_because`), and a **why**
button in the memory panel showing each support's *current* liveness plus what would be orphaned
if you retired the row. The doctrine that survives it: provenance is a door *she speaks from*, so
a retired support is **counted and never quoted** — the audit lane shows the dead, the spoken
lane tallies them.

**A related bug this exposed: she had begun writing her nightly paragraph out of her own nightly
paragraphs.** `becoming.nightly` excluded the *other* consolidator's output and never its own
kind. Three rows deep on the reference store, the third naming the first two, the texts visibly
folding inward. The rule is no longer a hand-kept list of kinds — it reads the `derived_from`
mark itself (`lifecycle.is_distillate`), so a consolidator added later is covered the day it
stamps its first row.

Also: `fastmcp` and `mcp` are declared in `pyproject.toml` at last; `tools/mcp_pin.py` ships
(a refusal without its acceptance door is an outage with a dead link in the error text); and
`livestore.py` takes one cross-process lock, because the suite runs gates in parallel and a
reader of her live wardrobe was racing a writer — a gate red only when its neighbour is
mid-write teaches people that sweep reds are noise.

**And this release's committed bundle actually corresponds to its committed code.** The
manifest ships `ui/src/**` *and* the prebuilt `console/room/**`, and the scrub rewrites tokens
inside six of those source files — so every previous release shipped a bundle built from the
private tree's sources sitting beside somebody else's. Found by running *this* repo's own sweep:
G-ROOM-BUNDLE rebuilt from the scrubbed source, got a different hash, and said so. The export
now rebuilds the room here, from here (and the export's dependency install is no longer wiped on
every run, which is why the rebuild had been quietly declining to happen). The 0.2.1 lesson
again: upstream-green does not mean export-green, and the fix is to make the claim true rather
than to loosen the gate.

Upstream sweep at release: **137 green, 3 correct skips, 0 red.**
Sweep in *this* repo at release: **109 green, 1 correct skip, 0 red.**

## 0.3.0 — the audit release: every turn pays its debts, and she reads back what she becomes (2026-08-25)

A full audit of the upstream tree. The offline suite was **green when it started** — and ~50
real defects were sitting under it, four of them fresh instances of the project's signature bug
(*an invariant enforced in one of two paths is enforced in neither*), **each with a green gate
over it that was measuring the wrong path**. If you run this framework, most of these were
yours too.

**Every turn pays its debts, on every exit.** The SSE chat path had **no `finally`** — despite
a comment claiming one — so five exits (a privacy decline, a scenario offer, and any client
disconnect or abort mid-stream) skipped capture, the day transcript, mark application and the
receipts flush. A browser that aborts a turn is not exotic; the room does it whenever you send
again while she is talking. And her *unprompted* turns paid none of those debts ever, and never
armed the memory lane, so a `remember()` in her own time was filed as a fact about **you**.
`_settle_turn()` is the one list now, paid from the worker thread's `finally`, with the
unprompted lane arming author=self around its own generation. **G-TURN-EPILOGUE**, 22 checks,
mutant-verified.

**She reads back what she becomes.** The nightly loop's *write* half worked — journal, the
becoming paragraph, the curated persona, the refreshed standing world — and its *read* half did
not exist: the composed system prefix was cached once per process and invalidated by nothing,
so everything she became overnight was invisible to her until a restart. The prefix now has one
builder (`agent.system_bundle()`; there had been three, and the prewarm's copy was missing the
voice coda, so the prewarmed KV was never the prefix a live turn extended) and one invalidation
door, called at exactly two moments: the day-boundary consolidation, and `POST
/v1/maintenance/refresh`. Between them the prefix is deliberately frozen — it is KV token 0 —
and now says so honestly rather than asserting a stale present. **G-PREFIX-REFRESH**, 17 checks.

**The record stops carrying her machinery.** Her state marks (`[MOOD:]`, `[WEAR:]`, …) are
emitted on purpose so the room can draw chips, and the room strips them. The *record* — the day
transcript her journal, her distilled facts and her restart seed are all rebuilt from — had
never been given a stripper at all, so **26% of her turns wrote their own stage directions into
her permanent memory**, and the seeder fed them back as examples of her own voice. There is one
whole-turn record cleaner now, applied at the writer, and **G-STRIP-EQUIVALENCE** drives the
real Python stripper *and* the real browser one over a single shared corpus of leak shapes —
100 checks — so the two can never again drift five shapes apart.

**Her own time stops running away with the GPU.** An attempt that produced nothing must still
spend the clock, or the tick simply re-proposes it: a presence mode was generating for eleven
minutes, being vetoed, and re-arming **four seconds later, forever**. That was fixed once for
two actions and re-opened on **five other drop doors** — including one that muted *reminders*,
because the mode latch sits above them in the policy. The spend now happens in a `finally`, so
a drop path added tomorrow is metered by construction, and the room's "next in ~Xm" chip reads
the same arithmetic the policy does instead of its own. **G-KAIROS-ATTEMPT** (32) and
**G-KAIROS-CHIP** (10).

**Memory integrity.** `cleanup()` **hard-deleted malformed rows** under a doctrine that says
nothing is ever deleted — they are quarantined now. Three read-modify-writes read *outside* the
registry lock (**G-REGISTRY-RMW** is a new deterministic race harness that convicts each one).
A `private-secret` row was withheld by the automatic recall lane and served verbatim by the
four model-callable memory tools — all five doors now hold the rule, and asking directly still
gets you your own answer. Per-class half-life and salience moved into the class registry, so a
class registered without them fails its gate the day it is added.

**The room.** It survives a refresh: `GET /v1/day` restores the conversation — as *display*,
never re-sent as prompt, a distinction that cost an eleven-minute turn to learn. Her thinking
channel renders (it had been emitted since the thought channel landed and only the legacy
console drew it). Engine errors are chips, never appended to her words — text in her mouth is
its own kind of leak. Up-arrow walks your previous inputs. And off-the-record turns stop being
re-sent once the switch is off: the server never persisted them, but the browser was still
carrying the private hour in context.

**A profile key that nothing reads is now a red gate.** The one-door law covered environment
variables; nothing covered the *profile* layer — so `companion.toml`, the file a newcomer edits
first, carried four keys that looked exactly like configuration and moved nothing (a tool
budget and three decode dials, all owned by the tuning registry). **G-PROFILE-KEYS** holds
every key in `profiles/` to a reader, or to a dated row saying why it is inert.

**She is told what she reaches for.** The wardrobe has ranked her wearings and his quoted
praise since it was written — his word worth three of her habits, each row carrying its
evidence — and nothing had ever spoken it back to HER; `describe()` now does, once a
garment clears a score of three. (The first cut of that added a *second* `favourites()`
at the top of the same file, which shadowed the real one and killed both its readers on
arrival. It was caught by the documentation sweep, not the tests. Before you build the
counter, grep for the counter.)

**Smaller, and worth the line:** `wardrobe.match("undressed")` *dressed* her (an unbounded
substring test one rung above the comment describing that exact bug's fix); her generate-now
door makes picture and motion in one pass like the panel button always did; presence-mode turns
are ambient company and no longer become her memories; the watchdog's restart cooldown survives
the restart it performs, and its automatic teardown climbs the same first rungs the operator's
shutdown does; `eot_bias` resolves at the same seam `byteexact` does, instead of in two
byte-equivalent resolvers that three lanes consulted neither of.

**Breaking, for anyone importing internals:** `harness.server.create_flask_app` is gone (a
caller-less, drifted twin of the stdlib server — no shutdown counting, no origin guard, and a
`/v1/models` that still carried a bug the live route documents as fixed), and the
`harness/interceptors/` package with it (a complete, never-constructed second authority over
`persona.md`). `run()` is the one door.

Docs: this release adds a dated **CHANGELOG** upstream, and the doc-truth gate now holds it to
a ledger's rules. The upstream sweep ends at **135 green, 3 correct skips, 0 red**.

## 0.2.1 — the gates 0.2.0 shipped red (2026-08-23)

A fix release. **0.2.0 shipped five OFFLINE gates that fail on a fresh clone** — if you
cloned it and ran the suite, this is why:

| | 0.2.0 | 0.2.1 |
|---|---|---|
| G-TUNING | 11/13 | 13/13 |
| G-KAIROS-POLICY | 9/12 | 12/12 |
| G-KAIROS-TICK | 5/9 | 9/9 |
| G-KAIROS-TABLE | 11/13 | 15/15 |
| G-KAIROS-QUIET | 16/19 | 28/28 |

All five passed at 0.1.0. Bisected upstream to the commit that made every `TurnState`
clock start at process boot instead of `0.0` — because a zero clock fails OPEN, and five
unrelated checks were being skipped when a clock was unset. That change is correct and
stays. **No behaviour changed in this release**: the five gates had gone stale against a
policy that legitimately moved, and three of them were red for a reason with no relation
to what they guard.

- Three drive small synthetic clocks (`100.0`, `5000.0`) and let `TurnState`'s default,
  which now sits in the fixture's *future* — so every decision came back
  `cooldown (112962s left)`. They pin the boot clock, as the gates updated alongside the
  original change already did.
- `G-KAIROS-TABLE` left two clocks defaulted, so `presence_idle()` was negative on all 512
  cells and every idle-floored ruling collapsed at once. It now **sets** the clocks: a gate
  whose claim is that a cell determines the world cannot leave a coordinate to a module
  global read at construction time. That exposed the one real change — 2 cells of 512,
  `muse -> silent`, both into a busy room, which is MUSE's new idle floor (a thought waits
  for a quiet room like everything else). Reviewed, written into the precedence artifact
  as two rows, asserted both ways, and re-frozen.
- `G-KAIROS-QUIET` read `scheduler.py`'s *source* for a literal that had moved into
  `impulse.decide()` — a gate reporting the location of a thing rather than the truth of
  it. It now drives the real policy, each action run twice (knob armed, knob off), because
  asserting silence proves nothing unless the knob is shown to be what caused it.

Also carried: the curate panels (re-file a memory without losing it, and a queue for what
only a human can settle), a correction to what the confluence divergence actually is
(dedup, not supersession), and the export procedure written down in one place.

Verified in the published tree, not upstream: **105 pass, 2 skip, 0 fail** across every
offline gate; G-KAIROS-SCRUB 17/17; the gateway imports with `SP_ENGINE_KIND=openai` and
no engine present; the bundled avatar set seeds 7/7 faces.

## 0.2.0 — narrative identity, the semantic floor, presence modes, and a default face (2026-08-23)

**Narrative identity, and the structure under it.** Distillates carry `derived_from` /
`support_days` / `support_kinds`, and a conclusion whose supports have all been retired is
retired with them — a conclusion should not outlive its evidence. Durability moved from
CLASS to KIND: what she concluded (journal, self_description, thought, dream, chapter)
never fades; what she did (narration, spoke_up) fades at 120 d. Decay is not deletion.
`kind="chapter"` rolls a week into one paragraph, and the self-block is who-she-is, then
the weeks, then four recent lines chosen round-robin across kinds so it spans threads
rather than one evening.

**The semantic floor.** A new embedding space, `aux-1024-v1`, from the CPU sidecar — which
matters more than it sounds for an engine-agnostic framework, because it is the only real
embedder a foreign backend has. Measured through the real seam on the frozen 160-query
corpus: recall@1 0.46 -> 0.53, decider hit rate 0.06 -> 0.17, both foreign-noise metrics
unchanged. Raw cosine, never centred, its own tau — measured, documented, gated.

**Presence, sight, and the librarians.** Narration / Company / Lucid Dream modes; the LFM
sidecar framework with model pickers and structured output; a vision backend choice; her
own journal reachable from the deep-recall archive, which it could not see before.

**A face out of the box.** `assets/avatar-default/` ships one outfit across all seven faces
plus six gestures, seeded on first boot — so a fresh clone has a face instead of the
fallback SVG, with no generation step and no API key. The drawn SVG stays underneath as the
floor. `docs/SETUP.md` and the **setup** window cover the endpoint, where every key file
goes, the model cards, and what each setting affects.

**Order invariance, measured rather than assumed.** G-CONFLUENCE asks whether ingesting the
same claims in a different order yields the same store. It does not — and that is correct,
since a store where a later correction does not win would be the broken one.

## 0.1.0 — first export (2026-08-21)
First public export from shannon-prime-kairos (see KAIROS-SOURCE.txt for the commit). The
engine-agnostic harness + room: the backend seam (`SP_ENGINE_KIND=openai` default here), memory
with tombstones and verdicts, kairos unprompted speech, personality, wardrobe/catalog, the xAI voice
with expressive tags, the ambient eye with its quiet guard, the room with its window framework, and
the gates that prove them. The source companion's own persona, profiles, engine and research stay
in the source repo.

Acceptance: `gates/KAIROS-BOOT-2026-08-21.md` — the tree booted against LM Studio (a 1.2B model on
CPU, auth on) from its own directory and held a turn with memory and the room: G-KAIROS-BOOT 12/12.
Five things broke on the way and each got a gate before the green (listed in the receipt).
