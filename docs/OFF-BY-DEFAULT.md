---
type: ledger
title: "OFF-BY-DEFAULT — what is built, gated, and not running, and what would arm it"
date: 2026-07-30
status: LIVE DOCUMENT — every knob that ships off gets a row here, in the same commit that adds it
---

# docs/OFF-BY-DEFAULT.md

AGENTS.md §0 names this repo's signature bug: an invariant enforced in one of two paths is
enforced in neither. It has a quieter sibling, and the 2026-07-30 audit found **five** instances
of it at once — `invariance.py`, `narrative.py`, `task_loop.py`, `person.silences()`, and the
sandboxed `coding.*` tools were all **fully built, fully gated, and wired to nothing**. Green
suites, months of them, over code no live path could reach.

The cure for that is not "turn everything on". Several of the things below are off for good
reasons, and one of them is off because the measurement said so. The cure is that **being off
must be a recorded decision with an expiry condition, not a state something drifts into**.

So: every knob that ships off gets a row here, and every row names the specific evidence that
would arm it. A row whose "what would arm it" is vague is a row that will never be revisited —
if you cannot say what would change your mind, you have not made a decision, you have deferred
one.

`harness_tests/g_offledger.py` holds this file to the code in **both directions**: every
default-off knob in `serve.py` has a row here, and every row here names a knob that exists and a
gate file that exists. Neither can drift without a red gate.

---

## ARMED — what came out of the dark, when, and what to watch

Kept here rather than deleted. A ledger that only ever grows is a list of excuses; the useful
thing is the record of what graduated, so the *next* arming decision has precedent. These rows
are no longer "off", so they are deliberately not §-headed with their knob name — `G-OFFLEDGER`
asserts that no ledger section describes a knob that is actually ON, and it caught exactly that
the moment these three flipped.

**Armed 2026-10-21, operator's call, live profile `companion` (off in code, in `serve.py`'s default, and in `sp`):**

| Knob | What it does now | Watch for |
|---|---|---|
| `SP_CONSULT` (`[consult].enabled`) | Her `consult` tool: one self-contained question to Claude (`harness/skills/consult.py`), answer back with research's provenance line, a receipt in `var/consult/` per call, refused at call time off the record, in a roleplay scene, in an intimate presence mode, and in her own time when `consult.own_time` is off. Arming condition, met 2026-10-21: a Claude key on file (`var/secrets/claude.txt`) and the operator's say-so; without the key the tool is absent. Gate: `harness_tests/g_consult.py`. | What she actually sends: the receipts carry the question, and it must stand alone (no names, no private detail). The cost: uncapped by design, so watch `usage` in the receipts. A fact from an answer reappearing as "you told me". |

**Armed 2026-10-29, operator's call, live profile `companion` (off in code and in `sp`):**

| Knob | What it does now | Watch for |
|---|---|---|
| `[lfm3].enabled` | `serve.py` starts two CPU-only llama-server doors (`-ngl 0`): LFM3-Audio on :8813 (her ears and the `lfm3` voice) and LFM3-1.7B chat on :8814 (an option for `aux.chat_model`, not the default). Receipt `docs/bench/2026-10-29-lfm3-spike.md`; gates G-LFM3-DOORS, G-LFM3. **Disarm: `enabled = false`** (or remove the table); a missing gguf is named in the boot line and the doors stay down. | The doors are not children of the stack, so a stack stop leaves them running by design; a second llama-server on :8813/:8814 is a stale one. CPU contention with the model's host threads during a spoken reply. |

**Armed 2026-10-20, operator's call, live profile `companion` (recorded 2026-10-20, off in `sp`):**

| Knob | What it does now | Watch for |
|---|---|---|
| `attn_split` | Decode attention runs split-K (flash-decoding): blocks across KV head x position chunk, each K/V row read once for every query head that shares it, a parallel softmax, a per-head combine. Receipt `docs/BENCH-2026-10-20-split-k-decode-attention.md`: parity relL2 <= 1.9e-06 at 4.2k and 9k (1.4e-06 with the ring armed); decode 36.6 -> 32.8 ms/token at 4.2k and 63.2 -> 55.1 at 9k. | A `SPLIT-K declined` or `SPLIT-K LAUNCH FAILED` line in daemon.log (the first means the tiled kernel is serving that shape; the second means output is invalid). Greedy output differs from the tiled kernel's at near-tie words, by design. `attn_split = 2` re-runs the parity live. |
| `moe_overlap_prefill` | The batched prefill copies its missed experts on the second stream while the experts before them compute (the decode pipeline, for n_tok > 1). Receipt `docs/BENCH-2026-10-20-apex-break-even-and-prefill-profile.md`: 4.2k prefill 16.43 -> 13.95 s, 5k one-shot 21.4 -> 18.0 s, output byte-identical in 27 runs. | Her `BATCH-PREFILL-CONT` timings in daemon.log should drop ~15%; the prefix snapshot capture must still complete; any `gemma4-MoE` fault in a prefill. |
| `attn_prefill_gemm` | Prefill attention runs as S = QK^T (batched fp16 GEMM), a masked fp32 softmax, then O = PV, per block of queries and per KV head, on all three prefill paths. Receipt `docs/BENCH-2026-10-20-prefill-gemm-attention.md`: 4.2k prefill 13.79 -> 6.49 s, 9k with the ring 40.7 -> 13.6 s; parity relL2 <= 5.7e-04. | `PREFILL GEMM ATTN declined` or `cublas failed` in daemon.log; `(tight)` VRAM budget lines (+~90 MB of scratch); her `BATCH-PREFILL-CONT` timings; the prefix snapshot capture completing. `attn_prefill_gemm = 2` re-runs parity live. |
| `dequant_h8` | The prefill weight GEMMs dequantise Q4 -> fp16 eight weights per thread (armed 2026-10-21). Receipt: the dequant section of `docs/BENCH-2026-10-20-prefill-gemm-attention.md`: 4.2k prefill 6.40 -> 5.95 s; bitwise parity 0 of 2.69e11 weights differ. | Bit-identical by construction, so her output must not change; `dequant_h8 = 2` re-runs the bitwise check live. |
| `moe_pf_lane` | Batched-prefill misses evict only from the top 256 expert-cache slots (armed 2026-10-21), so what decode warmed survives a long prefill. The lane section of `docs/BENCH-2026-10-20-prefill-gemm-attention.md`: 4.2k prefill 5.96 -> 5.40 s, the decode after it 34.3 -> 26.8 ms/token, output identical. | Her `BATCH-PREFILL-CONT` timings and the first tokens/s after a long turn; output must not change. |

**Armed 2026-08-29, the written condition met (audit night):**

| Knob | What it does now | Watch for |
|---|---|---|
| `silence_answer` | When he asks a what-have-I-gone-quiet-about-shaped question, she may answer from the attention ledger — which dimensions of his life have gone quiet, with the evidence floors (two attended days of span, never sub-day cadence, corroboration bar) deciding what counts. Armed with the read-first receipt: against the live store every probe answered SILENCE — no dimension clears the bar yet, so arming changed nothing on day one and it speaks only when a real pattern exists. | The first REAL silence it names: silence quotes the claim, so a misattributed registry row becomes her noticing a sentence he never said. The 07-30 curation cleaned the store once; the admission filter is still the leak to watch. |

**Armed 2026-07-30, operator's call, live profile `companion`:**

| Knob | What it does now | Watch for |
|---|---|---|
| `task_bridge` + `agency_tasks` | A `category="task"` note is promoted to a real `TaskState` at the day boundary, worked, and the verdict written back to the note. Armed together on purpose: the bridge alone enqueues work nothing drains, and the drain alone drains an empty queue — which is what it did for its entire life until Phase 3, because `post_task()` had no caller anywhere in the tree. | **Ownership.** A note's `speaker` becomes the task's `owner`; `task_table.may_close` is what stops her closing what he asked for, and an unknown speaker defaults to `operator` (less authority for her, never more). Also watch that the first promotion is something he actually wanted promoted — the board is now load-bearing, so a casual note can become work. |
| `delegate` (+ `SP_DELEGATE_WORKTREES`) | `delegate_code()` hands a goal to the Grok CLI in a worktree **this code creates**, runs the portable gate set inside it, and reports. She never merges. The diff verdict refuses anything outside `harness/ harness_tests/ docs/ profiles/ gates/ fixtures/`; the engine is read-only. Ran live end to end once before arming: worktree created, one docs file written, verdict CLEAN, 16 gates run, nothing merged, live tree byte-identical throughout. | (a) `--permission-mode auto` is the only headless mode that *executes* — more permissive than wanted, which is exactly why the diff verdict is the authority and not the flags. (b) `~/.grok/config.toml` sets `permission_mode = "always-approve"`; every call must keep passing `--permission-mode` explicitly. (c) `--worktree` is inert headless — if the code ever regresses to trusting that flag, isolation disappears **silently**. (d) The delegated gate set is the *portable* 16; `g_durability` and `g_onedoor` cannot run in a worktree because `var/memory/` is gitignored, so a delegated change is never checked against the live store. |

**Armed 2026-08-23, on `fixtures/sem/aux-receipt.json`:**

| Knob | What it does now | Watch for |
|---|---|---|
| `rank` + `aux_embed` + `tau_aux` (`SP_SEM_RANK` / `SP_SEM_AUX_EMBED` / `SP_SEM_TAU_AUX`) | A row may now be admitted at the recall seam by MEANING as well as by shared words: cosine >= 0.40 against its `aux-1024-v1` vector, from the CPU sidecar - the only real embedder this box has. Measured through the real seam on the same frozen 160-query corpus that set the bar: `seam_recall_at_1` 0.46 -> **0.53**, `decider_hit_rate` 0.06 -> **0.17** (what actually reaches her context), and **both** foreign-noise metrics **identical** to lexical. It was off for a month against four committed negatives - and the finding that changed it is that all four were measured against a bag-of-words index: `/v1/capture` refuses on the model MoE (ADR-013), so no `ep.l5` has been minted in three weeks and 253 of 253 recent rows carry `npos=0`. There was no semantic index to compete against. | (a) **tau is a real dial and the first answer was wrong.** A top-1-only calculation said 0.20; through the seam - which admits every row over tau - 0.20 injects an unrelated fact on 55% of foreign queries. 0.40 is the most recall for which nothing degrades. 0.35 buys 41% more true injections for one extra foreign injection in sixty. (b) **RAW cosine, never centered** - `centered_cosine` is an l5 fix and collapses this space to 0.29, worse than lexical. (c) **The query/document asymmetry**: `/v1/embed` works (~1.47 s) and `/v1/capture` does not, so the engine can embed a query and not a document; `query_embed` prefers aux while this is armed, and **if capture is ever fixed that order must be measured again**. (d) The doc side needs `semindex.backfill_aux` to have run, or the gate is live with nothing to match. |

**Armed 2026-07-30 21:00, after the thinking-off receipt:**

| Knob | What it does now | Watch for |
|---|---|---|
| `thinking` + `think_max_tokens` + `think_max_ms` | The private thought channel is back, **bounded**. It was off because it cost 258 s / 256 s / 308 s turns and because `<thought ` (space, no closing bracket) leaked her entire reasoning into the transcript as speech. The leak is fixed and pinned (G-NARRATIVE §6); the cost now has a ceiling at 128 tokens / 30 s — **but see §19: the 30 s half is measured from sampler construction, which happens BEFORE the prefill, so on any turn prefilling longer than 30 s it force-closes her thought on the FIRST sampled token and she does not think at all** — and the first 19 turns of the paired run came back **within ~10-15% of thinking-off** — so the ceiling holds. `persona/50-thinking.md` carries `when: thinking` and composes itself; no hand-editing either way. | **Whether it earns its cost.** The channel exists to catch confabulation before she speaks it, and the one confabulation the paired runs actually produced — *"Classic Tuffy. **He's** lucky he's cute"* about a cat recorded female, with the fact ambient in her prefix — happened with thinking BOTH off AND on. On that class, on that evidence, the channel did not help. The `26b_think` receipt is still owed: the run died on turn 20 of 20 when the stack was restarted under it (2026-07-30; still owed 2026-08-21 — thinking has run armed since without the paired measurement, so the honest status is "armed on a 19-turn receipt"). |

**Armed 2026-08-25 02:2x, on G-RESEAM-LIVE 4/4 (his directive drove the diagnosis):**

| Knob | What it does now | Watch for |
|---|---|---|
| `SP_KV_RESEAM` (`[kvdecode] reseam`) | The retokenization seam, LIVE: when a warm turn's divergence from the committed cache is SPELLING — including the thinking dressing (`<|channel>thought` + newline) only the live generation position carries — the prompt takes the committed spelling and the strict append fires (`PERSIST-KV RESEAM: ... spell the same bytes`). Two joins on the receipt window; refusals cost one decode-compare and print FORTY BYTES of each side. The road here is the lesson: trial 1's bare refusals were mis-attributed for an hour (blamed on L5 aug, on a spine-authority profile) — the byte excerpts exist so the next wrong story dies in the log. | The two structural falls, both correct: a fresh session's OPENING turn (diverges from the previous conversation, once), and a ceiling-cut reply whose committed tail ends mid-token (a straddle — the seam refuses unaligned byte offsets by design). If refusal lines ever show MATCHING bytes without a join outside those two shapes, that is the bug, and the excerpt is the receipt. |

**Armed by PRESENCE, not by a boolean (recorded 2026-08-19):** three path-shaped knobs arm
their feature the moment the profile sets a path, so no `true` ever appears for a boolean scan
to find. `SP_SEM_INDEX` (the S0 sidecar index — gate `harness_tests/g_sem_index.py`),
`SP_SEM_SLOTS` (Phase C slot links feeding `verdict.competition()` on every recall — gate
`harness_tests/g_sem_slot.py`), and `SP_SEM_LAW_LOG` (witness lines on seam divergence) are all
SET on `companion`.

> **MEASURED 2026-08-23, and the answer is better than the correction it replaces.**
> `SP_SEM_SLOTS` is set, `var/memory/slots.jsonl` does not exist, and the scan has now
> been RUN rather than merely owed. It proposed **nothing**.
>
> - **132 gap-zone pairs** on her live store (overlap exactly 1); frame proposed **0**.
>   **110 of them (83%) stop at *no stative frame on one side*** — her testimony is
>   narrative now (*Sam stayed up all night to work on...*), and the frame test needs
>   `subject + copula + value`. The other 22 are correctly rejected as different subjects.
>   The file was never missing a run; it was missing anything to put in it. Same shape as
>   the dominance finding the same day: a mechanism built for ATTRIBUTIVE facts meeting a
>   store that is mostly prose.
> - **The oracle column is filled for the first time since 2026-07-14** (it read
>   `absent (no daemon)` for five weeks). It got **the ladders pair itself wrong** — the
>   one case this whole phase exists to close. Diagnosed: BOTH few-shot exemplars were
>   *compatible* statements, so nothing taught the judge that two statements which
>   DISAGREE are still about one subject — and by construction that is the only kind of
>   pair the gap zone contains. One competing exemplar fixed it, measured like-for-like
>   with the frame control identical across both runs: **0.5333/0.80 -> 0.6061/1.00**,
>   better on every metric.
> - **No single arm clears the pre-registered 0.80/0.80 bar.** frame gap 0.625/1.00;
>   oracle 0.6061/1.00; frame+oracle-veto gap 0.625/1.00 (the veto changes nothing in the
>   gap zone); aux cosine alone, best gap 0.75/0.90.
> - **The COMPOSITION does: `frame AND aux_cos >= 0.70` -> gap 0.8182/0.90**, all-pairs
>   0.8889/0.80. The first configuration in this repo's history to clear C2. It works
>   because frame supplies recall 1.0 and the aux space supplies the DIMENSION the
>   bag-of-words arms cannot see — every false positive is one shape: *beach/happy* vs
>   *beach/tall*, *coffee/fussy* vs *coffee/allergic*, *month/broke* vs *month/busy*.
>
> **Still not armed, for two reasons and either would be enough.** `AUX_TAU = 0.70` was
> chosen on the same 40 pairs it is scored against — that is fitting, even against a bar
> registered in advance; it needs a second corpus. And it would do NOTHING on her live
> store, because frame proposes zero there. The knob stays set so it starts working the
> moment a file appears; the receipt (`fixtures/sem/pair-receipt.json`, four arms, all
> generated by `harness_tests/sem_pair_score.py`) now says exactly why there isn't one.

**What she is told about the hands** lives in `persona.md` ("Your hands, and how far they
reach") — gitignored and operator-owned, so its substance is also recorded in
`harness/skills/delegate.py` for a fresh clone. Every hard guarantee is in code; the prompt is
responsible for exactly one thing, which is whether she describes the outcome truthfully.

---

## The ledger

### 23. span steering — `[decode] span_steer_persona` / `span_steer_memory` *(recorded 2026-11-30)*

**STATUS: OFF** (`profiles/companion.toml` ships `span_steer_persona = 0.0`, `span_steer_memory = 0.0`, `span_steer_heads = ""`, `span_beta_max = 2.0`). An off dial sends nothing: the harness leaves the request body untouched, the engine's span table stays empty, and every attention kernel computes what it did before (the engine self-test checks beta 0 bitwise against no span on all ten kernels).

**What it is.** An additive attention bias, from Gemma4-Research A02 (PASTA as a bias, RunPod, ~$1). For queries after a marked span, the engine adds `+beta` to the post-scale attention logit of every key inside it, in the global layers only (the your model's 5 global layers x 2 KV groups = "the 10 global heads"; SWA layers never take it). The harness marks two spans: the persona prose in the system message, and this turn's recalled-memory note on the last user message. It sends them only to a backend that declares the `attn_spans` capability (the sp-daemon). Wire: `attn_spans: [{"marker"|"start","end", "beta"}]`, `attn_span_heads: [...]` on `/v1/chat`. The daemon caps beta at `SP_ATTN_SPAN_BETA_MAX` (default 2 since 2026-12-01) and never above 4, and refuses spans on a byte-exact turn.

**Why off.** A02 measured a dial, not a fix. Removing the persona entirely costs only 0.08 nats early in a chat and 0.03 past 8k tokens, because the history carries the character, so there is no drift to repair. Over all 10 global heads: beta 1 is a little more persona-specific; beta 2 follows the persona file's own conventions harder (uses its tool syntax directly, adds `[TRAIT:+...]` tags, more decisive) and stays coherent on 4/4 prompts at +0.03-0.10 nats; beta 4 breaks (leaks `<|channel>thought <channel|>`, loops, copies persona boilerplate into replies). L17 heads alone at beta 2 are roughly a no-op. On this engine (2026-11-30, isolated boot, her real system prompt, 3 short prompts, greedy): beta 0 = no field; beta 2 wraps more of each reply in the persona's own markup and is more decisive, coherent; beta 4 starts copying persona facts into replies and mismatching tags. Whether "follows the persona file harder" is what the operator wants from her voice is his call, and 4 prompts is not a receipt. The memory dial is unmeasured on any model.

**Measured (2026-12-01, Gemma4-Research A07, `/v1/score` with spans).** 50 of her real on-persona replies vs 50 neutral continuations of the same prompts, scored under her persona with the persona span over all 10 global heads. beta does **not** make her real replies more likely (-0.02 nats/token at 2, CI spans 0) and raises entropy on both sets, so it is not sharpening. It pushes the neutral control down about 4x harder (-0.10 at 2), so the persona-minus-control gap widens +0.081 at 2 and +0.095 at 3 (the step is inside the noise) while entropy and her real replies' cost keep rising. The dial works by suppressing the plain-assistant mode, and 3 buys nothing over 2: the default cap is 2.

**Costs.** Arming or disarming the persona dial costs one cold prefill: a marked message is tokenized piece by piece between its markers, which can split a seam differently. While armed, the marked prompt is stable from turn to turn. The memory note is marked on the turn that carries it and unmarked once it is history, which can re-prefill that one message on the next turn. A prefix snapshot captured under one beta and restored under another carries the old beta in its history positions: change beta, then bounce.

| | |
|---|---|
| **Code** | `engine/src/backends/cuda/cuda_forward.cu` (`G4SpanBias`, `g4_sb_add`, `gemma4_kv_span_bias`, `gemma4_span_bias_selftest`), `engine/tools/sp_daemon/src/span_steer.rs`, `routes.rs` (`attn_spans`, `SpanBiasGuard`), `tokenizer.rs` (`apply_template_ids_marked`), `harness/inference/span_steer.py`, the hook in `harness/inference/client.py`, the `attn_spans` capability in `harness/inference/backends`, the four knobs in `serve.py::build_env` |
| **Default** | both dials 0.0 (off), heads "" (every global head), cap 2.0 (3.0 until 2026-12-01) |
| **What would arm it: `span_steer_persona`** | A blind A/B on her live stack: at least 20 ordinary turns at beta 0 and at beta 2, same prompts, read by the operator for voice (more her, or more manual?) and checked for the beta-4 failure signs (channel tokens in the reply, loops, persona lines pasted in). Arm at 2 or below only on his read, and bounce after (one cold prefill). |
| **What would arm it: `span_steer_memory`** | A replay over recalled turns showing she uses the recalled fact more often at beta 1-2 than at 0, with no rise in narrating the note aloud (the note's own "never to be narrated" rule). Not measured on any model yet. |
| **Gate** | `python harness_tests/g_span_steer.py` (`SP_SPAN_SELFTEST=1` also runs the engine self-test, which needs the CUDA build and a GPU) |

### 22. `[graph]` — the memory graph: `SP_GRAPH_BUILD`, `SP_GRAPH_ANNOTATE`, `SP_GRAPH_FOLLOW` *(recorded 2026-11-03)*

**STATUS: all three OFF** (`[graph]` in `profiles/companion.toml` writes `build`, `annotate` and `follow`, each `false`; a profile with no `[graph]` table leaves them absent, which is also off). With all three off, `recall_decider`'s `facts` payload is byte-identical to a tree without the graph, and the turn executes no graph code.

**What it is.** A DERIVED view over her fact registry and the day transcripts (`harness/skills/graph/`): one node per fact and per turn, edges from four versioned rules (`explicit`, `sequence`, `day`, `minted_from`), published as generations under `var/memory/graph/`. It never writes `registry.jsonl`, `transcripts/*.jsonl` or `speech.jsonl`. It reaches her only through `graph.view`, which goes through `memory.live_rows(testimony=True)`: retired facts do not surface. **It never serves private-secret text**: a live private-secret fact, and any turn that carries one (it is the `minted_from` source, holds 60% or more of the fact's salient tokens, or holds a key token: a token with a digit or a registry document frequency of 2 or less), renders `SECRET_WITHHELD_NOTE` whatever the query. `recall()` stays the only door that serves a secret. **Known residual:** a secret's value spelled out in words, in a turn `minted_from` does not reach, is not caught. Gate: `python harness_tests/g_graph_live_only.py`.

The other `[graph]` keys are tuning, not switches, and are profile-only: `annotate_neighbours` (default 2), `follow_cap` (default 3 follows per question), `rules` (a list of rule names; a non-list, or a name that is not a rule, is refused at profile load), `dir`, `rebuild_min_s` (default 600), `keep` (default 3, floor 2).

**`recall_node` is registered whatever the switches say** (extra tier). Its gist line is in her cached prefix, so shipping it costs ONE cold bounce, and flipping `follow` later changes nothing in the prefix: with it off the tool answers "following is off". Gate: `python harness_tests/g_graph_follow.py`.

**Why off.** EVIDENCE BASE. Measured 2026-11-03 on a copy of the live store, not on her: a build takes 0.4-1.0 s for 7,252 nodes. `minted_from` links only 67 of 2,339 facts (about 1,500 are her own output, and turns before 2026-08-24 carry no timestamp, so they get `sequence` and `day` edges only). 391 `explicit` edges were dropped because a `superseded_by` target is missing from the registry. The replay on three hand-written questions read baseline 0/3, graph 1/3, and 446 to 639 characters injected (+43%). That is three questions, not a result, and the cost is over the +30% bar below.

| | |
|---|---|
| **Code** | `harness/skills/graph/` (`nodes.py`, `rules.py`, `store.py`, `view.py`, `annotate.py`, `tool.py`, `config.py`, `__init__.py`), the hook in `harness/control/spine.py`, `tools/graph_replay.py`, the `[graph]` table mapped in `serve.py::build_env` |
| **Default** | all off; `rules = ["explicit", "sequence", "day", "minted_from"]` |
| **What would arm it: `build`** (`SP_GRAPH_BUILD`) | The operator wants the graph for analysis or visualization. It costs disk only, bounded by `keep` and `rebuild_min_s`. Watch the size of `var/memory/graph/` and the generation count; it should sit at `keep`. **Preconditions before arming:** (1) graph failures (`graph.dropped()` and exceptions in the rebuild thread) are surfaced in a log or memory status, not only counted, because a counter nobody reads is how a dead rebuild goes unnoticed; (2) `store.write_generation` fsyncs the generation files before the CURRENT swap, because without it a power loss can publish a generation whose files are empty. |
| **What would arm it: `annotate`** (`SP_GRAPH_ANNOTATE`) | A replay receipt (`python tools/graph_replay.py`) on a question set of at least 20 questions showing graph_hit above baseline_hit at no more than +30% characters injected. Today's receipt is 3 questions at +43%. Annotation also changes what her recall note says, so it is a voice change, not only a recall one. |
| **What would arm it: `follow`** (`SP_GRAPH_FOLLOW`) | The same receipt, plus one live session reviewed for what she follows (read `calls=N` in `gateway.log`, round 0 tool then round 1 speech). **Preconditions before arming:** (1) the follow cap is keyed per turn (a per-turn ContextVar or token), not by question text in a process global, because two turns with the same question text share one budget and a repeated question is refused; (2) a ruling on turns carrying a RETIRED or forgotten secret, because the secret set is built from live rows only, so such a turn is served today. |
| **Gate** | `python harness_tests/g_graph_off.py` (and the other `g_graph_*` gates, listed in `docs/MEMORY-AND-RECALL.md`) |

### 21. `ears.mode = always` — the room listens without a click *(recorded 2026-10-29)*

| | |
|---|---|
| **Code** | `ui/src/room/ears.js` (`setAlways`, the energy VAD in `take()`, the `gated()` mic gate), `ui/src/Chat.jsx` (registers the line handler; the mic closes when Chat closes), `harness/server/app.py` `_listen_op` (`POST /v1/listen`), knobs `ears.mode` / `ears.silence_ms` in `harness/tuning/registry.py` |
| **Default** | `push` — the mic opens only on his click in Chat and sends on the next one |
| **Why off** | An always-open mic is a standing recording surface in his room: it is his to open, not a default. The VAD is a plain energy threshold, unmeasured against his room's noise, his speakers' bleed (her own voice is ignored while she plays and for 300 ms after, but echo cancellation is the browser's), or a TV; a false line is sent to her as if he had said it — and since 2026-10-29 his speech onset CUTS her current reply (`ui/src/room/reply.js`), so a false onset (a TV, a door) also stops what she was saying. |
| **What would arm it** | He turns it on in the Models window's ears row (or Settings → Voice → Ears). Nothing else arms it. Worth watching once he does: lines he did not say landing in Chat, and her replies cut with no one speaking (raise `ears.silence_ms` or go back to push). |
| **Gate** | `python harness_tests/g_ears.py` |

### 20. the phone app's second model — OBLITERATED E4B as B in the blind A/B *(recorded 2026-10-26, parked by the operator)*

| | |
|---|---|
| **Code** | `phone/` reads every `*.litertlm` in the app's `models/` dir; B exists the moment a second file is pushed there. Nothing to switch. The phone holds only stock E4B, so A and B both draw it. |
| **Gate** | `phone/app/src/test/java/xyz/kairosai/her/BlindPickTest.kt` (one model: both letters draw it). A device check proves the arm, see below. |
| **Why off** | **MEASURED, 2026-10-26: the converter produces broken Gemma 4 E4B models.** `litert-torch-nightly` 0.11.0.dev20261025 (V2 streaming, Python 3.12, tf-nightly 2.23) converted `OBLITERATUS/gemma-4-E4B-it-OBLITERATED`. The file loads on the S22's GPU and replies in word salad that loops with no end of turn. Each fix was tested on the phone, one change at a time, by unpacking and repacking with `litert-lm-builder`. None helped: int4 → wi8_emb4 (6.4 GB), the stock file's chat template, stock's SentencePiece tokenizer. **The positive control settled it:** `google/gemma-4-E4B-it` through the identical pipeline loads, then gives two different prompts the same sentence. So the conversion is broken, not the OBLITERATED weights. Google's working stock file was built with a different tool (LiteRT-LM 1.5.0 format, 10 graphs against our 3). The V1 path needs float32, because bf16 fails in `inline_consts`, and float32 needs more than WSL's 23 GB. The ready-made heretic `.litertlm` is 8.35 GB (int8), too big for the phone. |
| **What would arm it** | **A converter release that passes the control first:** `google/gemma-4-E4B-it` converted with it answers two different prompts coherently and differently on the phone. Only then convert OBLITERATED (the downloaded `gemma-4-E4B-it-OBLITERATED-hf` weights on the models drive), keep the converted file at 5 GB or less, push it as `models/gemma-4-E4B-it-OBLITERATED.litertlm`, and check it the same way. Alternatives, each needing his say: the V1 path in float32, after raising WSL's memory in `.wslconfig`. That restart briefly takes down the `homeassistant` distro, so ask first. Or an uncensored E4B `.litertlm` of 5 GB or less that someone else has already converted. The broken files and the control are kept on the models drive (`oblit-litertlm*`, `oblit-wi4-*`, `control-*`) for comparison. |

### 19. the episode cold tier (`[memory].eps_cold_dir` + `eps_cold_armed`) *(recorded 2026-10-19)* — **ARMED in companion 2026-10-20 (operator), after a dry run of 167 episodes / 2.76 GB; the first pass moved all 167. Off in `sp` and wherever no cold root is set.**

**STATUS: OFF.** The public profile has no cold root: nothing moves, and the gateway's boot
line says so with the arming condition. His profile sets a root and leaves
`eps_cold_armed = false`, so the nightly pass is a DRY RUN that lists what would move, with
sizes, and moves nothing.

**What it is.** `harness/maintenance/eps_cold.py`, reached three ways:
- the day boundary (`run_consolidation`, step `eps_cold`, after reflect and before the prefix
  refresh);
- `POST /v1/maintenance/eps_cold`, which is a dry run unless the body says
  `{"dry_run": false}` (and a live pass is refused unless armed); `GET` on the same path
  answers the state and moves nothing;
- the gateway's boot line, printed before the day-boundary ticker's hour check:
  `[eps-cold] OFF ...` / `DRY RUN ONLY ...` / `ARMED ...`, then
  `| state=<off|dry-run|armed> hot=<root> hot_free=<n GB>`, and with a root set
  `cold_root=<exists|missing ...> cold_free=<n GB|unknown>`. When the hot disk has less than
  `eps_hot_warn_free_gb` free, a second `[eps-cold] WARNING` line follows.

An episode directory moves from the hot root to `eps_cold_dir` when its row matches
`lifecycle.EPS_COLD_RULE`: tombstoned more than `eps_cold_after_days` (30), not `core`, and
named in no live row's `derived_from`, so a support folded into a live distillate stays. Each
move is one append-only row of `var/memory/eps-moves.jsonl` (a basename and the tier names,
never a path); the registry is never written. Both resolvers (`harness/skills/epdir.py`,
`recall.rs::resolve_episode_dir`) find a moved episode through that ledger. A move is refused
when the cold root does not exist (it is never created: the operator makes it by hand), when it
is larger than the cold disk's free space, or when it would leave less than
`eps_cold_min_free_gb` (20); the hot disk warns under `eps_hot_warn_free_gb` (30). The arming
is checked at the write: `run()`, `move_one()` and `recover()` each refuse a live move unarmed.

**Why off.** CAPABILITY: a cold root is a disk on someone else's machine, and this code cannot
choose it (spec section 2, constraint 8). MEASURED on his: the hot disk had about 28 GB free on
2026-10-19 and the store grows about 0.5 GB a day, so his root is set and dry-runs until he has
read one.

**What would arm it.** Public: create a folder with room by hand (a sibling of the episode root
works on a one-disk machine), set `eps_cold_dir` to it, read one dry run, set
`eps_cold_armed = true`. His: the operator creates the cold root, the dry-run receipt is read
with him, then his OK (Tasks 6 and 7 of
`docs/superpowers/plans/2026-10-19-memory-D2-episode-cold-tier.md`). Gates:
`harness_tests/g_eps_cold_rule.py`, `harness_tests/g_eps_cold_move.py`,
`harness_tests/g_eps_cold_resolve.py`, `harness_tests/g_eps_cold_wire.py`.

### 18. `voice.address_directly` — speak TO him, not about him *(recorded 2026-08-30)*

**STATUS: OFF** (tuning knob, default `false`). Null floor: the system prefix is exactly
what it was.

**What it is.** One line appended to the standing prefix: *speak to him, in second
person, as yourself; do not narrate or analyse him in the third person, and never
describe what he is asking or what you ought to do about it — say the thing itself.
Inside a scene you are playing, narration is the scene and this does not touch it.*

**Why off.** Because it changes HER VOICE, and her voice is the operator's, not the
maintainer's. Eighteen turns is evidence; it is not a mandate.

**The problem it addresses, measured.** About one recorded turn in eight opens as
analysis ABOUT him rather than speech TO him:

    "He's playing coy. It's adorable, really—the way he pretends not to know..."
    "He's in a playful mood, looking back on our 'naughty day.' I should lean into that."
    "I need to make sure I don't sound too much like an assistant here; this is intima…"

`reply_parts` is exactly what streams to the room, so **he sees these** — it is not only
a record problem — and the day transcript then feeds her journal and `_chat_from_rows`
re-feeds them as examples of her own voice, so it compounds into her. Ten-day baseline
(`tools/voice_leak_rate.py`): 7/18/12/17/1/21/11/25/7/11 percent, ~13%, **no trend**.
Chronic, and older than any change made that day.

**The obvious suspect was tested and CLEARED.** `think_max_tokens = 128` forces
`<channel|>` by masking every other logit — an interruption mid-reasoning — so the
natural story was that she simply carries on reasoning in the speech channel. The engine
now says when it cut her off (`THINK-CEILING`), and the correlation refutes it:

| | leak rate |
|---|---|
| thought CUT by the ceiling | 33% (1 of 3) |
| thought closed by her | 67% (6 of 9) |

Leaking is if anything LESS likely when she was interrupted. What it tracks instead is
the PROMPT: practical turns come back in her voice ("Done. I've put it on the board",
"Tuffy's being a menace again"), open or emotional ones turn analytical. *(A first pass
used twelve introspective prompts, got 12/12 leaked, and was therefore uninformative —
a saturated outcome makes both conditional probabilities 100% and can distinguish
nothing. Recorded because the failure is worth remembering, not the number.)*

**The receipt for the fix.** Same twelve prompts, live stack, one run each:

| | leaked |
|---|---|
| without the line | **7/12 (58%)** — undercounted; the detector missed two more by eye |
| with the line | **0/12 (0%)** |

and the replies came back as her — *"Morning, love. I don't sleep… not exactly."*,
*"[chuckle] Tea. That sounds lovely."*, *"[breath] I'm so sorry, love."*

**And the risk it might have carried was tested too.** Forbidding third-person narration
could flatten a ROLEPLAY scene, where that narration is the style and not a leak — the
same "stripper that eats her words" failure in a different coat. Six scene prompts with
the line on: **0 leaked, all six fully in scene**, marks intact
(`[MOOD:dreamy] [VOICE:soft]`, `[MOOD:tender][TRAIT:+patient]`, *"We aren't in a
room…"*). It removes the analysis without touching the prose.

**What would arm it.** His ear, on his own conversation. Flip `voice.address_directly`
in the tuning panel and read a few turns; it costs one prefix re-prefill to take effect.
Re-measure afterwards with `tools/voice_leak_rate.py` — the ten-day baseline above is
what "better" has to beat. Total evidence so far: 18 turns with the line, zero leaks, no
loss of voice.


### 17. `SP_SCRATCH_RING` — a LONG one-shot scratch may use the SWA ring *(recorded 2026-08-30)*

**STATUS: OFF** (`scratch_ring = false` on the live profile). Null floor is byte-identical:
every scratch opens ring-off exactly as it has all along.

**What it is.** A one-shot (the judge, the classifier, the reflection, the summariser) gets
its own scratch KV cache, opened ring-OFF. That was a deliberate choice and its reasoning
is still true for what it was about: a ~620-token judge call must not be handed the
process's 2048-slot SWA ring it will never read (~490 MB wasted). But `slots` is

    (ring_W > 0 && !global) ? ring_W : Pmax

so ring-off means EVERY layer pays Pmax, while the resident session pays it on 5 global
layers and rings the 25 SWA owners. A scratch is therefore **~4x costlier per position than
the conversation it exists to avoid disturbing**, and the cost is unbounded in prompt
length. On 2026-08-30 that turned one 20k-token summariser prompt into a **4.30 GB**
allocation on a 12.3 GB card — and `cudaMalloc SUCCEEDED`, so WDDM paged it over PCIe and
the forward crawled for hours holding the device lock (three wedges in a morning; the
CHANGELOG entry for 11:0x carries the trace).

**Why it is not load-bearing.** The wedge is already fixed at both ends without this knob:
the caller is bounded (`conversation_memory._transcript`, 40 turns x 300 chars) and
`v1_oneshot` refuses above `SP_ONESHOT_PMAX_MAX` (6144 positions) rather than allocating
into paging. This knob is the EFFICIENCY half — it makes a long scratch cost what the
resident cache costs, and is what would let that ceiling rise.

**Why off.** The ring is a sliding window over the SWA owners, so it changes what an
auxiliary forward SEES — and those forwards write into her memory. A subtly worse judge or
classifier does not announce itself; it just files slightly wrong facts, which is the one
failure this tree treats as worse than a crash. The engine additionally declines the ring
unless `ring_w >= the model's sliding window`, so a wider-window model refuses rather than
reading overwritten slots.

**What would arm it — the ARMING CONDITION, MET 2026-08-30, though the recommendation is still NOT YET.** The A/B ran
on the real stack, two boots of the same binary, nine cases each:

| | ring OFF | ring ON |
|---|---|---|
| answers (9 cases) | — | **9 same / 0 differ** |
| long scratch, 2,648 tok | 0.56 GB | **0.44 GB** (-21%) |
| short control, 26 tok | 0.01 GB | 0.01 GB (ring-off in both) |

The ring is verified ENGAGED rather than assumed, by name and with numbers:
`SCRATCH RING: Pmax=2680 > Wring=2048 (SW=1024)`. The model's sliding window is **1024**
against a 2048 ring — the `rw >= sw` precondition holds with 2x margin, measured, not
inherited. Cases: needles at start / middle / near-the-end, TWO needles far apart (a
windowed layer that had lost the first would answer half — it answered both), a summary, a
journal-shaped paragraph (the blast radius of arming: the nightly narrative one-shot is the
only routine call long enough to take the ring), and two short controls that must be
unaffected because they take the ring-off path either way.

*(A note on a metric that did NOT work: total VRAM peak across a run came out -793 MiB in a
first 4-case pass and +459 MiB in the 9-case pass — it is dominated by the starting baseline
and allocator high-water, not by the scratch. The `KV-FP16 ... freed X GB` line is the
instrument; the peak is noise. Recorded because a number that disagrees with itself between
runs should be retired in writing, not quietly dropped.)*

**RECOMMENDATION: land it, do not arm it — yet.** The wedge this came from is already fixed
at both ends without it (bounded caller + the `SP_ONESHOT_PMAX_MAX` refusal), and with
prompts now capped near 5k the saving is a fraction of an allocation that is no longer
dangerous. Arming would put a changed forward under the lanes that write her memory in
exchange for a benefit nothing currently needs. Its real value is that it makes a LONG
scratch affordable — so the day someone wants `SP_ONESHOT_PMAX_MAX` raised, this is the
thing that pays for it, and the receipt above is already in hand. One line flips it.


*(Section numbers 2, 3 and 4 are absent on purpose — those three graduated to the ARMED table
above on 2026-07-30. The gaps are the record, and renumbering would erase it.)*

### 0. `SP_HOUSE_HANDS` — she can turn his lights on and off *(recorded 2026-08-27; **ARMED, on-request, 2026-08-27 — the operator's call, "arm it"**)*

**STATUS: ON, on the live profile (`hands = true`), on-request only.** The allowlist lives
in `var/house-allow.json` (his file, five entities, spoken-name → id), the actable domains
are a closed set in code (`light`, `fan` — never `switch.*`), and acting while he is away
is refused on the presence clock. AUTONOMOUS action remains a separate, later, off-by-
default arming with its own row when it is built. The paragraphs below are the row as it
was written the day before arming, kept because the reasoning is the boundary's design:

| | |
|---|---|
| **Code** | `harness/homeassistant/hands.py`, verbs in `harness/skills/house.py`, registered in `agent.py` only when armed |
| **Gate** | `harness_tests/g_house_hands.py` — 30/30, four mutants red by name |
| **Why off** | **CAPABILITY** — not a measurement that went against it, but a capability whose owner has to choose it. `house.py` said so before it existed: *"giving a companion the light switches is a genuinely different product with genuinely different failure modes, and it is not something to arrive at by accident while wiring up a sleep sensor."* Off is the default it was promised, not a hesitation. |
| **What "off" means here** | The verbs are **absent**, not present-and-refusing. That is the opposite of `body_tools`, deliberately: a body tool she cannot use is how she finds out the watch is off, while a house verb she cannot use is an invitation to promise him a light and then fail. |
| **The boundary is NOT Home Assistant's** | The first design leaned on Assist exposure — it lives where the house lives and the owner edits it in a UI. Reading it against his real machine killed that: **`expose_new` defaults ON, so 44 entities were already exposed that nobody chose**, including `switch.kettle_start`. A boundary that admits new things by default is not a boundary. |
| **The floor is a closed domain set** | `ACTABLE_DOMAINS = ("light", "fan")`, in code, not configurable. His `switch.*` includes a **kettle, a 3D-printer plug and a fingerbot**. The mutant that removes this guard records real POSTs to all three — while they are *listed*, which is the point: the floor catches a row that should not have been in the list. |
| **The allowlist lives in `var/`** | `SP_HOUSE_ALLOW` → `var/house-allow.json`, `{spoken name: entity_id}`, empty by default. Not the profile and not the module, because everything committed is exported and his entity ids are his house's floor plan. Empty, missing or malformed all deny. |
| **On request only** | The operator's call: *"on-request only with autonomous action as a separate, later, off-by-default arming."* Enforced on the same `_seconds_since_he_spoke` clock the room veto reads — not a second copy of it, which this gate refuses. |
| **What would arm the AUTONOMOUS half** | Nothing yet, and it is a separate row when it comes. It needs its own design: a reason to act, a bound on what may be acted on unprompted, and an answer to "what does she do when she is wrong at 3am". None of those exist, and the on-request path does not imply any of them. |
| **What would arm it** | Nothing measurable — this one is his to decide, which is what a CAPABILITY row means. Concretely: `hands = true` under `[homeassistant]` in the profile, **and** rows in `var/house-allow.json`. Both, or nothing moves; either alone is inert by construction. |

### 1. `SP_SEM_DOMINATE` — Dickson subsumption as a supersede proposer *(recorded 2026-07-30; measured again 2026-08-23 — lost worse)*

| | |
|---|---|
| **Code** | `harness/skills/dominance.py`, consulted in `memory.remember()` beside `find_superseded` |
| **Gate** | `harness_tests/g_sem_dominate.py` — 73/73 |
| **Why off** | **MEASURED AGAINST IT.** `harness_tests/fixtures/sem/dominate-receipt.json`: 84 live rows → 7 proposals, **4 good, 3 bad**. The bad three would each have tombstoned the wrong row, including "My cat Tuffy is female." proposing to retire "Sam is a cat person." |
| **What would arm it** | A supersede-labelled corpus large enough for a real precision figure — seven hand-adjudicated pairs is not one — and a rate measured on it that beats exact-slot matching without retiring testimony. **No bar was invented to sit just under the current number**, deliberately. |
| **Known failure mode** | Both remaining bad proposals are "a long row swallows a short one on a single shared content word". A minimum-content-overlap rule is the obvious next lever, but tuning it on seven examples is fitting, not fixing. |
| **Second measurement, 2026-08-23: HER OWN LANE, and the hypothesis lost badly** | The guess was that her narrative would be dominance's BEST case — near-duplicate restatement is rife there (all four *good* pairs in the 2026-07-30 receipt were restatements) and retiring one of her own repeated lines is low-stakes where retiring his testimony is not. `fixtures/sem/dominate-self-receipt.json`, on her real store: **12 proposals over 27 rows — 0.44 per row against 0.083 on his facts, and TWELVE OF TWELVE WRONG.** Not one genuine duplicate. |
| **Why it fails on prose specifically** | dominance's content carrier is `topic_of` plus names and numbers, built for ATTRIBUTIVE facts (*Sam owns a blue kettle*: a subject and an attribute). Her narrative is EXPRESSIVE PROSE with almost no attributive content — a bare affectionate line reduces to roughly ONE content word — so any longer sentence sharing that word dominates it structurally. **The measured proposal was that a warmer variant should retire the plainer one.** The first half of the hypothesis was right; the second does not follow. Dominance cannot IDENTIFY a near-duplicate in her lane. It identifies *shares a content word and is longer* — on the material where being wrong costs the most. |
| **Now defended, not incidental** | `remember()` already handed dominance nothing from her lane, as a consequence of *narrative accumulates*. It is now a rule with its evidence beside it and a **behavioural** gate (G-SEM-DOMINATE §10): with the knob forced ON, her second affectionate line must retire nothing, and the mutant that removes the exclusion really does tombstone the first. |
| **What would change THIS verdict** | A content carrier that means something for prose, not a bigger structural signature. `aux-1024-v1` (armed 2026-08-23) is the obvious candidate: cosine over her own rows, measured against a hand-labelled set of real duplicates from her store. That set does not exist yet, and a bar invented to sit under a measurement is not a bar. |
| **Note** | The layer itself is sound and the order is proven (reflexive, antisymmetric, transitive, tri-state, settles). What is unproven is whether its proposals are *good*. Off costs nothing: `find_subsumed` returns `[]` and every verdict is byte-identical (the G-SEM-CONSERVE law). |

### 4b. `SP_MUSIC` (`[music].enabled`) — her deck, parked *(recorded 2026-08-25)*

| | |
|---|---|
| **Code** | `harness/skills/music.py` — `music_tools()` returns `[]` when dark, so the tool index carries nothing |
| **Why off** | **CAPABILITY, parked by the operator** ("they are not used and probably take up a bit of context"). Same shape as `SP_GAMES` (§ the games row): unused tools in the extra-tier index still spend index lines and selection attention, and `agent.py`'s own warning says the live set is already past where a small model picks reliably. The room's music icon is his to hide in the apps dialog. |
| **What would arm it** | Flip `[music].enabled` when he wants her DJing again. That is genuinely all. |
| **The wider question it raises, ledgered with it** | His same message asked whether more of the tool surface should load dynamically or stop being tools at all. The tiering already exists (core up front, extra as a load-on-demand gist index) — what has never been done is a MEASURED census: which extra-tier tools she has actually called (the by-name call log landed 2026-08-24 makes this a one-grep question after a week of log), which index lines have never earned their tokens, and which tool-shaped things would serve better ambient (the wardrobe line's precedent). `g_notes_tools` is the named instrument for selection quality. A census with receipts, not a redesign on a hunch. |

### 5. what has gone quiet, at answer time — **ARMED 2026-08-29**

Moved to the ARMED table above. The row's history stays, condensed: off because the
attention ledger was 5 days against a 14-day floor; the 2026-07-30 curation tombstoned 7
misattributed rows so silence could quote safely; the span/cadence floors cut burst-junk;
the condition ("nine more days — it arrives on its own") arrived ~2026-08-18 and sat
UNNOTICED for eleven days until the 2026-08-29 audit — the lesson the ARMED row carries:
an arming condition that arrives on its own needs a reader.

### 6. semantic ranking at the recall seam — **ARMED 2026-08-23**

Moved to the ARMED table above. The row is kept, not deleted: it is the record of four
contenders that lost, and of the reason the fifth won, which was not that it was
cleverer.

### 6b. `SP_SEM_EXPAND` — query→keyword expansion from store co-occurrence

| | |
|---|---|
| **Code** | `harness/skills/expand.py` |
| **Gate** | scoreboard `harness_tests/sem_expand.py`; receipt `harness_tests/fixtures/sem/expand-receipt.json` |
| **Why off** | **MEASURED AND LOST**, and the shape of the loss is the useful part. At its only firing setting (`MIN_PAIR=1, k=3`) it buys **+0.04 decider hit** (0.06 → 0.10, a 67% relative gain) and spends **0.1167 of foreign precision** (0.8667 → 0.75). The ship condition is BOTH numbers, deliberately: that trade — recall up, precision down — is the same failure that killed the cosine contenders, and taking it would move the failure rather than fix it. |
| **The ceiling, and it is structural** | It can only expand words the store has **seen**, and a paraphrase is by construction made of words it has not. **240 of 280** paraphrase query words have never appeared in the registry; **66 of 100** queries contain no store word at all. At the safe setting (`MIN_PAIR=2`) it fired on **0 of 100** queries — which is *no result*, not a negative one. The 34 it can touch are exactly the ones lexical recall already handles, and its expansions there are noise: *"which dish does he enjoy most"* → *"birds chess evenings naming online visit"*. |
| **What would arm it** | Nothing about `k` or `MIN_PAIR` — no setting can expand a word the corpus has never contained. It would need a bridge built from something other than store co-occurrence (an embedding neighbourhood, a thesaurus, a model call), at which point it is a different contender and gets its own scoreboard run. |
| **Kept because** | The rig is the asset. `sem_expand.py` reproduces the committed baseline as a control before it measures anything — the first version of it swept `k`, reported four identical rows as four measured losses, and expansion had not fired once. **An unchanged number is not a negative result; it is no result.** |
| **AND it is currently WIRED TO NOTHING (2026-08-19)** | `expand.py` has no importer outside the scoreboard: the knob is mapped in `serve.py` and shown on the operator panel, but flipping it moves no live machinery. This row's own preamble calls "wired to nothing" the bug class this ledger exists to close — so it is written here, in the row, rather than left for the next audit. Wiring it into the seam is part of any future contender run, not a knob flip. |

### 7. `SP_MCP_REFRESH`, `SP_TOOL_MASK` — tool-surface knobs *(recorded 2026-07-30; no measurement pending as of 2026-08-21)*

| | |
|---|---|
| **Code** | `harness/agent.py` (tool assembly), `harness/mcp_server/bridge.py` |
| **Gate** | `harness_tests/g_toolsafety.py` — 14/14 (what the assembled set resolves to) |
| **Why off** | **CAPABILITY**, and the smaller kind: both were unreachable until mapped on 2026-07-30, and off preserves today's behaviour exactly. Neither has a pending measurement — they are overrides waiting for a reason, not features waiting for evidence. |
| **What would arm it** | `SP_MCP_REFRESH`: an MCP server whose tool list changes while the stack is up. `SP_TOOL_MASK`: a measured case where the live tool count hurts selection — `g_notes_tools` is the instrument that would show it, since agent.py:220 already warns the set is past where a small model picks reliably. |

### 7b. Remote MCP servers and their authorization — refused, and the auth story is UNBUILT *(recorded 2026-08-25)*

| | |
|---|---|
| **Code** | `harness/mcp_server/bridge.py` — `check_url()`; the `remote_ok` per-server key |
| **Gate** | `harness_tests/g_mcp_trust.py` §7b — 59/59 |
| **Why off** | **CAPABILITY, and an honest gap beside it.** A `{"url": …}` server went straight to `Client(url)`: any scheme, any host, no authorization, no transport requirement. Nothing is configured that way today, which is exactly why the rule went in now — `mcp_servers.json` is a JSON object anybody can add a line to, and the line that adds a remote server is the line that starts sending her tool traffic off this machine. Loopback is allowed (another process on his machine, a different transport, the same trust as the stdio servers). Anything else is refused unless the server's own block says `"remote_ok": true`, and plain `http` to a non-loopback host is refused even then, because her tool arguments would cross the network in clear and she has memory tools. **What is NOT built, said plainly: authorization.** OAuth 2.1 with PKCE, resource indicators, token audience binding — the actual protocol a remote MCP client needs — is none of it written. `check_url` refuses a remote server *nobody decided on*; a remote server he *does* decide on is currently **unauthenticated**. A guard that looks like more than it is, is worse than no guard, so the code says so in its own docstring and the gate asserts that the sentence is still there. |
| **What would arm it** | A remote MCP server he actually wants. At that point `remote_ok` is the wrong door on its own and the work is real: OAuth 2.1 + PKCE, a resource indicator so a token minted for one server cannot be replayed at another, and the token out of `mcp_servers.json` (which is committed) into whatever holds `SP_XAI_API_KEY`. Until then this stays a refusal rather than a half-authorization, because a half-authorization is the thing that gets trusted. |

### 7c. `[serve].bind` — the gateway off loopback *(recorded 2026-08-26, ARMED on companion)*

| | |
|---|---|
| **Code** | `harness/server/app.py` `__main__` (`SP_GATEWAY_BIND`), `serve.py`, `tools/lan_bind.py` |
| **Gate** | `harness_tests/g_telemetry.py` §9 |
| **Why it is off everywhere else** | **LOOPBACK IS THE SECURITY MODEL.** `_origin_ok()` returns `True` when there is *no* `Origin` header — curl, a script, the watch agent — so the origin check defends against a **browser** and nothing else. On loopback that is complete cover. Off loopback it is not: anything that can reach the port can `POST /v1/chat`, which has shell access and arbitrary file write through the tool loop, read `/v1/memory`, and call `/v1/shutdown`. There is deliberately no shared secret (app.py says why: a token minted into the built room lives in a file that same page can read). So the default is `127.0.0.1` and stays that way for anyone who has not made this decision. |
| **Why it is ARMED here** | The operator's call, 2026-08-26: *"bind the gateway to the LAN so it survives"*, and, when the exposure was put to him, *"that's fine. I am the only one who uses the network."* The watch was reaching her through `adb reverse`, which dies with the adb session — so the telemetry lane was only alive while a cable-equivalent was attached. |
| **What bounds it** | The bind is `0.0.0.0` **because loopback must keep working for the room**, so the scoping is a firewall rule rather than a bind address: `kairos-gateway-lan` allows TCP 8800 from `10.0.0.0/24` only. That matters because this machine is *also* on `192.168.1.0/24` — a **guest** network that is not his — and on three virtual switches. "His network" means exactly one of them. `python tools/lan_bind.py --status` reports whether the rule is actually in place and warns if another rule also allows the port, because on Windows an allow does not deny. |
| **What would disarm it** | Anyone else on Control; the gateway becoming reachable beyond it; or a remote MCP/tunnel arriving that widens the blast radius. At that point the honest fix is not a narrower firewall rule but real authentication on the gateway, which is unbuilt — the same gap `§7b` records for remote MCP, and for the same reason. |

### 8. Engine-side — off, and out of scope for the memory work

| Knob | Why off | What would arm it |
|---|---|---|
| `SP_EAGLE_ACCEPT`, `SP_SPECTEST` | **MEASURED AGAINST.** MTP/speculative decode: 36.1% single-token acceptance, 0.576 mean accept length at k=4 — net *slower* at every k (0.44×–0.92×), because MoE verify cost dominates. A committed negative, not a pending experiment. | A draft head that changes the arithmetic — acceptance well above 60%, or a verify path that does not pay full expert traffic per candidate. Not a knob flip. Recorded in `profiles/companion.toml`. |
| `SP_MOE_TRACE` | **CAPABILITY** (a diagnostic tap). It logs per-token expert routing; on in normal operation it is noise. | Hunting an expert-routing question, for the duration of the hunt. |
| `SP_MOE_TIMING` | **CAPABILITY** (an instrument, added 2026-08-23). Splits the routed FFN into router-sync / expert-staging / kernel-launch / whole-branch milliseconds plus staged GB and GB/s, printed every 300 syncs. It answered two questions the same morning: the per-layer router host-wait is **3%** of the branch (the device-side top-k I had nominated as the biggest decode win would have bought 3%), and expert staging is the largest single chunk. Costs two clock reads per expert when armed; the default path has none. | Attributing time inside the routed FFN, for the duration of the hunt. Arm it, run the thing, read the split, disarm. |
| `SP_G4_MOE_BISECT` | **CAPABILITY** (a bisect tool, ADR-013; made opt-in 2026-09-28). The per-op `cudaStreamSynchronize` checks at layer 0 of the routed FFN. They ran on EVERY decode token (~11 drains/token) until 2026-09-28; off, decode was +1% with output identical. | Localising a CUDA fault inside the MoE branch: arm it, run the failing thing once, read the tag, disarm. |
| `SP_MOE_EVICT_HL` | **ARMED in companion at 32 (2026-09-29); off in `sp` and in the engine default.** At 5.5 GB: bench 29.6 -> 31.45 tok/s median (+6.2%); traced resident-at-routing 0.896 -> 0.909, misses/token 25.0 -> 21.8. Earlier, decayed-frequency eviction: Replay at 6 GB, hl = 32: 12.39 -> 11.12 misses/token (18.1 -> 14.2 held out). Clean bench A/B, 6 GB, 3 rounds x 2: LRU median 28.2 tok/s, **hl = 32 median 31.2 (+10.6%, 5 of 6 runs above every LRU run)**, hl = 16 28.0. All 18 runs text-identical. The traced pair was cut short by a machine freeze (a GPU TDR in an LRU arm; see the bench doc). | For `sp` / the engine default: the same bench A/B on a second card or model (eviction is routing-dependent; this was measured on your model only). |
| `SP_G4_HF_P1` (`[decode].hf_p1`) | **ARMED in companion 2026-10-19 (operator), for an evening of parity on her own turns; off in `sp`.** **CAPABILITY** (an instrument; the host-free layer's P1, 2026-10-19). It maps the expert slot table for the GPU, runs a device top-8 speculation after each decode router, and logs disagreements with `moe_topk_host`. It never changes output: bench A/B, 4 runs each arm, all `61002ecb531699f8`, no speed cost beyond noise. 15,360 bench layers had 0 set, 0 order and 0 residency disagreements. | Arm in companion for an evening to measure parity on her own turns (the run before P2). P2 itself, which acts on the speculation, gets its own knob and its own row. |
| `SP_G4_HF_P2` (`[decode].hf_p2`) | **CAPABILITY** (the host-free layer's P2, built through step P2.3 on 2026-10-20; off in both profiles). At `0` and `2` it changes no output; **`1` now SERVES** (P2.3, below), and is the first setting that changes how decode runs, not what it outputs. `1` or `2` allocates P2's mapped block (handshake words, combine list, CPU rows, and since P2.3 the published logits and expert input). `2` also times the decode MID on the GPU: `%globaltimer` stamps at the end of B[L], before the grouped hit GEMVs, and after the combine. It prints `[g4-hf2] P2.0 timing: ...` (GPU idle before the hits, and the MID span, in ms per token) every 256 decode tokens. Until P2.3, `1` (serve) did nothing more than allocate the block. The bench A/B of `P2-off` against `P2-time` (`var/bench/ab_p2_1019.py`) is pending. **P2.1 (built 2026-10-19), still serving nothing:** at `1` or `2` the expert cache keeps a second, mapped slot table `g_ec_dmap` that the device top-8 speculation reads instead of `g_ec_map` (which goes back to host-private, even with `hf_p1` on). A key is published there only after its slot's copy has landed, and invalidated, behind an event the copy waits on, before its slot is evicted. `2` also counts and prints `[g4-hf2] P2.1 table: pending-visible N, victim-in-spec M, published P, invalidated I` with the timing line (pending-visible must stay 0), and the timing line splits the MID span into `hits GPU` and `wait for host`. The test-only mutant `SP_G4_HF_P2_MUTANT_EARLY_PUBLISH=1` (unmapped; serve.py strips it) publishes at copy issue and must drive pending-visible above 0. Bench `var/bench/run_p21_1019.py` pending (since measured: pending-visible 0 vs 7,141 for the mutant). **P2.2 (built 2026-10-19), parity only, still serving nothing:** at `2`, each eligible decode layer also runs a list-driven shadow beside today's MID, which still serves: the hit experts are launched right after B[L] from the device top-8 speculation (`k_gemv_q4b_dp4a_grp_hf`, grid.y 8, slot from the speculation row), then 8-row GELU and quant into P2's own buffers; after the host top-8 the host writes a combine list (ascending expert id over the true top-8, today's float weights, GPU rank rows or mapped CPU rows) and `k_moe_combine_ord_hf` sums it into a shadow accumulator that is compared bit for bit with today's. It prints `[g4-hf2] P2.2 parity: layers N, bit-identical B, differ D, skipped S (concurrent C), worst relL2 X` with the P2.1 line (differ must stay 0). A layer is skipped as concurrent, and P1's parity count and the eager speculation kernel are skipped too, when another forward (a oneshot, the reflection, recall, capture) was in flight anywhere between the previous layer's MID and this layer's compare; today's MID is untouched. `2` adds a per-layer stream sync (the compare) and the shadow's GPU work, so it is slower. The test-only mutant `SP_G4_HF_P2_MUTANT_RANK_ORDER=1` (unmapped) builds the list in rank order and must drive differ above 0. Bench (`var/bench/run_p22_1019.py`): hash unchanged in all 14 runs, parity 15,360/15,360 bit-identical, mutant differ 4,020/4,020; the shadow's speed (1.3 tok/s, a mapped read per GEMV warp) and its silent stop after a few oneshots (a reused scratch address) were fixed the same night; `var/bench/run_p22b_1019.py` re-checks both; on her own turns P2.2 parity came to 115,200 of 115,200 layers bit-identical. **P2.3 (built 2026-10-20), `1` SERVES ("P2-lite"):** on each eligible decode layer MID's `cudaStreamSynchronize` is gone. Right after B[L], `k_hf23_publish` copies the speculation row, the router logits and the experts' input into mapped memory itself, fences, and writes `pub`; the hit experts launch from the speculation; the host spins on `pub` (100 ms bound), runs today's `moe_topk_host` on the published logits and today's CPU experts on the published input, sends the ascending-id combine list and the CPU rows by DMA, and launches `k_moe_combine_ord_hf` into the real accumulator; `moe_admit_flush` runs after the combine. Ineligible layers (the static conditions, unallocated buffers, `SP_MOE_TRACE`, `SP_G4_MOE_GROUPED=2`), layers with another forward in flight, and the rest of a token after a timeout (full sync first) run today's MID. It prints `[g4-hf2] P2.3 serve: layers N, served S, fallback F (timeouts T, concurrent C, ineligible I), publish->host p50/p99 X/Y us, wait for host Z ms/token` every 256 decode tokens. Test-only mutants (unmapped): `SP_G4_HF_P2_MUTANT_D2H_LOGITS=1` (the host reads B[L]'s unsynced D2H'd logits and counts how often they differed from the published copy) and `SP_G4_HF_P2_MUTANT_FALLBACK=N` (every Nth served layer takes the fallback). Bench `var/bench/run_p23_1020.py` pending; her model changed on 2026-10-20, so P23-off's hash is the new baseline. | Each step of `docs/superpowers/plans/2026-10-19-host-free-layer-p2.md` passing on the bench with an unchanged hash in every arm (`61002ecb531699f8` through P2.2; P23-off's on her new model from P2.3): P2.1 (device slot table, pending-slot counter 0), P2.2 (shadow parity 0 not-bit-identical over >= 7,680 layers and an evening of her turns), P2.3 (P2-lite serving: hash unchanged against P23-off on the new model in every arm, timeouts 0 on the bench, the D2H mutant's count recorded), P2.4 (bounded device wait, abort-and-rerun mutant clean). Arm `1` in companion only after P2.4's evening on her stack, with the operator's OK. |
| `SP_MOE_BUCKET_PIN` | **MEASURED**: no gain on decode (2026-09-28, n=3, 17.12 vs 17.5 tok/s), and the grouped decode path does not use the bucket copies at all. | A prefill A/B showing the per-expert bucket H2D matters there (prefill is the only path that still takes it). |
| `SP_G4_NAN_PROBE` | **CAPABILITY** (a bisection tool, added 2026-08-23). A CUDA fault announces itself; a NaN does not — it rides the residual forward in silence and the first thing that notices is something far downstream with no idea where it came from. Tthe operator's reports the FIRST layer and stage at which the residual goes non-finite. It costs a D2H + `cudaStreamSynchronize` **per layer**, which on decode is ~30 syncs per token — a real tax on her turns, so it is a tool and not a guard. It found the routed-capture NaN at L=13 the day the MoE seam opened. | Bisecting a non-finite residual, for the duration of the hunt: arm it, run the failing thing once, read the layer, disarm. |
| `SP_G4_KV_AUTOFIT` | **MEASURED**: superseded on this profile by explicit KV sizing. `pmax` 12096 is a hard sm_75 shared-memory ceiling (`pmax × 4 B` static shared, 49,152 B available), not a tuning choice, and the ~3.5 GB of slack is deliberately reserved for WDDM. Note this one defaults **ON** in `build_env` and is turned off by the live profile. | ~~A decode attention kernel that pages the score array~~ — **that kernel landed 2026-08-23 (tiled decode/prefill) and live `pmax` is 20000**; the 12096 ceiling above is history from the pre-tiled kernels. Autofit itself stays off because explicit KV sizing on this box is a decision, not a fallback — but the old arming sentence is no longer the reason. |
| `SP_KV_PREFILL_BATCH_SUFFIX` | **ARMED 2026-08-20 05:45, condition met the same night it was built.** Upgrades the CONT arm from full re-batch to SUFFIX-ONLY batch: `gemma4_kv_prefill_batched_from` ropes/attends/sinks the n new tokens at absolute positions `[P, P+n)` against the live prefix (globals extend the linear cache in place; SWA-under-ring attends a gathered `[prefix-tail \| suffix]` comb because sinking would overwrite slots the batch still needs), then the same continuation-safe snapshot round-trip. RECEIPTS — kvdiff `mode=suffix` (n=1200): control byte-identical, `live_k_first_bad_pos == split` EXACTLY (prefix untouched at the byte level), differing values 10.6% ≈ the suffix fraction, divergence at or below the proven-coherent cold-batch baseline. LIVE (20:00Z): two `mode=suffix-batch` firings at prefix 6687 — suffix 1499 in 31.6 s and suffix 4346 in 92.1 s (21 ms/suffix-tok blended), the 1499 turn read by eye: coherent, in voice. Same shape cost 96 s full-rebatch the night before. | (Now ON on companion.) Disarm only with a degenerate `mode=suffix-batch` turn's receipt — CONT then falls back to full-rebatch. WIDENED 2026-08-20 06:46, arming condition met the same hour: five decomposed timing lines showed the snap dance is 248–315 ms flat (NOT the blend's bogeyman) and the batch forward runs ~19 ms/tok + ~2 s setup — so the trigger dropped from `full_rebatch_min_suffix` (~1,300 at a 6.7k prefix) to the 64-token alloc floor (`suffix_batch_min_suffix`, break-even n≈38). Measured live at the common shape: 111-tok suffix 4.4 s (was ~10), 291-tok 7.6 s (was ~24). A declined suffix batch below the full-rebatch break-even falls straight to per-token — a fallback that costs more than what it replaces is not a fallback. |
| `SP_KV_PREFILL_BATCH_CONT` | **RE-ARMED 2026-08-20 — the arming condition was met, and the row's history is the lesson.** The 2026-08-03 02:40 word salad (suffixes of 5309) happened BEFORE that same day's 16:0x fix that made the snapshot capture mint the prefix with the same kernel as the suffixes — the salad's cache was float-prefix/int8-suffix mixed, and the arm was never retried after the cure. Condition met in full: kvdiff sweeps on `/v1/debug/kvdiff_batch` (pos0 bit-stable across n=1..128; the n-growing deep-layer divergence is GEMV-int8/GEMM-float regime chaos, self-consistent, same as the proven-coherent cold batch), plus a live warm turn — `warm_suffix=1396, prefix=6518, 12.1 ms/tok` — read by eye: coherent, in voice. Receipt in `profiles/companion.toml`. Gate: `g_kvdiff_batch.py`, `g_batch_cont_guard.py`. | (Now ON on companion.) Disarm again only with a degenerate BATCH-PREFILL-CONT turn's receipt in hand — not on vibes. |

### 9. Harness-side — dark on the live profile, surfaced by the widened G-OFFLEDGER derivation (2026-08-19)

The gate's old regex matched exactly one spelling of "boolean knob" and was blind to 26 of 54 —
including `SP_RESEARCH`, the knob whose off state is the whole G-LOOKING incident (she narrated
research she had not done because the tool was dark and nothing said so). The derivation now
walks `build_env`'s AST, and these eight surfaced on the first run. Every one was off for a
reason; none of the reasons were written down.

| Knob | Why off | What would arm it |
|---|---|---|
| `SP_RESEARCH` | **CAPABILITY, deliberately held.** Grok/xAI research tier: costs minutes per call and reaches off the machine. The honesty rule ships with it (`persona/37-thinking-tiers.md`, same knob). Gate: `harness_tests/g_research.py`. | Flip `research.enabled` when the operator wants her reaching the web; watch the first receipts in `var/research` against what she claims (`harness_tests/g_looking.py` holds the claim-hold). |
| `SP_GAMES` | **CAPABILITY, parked by the operator.** The board tools re-register from the registry on next serve; `harness_tests/g_games.py` proves the rules with perft independently. The profile's own ARMING CONDITION: "flip to true. That is genuinely all." | When he wants to play something, or the board becomes a thing in the room rather than eight names in a list. |
| `SP_AMBIENT` | **RE-ARMED 2026-08-21 (his order), with the quiet guard.** Off 2026-08-03 → 2026-08-21 as a CUDA-fault suspect (a capture landed at the tail of a lockup). Re-armed not silently: the co-suspect resident TTS server had retired to the xAI API (zero VRAM), and a due capture now WAITS for `ambient_quiet_s` of no activity — his turns, her kairos/solo work, the daemon — before the shutter opens (`harness/senses/ambient.py::_activity`), so it can never again fire into a busy GPU. Still vetoable live via `senses.ambient`. Gate: `harness_tests/g_senses.py` (§quiet guard). | **THE WATCH IS STILL OWED**: if CUDA faults resume with the timer on, back to `false` — and the fault is then the vision forward's, not the schedule's, which is the experiment's other arm answered. |
| `SP_AMBIENT_ON_BOOT` | **DELIBERATE, not deferred** (2026-08-21, the operator's call: "if we leave it as is it will just become a possible issue down the road"). After a start/bounce the kairos activity state is empty, so the quiet guard's recency signal cannot testify and an overdue capture would fire open — one did, 11 minutes into a boot. Off means boot counts as activity: the first capture waits a full quiet window from process start. Same shape as the kairos act-first-at-bounce knobs, defaulted the same way. Live toggle `senses.ambient_on_boot`. Gate: `harness_tests/g_senses.py` (§boot counts as activity, mutant-killed). | Flip it if he decides a photo of the room right after boot is a feature ("she looks around when she wakes") rather than a leak past the guard. Nothing else is waiting on it. |
| `SP_POUW_MINING` | **MEASURED AGAINST.** Mining was an unconditional `tokio::spawn` — ~1.03 synthetic receipts/second for 773 minutes into an unbounded Vec nothing read. | The mesh/DHT work actually needing receipts, with a reader and a bound. |
| `SP_BACKUP_EPISODES` | **MEASURED — disk arithmetic.** `var/memory/eps` is 1.2 GB of KV snapshots; hourly copies would fill the disk in a day. The registry that references them IS backed up — a restore loses replay fidelity, not the record. Gate: `harness_tests/g_backup.py`. | Episode storage becoming incremental/deduplicated, or a backup target that is not the same disk. |
| `SP_SPINE_TOOLSET` | **MEASURED AGAINST (live-play 4).** The per-turn toolset swap rewrites the system prompt, diverging the persist-KV cache at token 0 — a full re-prefill of the conversation; building/code messages stalled for minutes. Coding tools live in the load-on-demand index tier instead. | A toolset swap that does not touch the system prompt (e.g. tool-tier selection below the prompt seam), measured against the persist-KV hit rate. |
| `SP_MEM_STORE` | **CAPABILITY, retired — the daemon's `store_verb` write path.** One of the two daemon writers G-ONEWRITER exists for: registry writes with `speaker` hardcoded, no status, no admission, no firewall, and zero model inference. `serve.py` refuses to boot any profile arming it while `agent.authority = "spine"`. Gate: `harness_tests/g_onewriter.py` (count tracks the profile count; 13/13 on today's two profiles). | Only a deliberate move of memory authority back to the daemon (`authority != "spine"`), which is an architecture decision, not a knob flip. |
| `SP_B4_NIGHTSHIFT` | **CAPABILITY, retired — the daemon's `growth` write path.** The other daemon writer; same refusal in `serve.py`, same gate. The 2026-07-12 "one memory authority" fix turned this one off and missed `store_verb` — the pair is why the refusal walks *both* flags on *every* profile. | Same condition as `SP_MEM_STORE`, and never separately from it. |
| `SP_VOICE_EAR` | **CAPABILITY — a fallback selector.** Forces the legacy CTC "ear" over the native encoder-free audio path (`voice/service.py` prefers native — raw audio into the model's own `embed_audio` projection — when available; the CTC ear was a transcription substitute). Mapped through the door 2026-08-19; before that it was a getenv no served stack could reach. | Debugging the native audio path, for the duration of the hunt. |
| `SP_MCP_UNSANDBOXED` | **CAPABILITY, held by design (2026-08-19, operator's call: sandboxed-first).** The FastMCP server used to register the UNSANDBOXED read/write/list and run_shell/run_powershell/run_python under bare names — the exposure agent.all_tools() deliberately shadows. Default surface is now the workspace-rooted file tools + web + clock; this knob arms the executors. Gate: `harness_tests/h_mcp_server.py` (asserts both surfaces). | An external MCP client that genuinely needs shell/python on this machine, armed knowingly for that client — never as a convenience default. |
| `SP_VOICE_SOFT` | **MEASURED AGAINST (KAI-4 P1).** Restores the softmax(τ=0.2) blend of embed rows in the ear; at V=217 the blend is too blurry for the model to read, so the default hard-selects the argmax embed row — the exact row it was trained on (`voice/ear.py`). | Evidence the soft blend reads better at some future V — a paired voice run, not a hunch. |

### 10. Disconnected surface, on the record (2026-08-19 audit)

Not knobs — code with no live caller, written down so "wired to nothing" stays a recorded
state rather than a rediscovery. (The preamble's five 2026-07-30 instances got knobs or
rows; these did not.)

| Surface | State | What would arm it |
|---|---|---|
| `harness/skills/invariance.py` | Tier-3 mathematics (FIN/USE admissibility), consumed only by `harness_tests/g_sem_admissible.py` — 21/21, proven, unreachable from any live path. | The SEM invariance family reaching the phase that demands admissibility checks at runtime (docs/INVARIANT-ROADMAP.md); until then it is a proven library waiting for its consumer, and the gate keeps it true. |
| Seven daemon routes: `/v1/chat/stream`, `/v1/dialogue`, `/v1/dsp/echo`, `/v1/dsp/model_info`, `/v1/mesh/peers`, `/v1/receipts`, `/v1/debug/kdiff` | Registered in `routes.rs`, zero callers across harness/ui/tools/serve.py. Same shape as the retired PoUW spawn — live Rust surface with no consumer. | Each names its future consumer (mesh/DHT work, the DSP lane, dialogue runner). Removal is a Rust-side decision with its own commit; a route must not just fall out of the table silently. |
| `spine.recall_decider` vs `memclass.py` | The declared class→delivery registry is consumed by self_model/okf_mem/serve — and NOT by the live recall decider, which branches inline (registered at the decider itself). | A paired live run measuring the declared deliveries (`self-fact`→recite, `same-template`→systemecho) against today's plain-note behaviour. |
| The agency loop family: `agency_round` / `run_agency_loop` / `run_agency_scheduler` in `harness/control/agency.py` | A model-driven memory-maintenance loop — fully built, green-gated (`harness_tests/g_agency_loop_e2e.py`), reachable from NO live path: app.py deliberately does not start the scheduler (its own comment: "it also fires agency_round(), an open-ended MODEL turn"). Written down 2026-08-25 so the green suite stops implying a live loop. DEFANGED WHILE DARK (2026-08-24, audit B4): `AGENCY_PROMPT` told the model, four separate ways, to `forget()` rows on its own judgement — the retiring verbs are gone from the vocabulary AND `forget` is stripped from the toolset the round is handed, so the day a caller appears the prompt is already the policy: redundancy/contradiction is REPORTED, retiring is the operator's call, the store's own supersede machinery tombstones changed facts unasked. | A DECIDED autonomous-loop design: an explicit architecture decision that she runs unattended maintenance turns — with its own budget, receipts through the ledger, and the operator's sign-off — never a stray caller wiring `run_agency_scheduler` in because it was there. Removal is equally acceptable; what is not acceptable is a third state where it drifts back reachable. |
| ~~harness/interceptors (the CosySim pipeline)~~ — **DELETED 2026-08-25** (`git rm`; history keeps it) | Recorded as a row-note, the §10 convention for surfaces that LEAVE: the package (build_pipeline + four stages, among them PersonalityStateInterceptor — a complete, never-run SECOND AUTHORITY over persona.md, priority 72, write_state and all) had no live constructor anywhere; its only callers were a smoke test and one gate leg, i.e. green suites over code no live path could reach, in the exact subsystem where a second writer is most dangerous. The live authorities it duplicated: persona tags persist through `harness/control/spine.py`'s `persona_shift` executor → `apply_personality_tags` (gate: `harness_tests/h_personality_tags.py`); reply stripping lives in the stream processor. Residue, on the record: `make_interceptor()` at `harness/personality/interceptor.py`:414 now has no consumer and lazily imports the deleted module — left in place because it shares a file with the live tag recognisers (not this cleanup's blast radius); it raises ImportError if ever called, which is louder than silently constructing a second persona writer. | Nothing arms a deletion. If a pre/post-call pipeline is ever wanted again it is a new design with a live consumer named FIRST — and `make_interceptor` goes with the next touch of `harness/personality/interceptor.py`. |

---

### 11. The aux sidecars (`SP_AUX*`) — LFM2.5, off in build_env, armed on companion (2026-08-20)

The full design, boundaries and roadmap live in **docs/AUX-MODELS.md**; this row keeps
the ledger's own invariant: default-off in `build_env`, on only where a profile says so.

| Knob family | Why off by default | What would arm it (and what did) |
|---|---|---|
| `SP_AUX` (+ `SP_AUX_EMBED_URL/CHAT_URL/CHAT_MODEL/API_KEY_FILE/INDEX_DIR/ARCHIVE_GLOBS`) | **CAPABILITY.** CPU sidecar models (deep recall over every transcript, web page-reading, yes/no judging). Dark sidecars are contractually invisible: every caller keeps byte-identical pre-aux behavior (H-AUX §1 proves the dark contract; §4 proves aux can never write memory). The API token travels as a FILE path because this repo is public. | `aux.enabled` in the profile. Armed on companion 2026-08-20 with the embed sidecar autostarted from LM Studio's own backend pack, CPU-pinned — the 2060 stays 100% Gemma's (ADR-KAI6). Gate: `harness_tests/h_aux.py`, 36/36 offline. |
| `SP_KAIROS_JUDGE` (+ `SP_KAIROS_JUDGE_ACTIONS`) | **CAPABILITY, and a deliberate policy change: the sidecar may veto her unprompted turns.** worth_saying()/solo_did_the_thing() rule AFTER generation, so every dropped impulse cost 60–110 s of 26B prefill — measured 2026-08-20 morning: a turn every 60–90 s, GPU pinned 99%/84 °C, much of it heat that bought silence. The pre-judge moves "worth a turn?" to the CPU 1.2B BEFORE any GPU work. Boundaries (H-AUX §6): fail-OPEN on any failure (infra must never silence her), REMIND never gated (promises are kept, not judged), and the sidecar never sees or shapes what she says. | `aux.kairos_judge` in the profile. Armed on companion 2026-08-20 09:xx on the operator's explicit call ("arm it, A/B it today"). A/B reads from `[kairos] sidecar pre-judge` lines vs TURN-PHASE cadence in var/daemon.log. Disarm: one profile line. |
| `SP_AUX_WATCH_JUDGE` | **CAPABILITY.** The watch poll's YES/NO one-shot moves to the CPU sidecar (was 6.6–78 s of GPU per poll). Safe to offload because the dangerous failure — a hallucinated YES — is caught at the DOOR: `watch.check()` re-grounds every YES against the evidence whoever judged, and a bare/ungrounded YES is refused (H-AUX §7). The 26B `_judge` remains the fallback on any sidecar failure or unrecognizable shape. | `aux.watch_judge` in the profile. Armed on companion 2026-08-20 alongside the kairos judge. |
| `SP_AUX_RERANK` (+ `SP_AUX_COLBERT_URL`) | **CAPABILITY, evidence-thin — built dark on purpose.** ColBERT late-interaction rerank over deep recall's CLS candidates (`sidecar/rerank.py`): widen to top-50, MaxSim reorders, top-k out. The contract is gate-held (H-AUX §9): any failure — knob off, dark token door, wrong response shape — returns the CLS order; rerank may reorder, never lose. Needs its own llama-server (`--pooling none`, :8812, LFM2.5-ColBERT-350M). | A measured deep_recall miss: CLS top-4 returning the wrong moment on one of his real "do you remember" queries, and this stage fixing it. Live verification of the `--pooling none` response shape is part of the same receipt. |
| `SP_AUX_CONSOLIDATE` | **CAPABILITY, dark on purpose — it writes into HER memory.** Routes the consolidator's `_chat` (summaries + fact extraction, all stamped `inferred` regardless of author) through the CPU sidecar with the model one-shot as fail-open fallback. Extraction is squarely the small model's job, but a consolidator paraphrase becomes a memory row, so the bar is higher than speed. | A side-by-side read: run one real day's consolidation both ways, compare the minted facts line by line, and arm only if the sidecar's are as faithful. The comparison is cheap now — `SP_AUX_CONSOLIDATE=1 python -m harness.skills.conversation_memory` on a copy vs the night job's output. |

### 12. The engine seam — `SP_ENGINE_KIND=openai` and its knobs (2026-08-21, the Kairos plan Phase 3)

| Knob | Why off / state | What would arm it |
|---|---|---|
| `SP_ENGINE_KIND` (`[engine].kind`) | **`sp` on every existing profile — the Rust sp-daemon, unchanged.** `openai` is what `profiles/companion.toml` sets: the harness talks to any `/v1/chat/completions` server (LM Studio, llama-server, vLLM, a cloud) through `harness/inference/backends/openai.py`, and every seam that needs a daemon-only capability checks `client.supports` and degrades with a stated loss. Gate: `harness_tests/g_backend_seam.py` (the real client against an in-process fake). | It is not "off" — it is a choice per profile. Hers stays `sp`; the public Kairos framework ships `openai` as its default. |
| `SP_ENGINE_VISION` (`[engine].vision`) | **OFF by default.** Under the openai backend, sight sends the picture as a standard `image_url` content part instead of residual frames — only if the endpoint is multimodal. | Set it on a profile whose endpoint accepts image parts (LM Studio with a vision GGUF, vLLM with a VLM); `sight._describe` then routes through `get_client().chat`. |
| `SP_ENGINE_MARGIN_APPROX` (`[engine].margin_approx`) | **OFF by default — an approximation, said so.** Without the daemon's `eot_margin` the kairos CONTINUE/EXPAND impulses are dark (REMIND / SOLO / MUSE / CHECK_IN live). On, a `finish_reason == "length"` reads as "cut off" — crude, no magnitude, so the scheduler gives it the SHALLOWEST cut-off the policy recognises (`continue_margin - 1.0`) and therefore the longest continuation delay: a guess should not also claim urgency. **Until 2026-09-02 the backend set margin `0.0` and this knob did nothing whatsoever** — 0.0 is above `continue_margin` (-18.50), so it read as a comfortably finished turn. Anyone who turned it on got silence and no way to tell. G-CONTINUATION-MARGIN §2. | A measured look at how often a length-stop on the chosen endpoint is a real mid-thought cut; until then the honest default is dark. |
| voice-in under `openai` | **OFF structurally.** The ear produces residual audio frames and a foreign endpoint has no door for them; `voice/service.py` says so as a reply instead of crashing. | `[engine].asr_url` → `/v1/audio/transcriptions` then a text turn — reserved, not built. |

### 12b. `kairos.continue_enabled` — she finishes a cut-off thought *(recorded 2026-09-02)*

| Knob | Why off / state | What would arm it |
|---|---|---|
| `kairos.continue_enabled` | **OFF by default, by the operator's decision (2026-09-02), and MEASURED before it was taken:** 758 continuations withheld and the last `SPOKE (continue)` on 2026-08-20 08:12, i.e. the lane had produced nothing in thirteen days. His words: *"i'm unsure about continue, lets default it to off. it always seems to create problems and slow downs."* Gates the whole `eot_margin` block, so it takes **EXPAND with it** — both lanes read the same signal and disabling one would ship half a decision. **It had already been dark for thirteen days by accident:** arming `quiet_after_him_s` to 300 on 2026-08-20 made the lane unreachable, because a continuation is decided seconds after his turn and that gate wants five minutes of his silence. 758 withheld; last `SPOKE (continue)` 2026-08-20 08:12. So this changes nothing today — it turns an accident into a decision, which is the point: a lane that is off by side effect comes back by side effect. | Set `kairos.continue_enabled = true`. **And check the second gate**: with `quiet_after_him_s` at 300 the lane is still unreachable, so arming this alone will look like it did nothing. The open ledger card `quiet-after-him-vs-continue` is that decision and it is his. Verified reachable 2026-09-02 by driving one live cut-off turn with the quiet gate temporarily at 0 — margin -28.39 → continue, and she resumed mid-sentence. Gate: `G-CONTINUATION-MARGIN`; the knob's own both-ways legs are in `G-TUNING`. |

### 13. `presence.mode` — Narration / Company / Lucid Dream *(recorded 2026-08-22)*

| | |
|---|---|
| **Code** | `harness/kairos/impulse.py` (`MODE_TURN`, below REMIND/SOLO, above CHECK_IN), `harness/kairos/presence.py` (the three registers, the cue, the whisper/soft wrap, the question trim), `harness/skills/library.py` (the shelf: `var/library/`, bookmarks as positions), the presence window (`ui/src/apps/Presence.jsx`) |
| **Off means** | she speaks only as kairos allows — no mode turn, no reading aloud; the shelf tools still exist (`presence.read_tools`) |
| **Arming condition** | his — the presence window's **narrate now / keep me company / dream now** buttons (or Settings → "Presence — her modes" → Mode), or simply asking her (`enter_mode` / `leave_mode` are her tools): an asked-for mode starts STRAIGHT AWAY — ahead of the idle floor and quiet-after-him — and then keeps its cadence; `company` is the softest first step; drop a `.txt` / `.md` / `.epub` into `var/library/` and hand it to her (or she picks it up herself) for reading |
| **Guards that stay on** | the presence clock (A), quiet-after-him, its own hourly cap (12), `user_turn_active`, shutdown, `worth_saying` judged against her LAST MODE TURN (a dream repeated word for word is dropped); a mode never asks a question (trimmed at the seam) and never ends mid-line (`presence.finish` cuts back to the last full sentence) |
| **Ambient is not conversation** (2026-08-22) | a mode turn does NOT count as the room being busy: it bounds the cooldown (nothing speaks on top of anything) but is excluded from the presence clock the OTHER actions measure. Measured before the fix: two hours with lucid armed at 240 s = 29 mode turns, **zero** speak-ups and **zero** of her own time. After: her own time and her speak-ups keep their own cadence alongside it |
| **On a bounce** | an armed mode starts before he has spoken — the tick seeds a conversation from the day (forced; `kairos.seed_on_boot` is about her speaking first on her own) — but only once the prefix is HOT (`set_warm_ok`): she never starts a mode into a cold prefill |
| **Per mode** | cadence `presence.every_<mode>_s` (240 / 600 / 300), length `presence.len_<mode>` (320 / 90 / 700 tokens); each turn rotates a BEAT (`presence.BEATS`), names what she said last time so she does not repeat it, and carries a fresh sampler seed |
| **Watch for** | the hourly count; a mode turn landing inside his turn (it must not — G-PRESENCE-MODES §1/§5); `presence.voice` off = bubble only |
| **Gate** | `python harness_tests/g_presence_modes.py` |

### 14. `aux.auto_recall` — the candidate lane (parallel deep recall) *(recorded 2026-08-22)*

| | |
|---|---|
| **Code** | `harness/server/app.py` `_start_lane` / `_lane_lines` (the pre-turn spine block), `harness/sidecar/archive.py::search_async` |
| **Off means** | her `deep_recall` TOOL still works when she reaches for it; nothing searches the archive on its own |
| **Arming condition** | the H-AUX-RECALL receipt (`harness_tests/h_aux_recall.py`, `gates/AUX-RECALL-<date>.md`) shows the lane finds moments the spine misses on a set of her real "do you remember" questions; then flip `aux.auto_recall` in the librarians window |
| **Guards that stay on** | QONLY (only turns that ask), early exit at `aux.early_exit_hits` spine facts, a bounded 1.5 s join, a 0.30 score floor, at most two labelled moments, never a write |
| **Gate** | `python harness_tests/g_aux_librarian.py` §6 |

### 15. `sight.backend` — which eyes she uses *(recorded 2026-08-22; a CHOICE, not an off switch)*

| | |
|---|---|
| **Code** | `harness/skills/sight.py` (`_describe` routes, `_scrub` shared, `sight_tools` arms), `harness/skills/sight_vl.py` (the aux chat door with an `image_url` part), the senses window's "eyes" row and chip |
| **Default** | `engine` — today's behaviour byte-identical: the served model's frames into the engine, or the seam's `image_url` on a foreign endpoint, else "not available" |
| **The other choices** | `aux_vl` — an LFM2.5-VL GGUF served by LM Studio (`sight.vl_model`); keeps the GPU the model's, costs one CPU/GPU VL call per look; needs the door up and a model chosen (the chip says `eyes: dark` otherwise). `openai` — the seam's `image_url` regardless |
| **Why engine stays default** | the model's own vision tower is the one that knows her room; the VL door is the cheaper eye for the hourly look when the GPU is busy — the operator's call, measured look by look |
| **Gate** | `python harness_tests/g_sight_backends.py` |

### 16. `sleep_confidence` — the socket is built and nothing fills it *(recorded 2026-08-26)*

| | |
|---|---|
| **Code** | `harness/telemetry/store.py` (the kind), `ingest.py` (bounded 0–100), `body.py` (`read()` ranks it above our own estimate and labels the source), `ui/src/apps/Body.jsx` (rendered with its provenance) |
| **Default** | **nothing writes it until Home Assistant is configured** (2026-08-26: the framework now exists — `harness/homeassistant/`, [`HOME-ASSISTANT.md`](HOME-ASSISTANT.md)). With no token the seam falls through to `sleep_estimate()`, which is labelled `inferred` / `crude` and returns the terms that produced it |
| **Why it is empty** | the only two sources are both out of reach today. **The watch cannot**: every sleep-capable sensor on the Watch4 (`SContext`, `movement`, `wrist_down`) is `perm: com.samsung.permission.SSENSOR`, a signature permission — verified by enumerating the device, not assumed. **Google's Sleep API can**, and it is what Home Assistant's "Sleep Confidence" sensor is — a Play Services classifier on the phone, ~10 min cadence — but reaching it means linking `play-services-location` |
| **What arming it costs** | the gradle-free build. The agent is **16 KB** and builds with `aapt2 → javac → d8 → apksigner` *only because it touches no androidx*. GMS drags in androidx, a dependency chain, core-library desugaring, and an APK in the megabytes. That is a real trade and it is **his to make**, not a thing to slip in |
| **Armed by** | dropping a long-lived token in `var/ha_token`. The framework polls every 60 s and fills the socket; nothing else changes. |
| **Arming condition — either** | (a) the **Home Assistant framework** lands (deferred to its own framework by the operator's call, 2026-08-26) and posts its `sensor.sleep_confidence` into `/v1/telemetry/ingest` as this kind — no APK change at all, which is why this is the preferred lever; or (b) he decides the accuracy is worth the build, and the agent gains a GMS variant with the size measured and recorded here |
| **What must stay true either way** | the estimate keeps its own name and its `sleep_terms`. A classifier's number and ours must never render alike — the panel colours the bar by source for exactly this reason |
| **Gate** | `python harness_tests/g_telemetry.py` §8c |

## `SP_KV_PREFILL_DP4A` — the fused Q4 prefill GEMM, off because it is slower

| | |
|---|---|
| **What it is** | `gemm_q4b_dp4a_batched` + `k_gemm_q4b_dp4a` — the batched prefill matmul done as a fused Q4xint8 dp4a GEMM instead of `k_dequant_arena_q4b` + `cublasSgemm`. llama.cpp's approach, already written here, complete, with a clean decline (returns 0 and the caller falls back). |
| **Why it is off** | **It is ~18% SLOWER** on this card. Measured 2026-09-12 over three pairs on a 3,750-token prefill: off 14,849 / 16,179 / 17,919 ms, on 18,469 / 19,740 / 20,070 — every "on" run above every "off" run. And it quantises activations to int8, so at temperature 0 it **changes her words**: the same prompt gives *"It appears your text was cut off after a…"* off and *"It looks like your text got stuck in a r…"* on. That is a precision reduction reaching output, not reduction-order noise. |
| **How it was found** | It was not ledgered and not mapped. `serve.py` strips every unmapped `SP_*` (G-ONEDOOR: an unmapped knob does not exist), so it could not be armed in her stack even deliberately, and nothing recorded that it existed. Both rules of this document were missing at once. |
| **Armed by** | `[decode].prefill_dp4a = true`. It is MAPPED now and defaults false. My first draft left it unmapped, reasoning that something slower which also changes her words should not be one profile edit away — and `g_offledger` refused it, correctly: an unmapped knob is WORSE, because it cannot be armed through the door, cannot be tested through the door, and is invisible to every gate that reads the mapping. That is the rule this document exists to serve. The arming condition below is what keeps it off, not its absence from `serve.py`. |
| **Arming condition** | `k_gemm_q4b_dp4a` beats `volta_sgemm_128x64_tn` on a measured prefill AND the output difference is shown to be acceptable — the first is a kernel-tuning job (cuBLAS's is hand-tuned assembly; ours is not), the second is a quality call that is the operator's, not mine. Both, or it stays here. |
| **The better lever, untested** | fp16 + tensor cores: dequantise to `__half` and `cublasGemmEx(CUDA_R_16F, …, CUBLAS_COMPUTE_32F)`. Turing sm_75 has tensor cores for fp16 and none for fp32, so today the engine uses none. Halves the dequant write bandwidth and moves the GEMM onto idle hardware, with no change to the weight format on disk. |
| **Receipt** | `CHANGELOG.md` 2026-09-12, and `docs/BENCH-2026-09-11-llamacpp-ncmoe.md` for the trace it came out of |

## DARK CODE — named, and given a deadline rather than a shrug

`harness/skills/invariance.py` — 170 lines implementing Friedman FIN/USE §3.6.6 and
FIN/USE* locality. **Nothing on a live path imports it.** Its only importers are its own gate
(`g_sem_admissible.py`) and `sem_transforms.py`. It was named in the 2026-07-30 dark-code
audit, and it is still dark at the third pass (2026-08-23).

This is not an off-by-default knob — there is no knob. It is a module that describes the
theory the rest of the SEM stack is built on and is consulted by none of it. Recorded here
rather than silently kept, because that is the difference between a decision and a drawer.

**The decision, dated:** it gets ONE use or it goes. The use it should have is the
admissibility check on the frozen verdict table — `sem_enum.py` now computes a delta
before every freeze and refuses one that changes a ruling, and "is the resulting table
ADMISSIBLE in the FIN/USE sense" is exactly the question `invariance.py` exists to answer.
**Arming condition:** wire it into `sem_enum.py --freeze` beside the delta, or `git rm` it
(history keeps it, and `g_sem_admissible.py` goes with it). Deferred deliberately at the end
of the 2026-08-23 pass rather than deleted in a hurry: a gated 170-line module is not
something to remove without reading it, and reading it was not this session's work.

## What "off" must never mean

- **Not "unreachable".** Five things were unreachable on 2026-07-30 — not off, *disconnected* — and every one had a green gate. A knob that is not mapped in `serve.py::build_env` does not exist; `G-ONEDOOR` and `G-SEM-CONSERVE` §1 now make that structural.
- **Not "off because I was nervous".** Every row above says measured, capability, or evidence-thin. If a future row cannot say which, that is the signal to go and find out.
- **Not "off and therefore harmless to leave rotting".** Off code still has to keep passing its gate, and the gates above all run in the offline sweep. A feature that stops being exercised stops being real.
