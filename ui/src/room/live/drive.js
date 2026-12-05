// VENDORED from Avatar3 src/drive.js — do not edit here. Change it in Avatar3 and re-vendor;
// G-ROOM-LIVE fails if this body's sha256 (LF line endings) stops matching the line below.
// avatar3-sha256: c125980341ff458e4e0ed35020b70dbb14f2f668c0a64dfbdc2f29448063791e
// drive.js — makes a live avatar (tools/drive.py's live.json) behave: idle, live input, moods.
//
//   import { loadAvatar } from './avatar.js'; import { Driver } from './drive.js'
//   const av = await loadAvatar('/avatars/pink/live.json', canvas)
//   const d = new Driver(av, { seed: 1, mood: 'calm' })
//   d.start()                       // live: requestAnimationFrame
//   d.blink(); d.lookAt(0.6, -0.2); d.setMood('happy'); d.speak('hello there'); d.set('headTilt', 4)
//
// The idle is a function of (seed, time) only, so update(t) with a stepped t is a repeatable
// capture. It never loops: every wandering value is non-periodic value noise, breathing has a
// drifting period and depth, and blinks and saccades are drawn from a seeded random stream.
// No dependencies; the avatar's spec.drive section (tools/drive_defaults.json) holds the numbers.

function mulberry32(a) {
  return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
}
// 1-D value noise, two octaves, roughly in [-1, 1]; `k` decorrelates streams
function hash(i, k) { let h = Math.imul(i ^ 0x9E3779B9, 0x85EBCA6B) ^ Math.imul(k + 1, 0xC2B2AE35); h ^= h >>> 13; h = Math.imul(h, 0x27D4EB2F); h ^= h >>> 16; return (h >>> 0) / 4294967296 * 2 - 1; }
function vnoise(x, k) { const i = Math.floor(x), f = x - i, s = f * f * (3 - 2 * f); return hash(i, k) * (1 - s) + hash(i + 1, k) * s; }
function noise(t, k, ts) { return 0.7 * vnoise(t / ts, k) + 0.3 * vnoise(t / (ts * 0.37), k + 977); }
const ease = (x) => x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x);

export class Driver {
  constructor(av, opts = {}) {
    this.av = av; this.D = av.spec.drive || {};
    if (!this.D.idle) throw new Error('avatar has no drive section: build it with tools/drive.py');
    this.seed = opts.seed ?? 1;
    this.C = av.controls; this.stats = this.D.stats || {};
    this.moods = this.D.moods || {}; this.moodW = {}; for (const m in this.moods) this.moodW[m] = 0;
    this.target = opts.mood && this.moods[opts.mood] ? opts.mood : Object.keys(this.moods)[0];
    if (this.target) this.moodW[this.target] = 1;
    this.over = {}; this.overVal = {};            // live overrides: target value, eased value
    this.releasing = {};                          // released overrides easing back to the idle
    this.speechOn = this.D.speech_enabled !== false && !!this.D.speech;
    this.sv = {}; this.sw = 0;                    // smoothed viseme values and their weight
    this.lastT = null; this._reset();
    this.post0 = JSON.parse(JSON.stringify(av.spec.post || {}));
    this.speech = []; this.audio = null; this._raf = 0;
    // controls the idle wanders: every fitted mode except breath, plus named head controls
    this.modes = Object.keys(this.stats).filter(k => k !== this.D.breath && !k.endsWith('_mean'));
    this.streamId = {}; Object.keys(this.C).forEach((k, i) => this.streamId[k] = (this.seed * 7919 + i * 104729) | 0);
    // the head moves as a fraction of each control's SAFE range (idle.head, M8). Fixed amplitudes
    // (named_wander) used 12-15% of it: the live head travelled ~1.5 px in 2 minutes against
    // w031's 9 x 21 px in the source, and read as painted on.
    this.headC = ['headTurn', 'headNod', 'headTilt'].filter(k => k in this.C);
    // limb turns and the pose patches riding them (M8 step 3): spec.drive.limbs / .poses
    this.limbC = (this.D.limbs || []).filter(k => k in this.C);
    this.poseC = (this.D.poses || []).filter(k => k in this.C);
    this._resetPoses();
  }

  _resetPoses() {
    this.poseSt = {};
    (this.poseC || []).forEach((k, i) => { this.poseSt[k] = { rng: mulberry32(this.seed * 31 + 10 + i), on: false, t0: -1e9, next: 0 }; });
    for (const k in this.poseSt) { const s = this.poseSt[k]; s.next = this._poseHold(s, false); }
  }
  // how long a pose stays on (or off): drawn from idle.poses.hold, scaled so it is on `on_share` of the time
  _poseHold(s, on) {
    const P = this.D.idle.poses || {}, [h0, h1] = P.hold || [2.5, 8], share = P.on_share ?? 0.45;
    return (on ? 2 * share : 2 * (1 - share)) * (h0 + (h1 - h0) * s.rng());
  }
  _poseValue(k, t) {
    const s = this.poseSt[k], sw = this.D.idle.poses?.switch ?? 0.35;
    while (s.next <= t) { s.on = !s.on; s.t0 = s.next; s.next += this._poseHold(s, s.on); }
    const u = ease((t - s.t0) / sw); return s.on ? u : 1 - u;
  }

  _reset() {
    this.rng = { blink: mulberry32(this.seed * 31 + 1), sacc: mulberry32(this.seed * 31 + 2) };
    this.phase = 0; this.t = 0; this.blinks = []; this.nextBlink = 0.8 + 2 * this.rng.blink();
    this.sacc = { t0: -1, t1: 0, from: [0, 0], to: [0, 0] }; this.nextSacc = 0;
    for (const m in this.moodW) this.moodW[m] = m === this.target ? 1 : 0;
    this.moodW1 = { ...this.moodW };
    this.gl = [0, 0]; this.gl1 = [0, 0];          // the gaze, low-passed twice: where the head follows
    if (this.poseSt) this._resetPoses();
  }

  // ── live API ─────────────────────────────────────────────────────────────────────
  // set() EASES from wherever the control is now, and release() eases back to the idle over
  // RELEASE s. Both used to snap: headTilt 0.87 -> 8 in one frame, and back to -2.17 within 50 ms
  // on release (M4 review, visible at normal viewing).
  set(name, v) {
    if (!(name in this.C)) throw new Error(`no control "${name}"`);
    if (!(name in this.over) && this.values) this.overVal[name] = this.values[name];
    delete this.releasing[name]; this.over[name] = v;
  }
  release(name) {
    for (const k of name === undefined ? Object.keys(this.over) : [name]) {
      if (!(k in this.over)) continue;
      this.releasing[k] = { from: this.overVal[k] ?? this.over[k], t0: this.t };
      delete this.over[k];
    }
  }
  blink() { this.blinks.push(this._blinkEvent(this.t)); }
  lookAt(x, y, hold = 3) { this.look = { x, y, until: this.t + hold }; }
  setMood(name) { if (!this.moods[name]) throw new Error(`no mood "${name}"`); this.target = name; }
  setBreathRate(r) { this.breathRate = r; }
  speak(text) {
    if (!this.speechOn) return false;             // e.g. silver: no open-mouth texture to speak with
    const cps = this.D.speech?.chars_per_sec || 13; let t = this.t;
    for (const ch of text.toLowerCase()) {
      const v = 'a'.includes(ch) || 'i'.includes(ch) ? 'A' : 'e'.includes(ch) ? 'E' : 'ou'.includes(ch) ? 'O'
              : 'mbp'.includes(ch) ? 'M' : /[a-z]/.test(ch) ? 'C' : 'rest';
      this.speech.push({ t0: t, t1: t + 1 / cps, v }); t += 1 / cps;
    }
    this.speech.push({ t0: t, t1: t + 0.25, v: 'rest' });
  }
  attachAudio(el) {                             // jaw from loudness of an <audio>/<video> element
    if (!this.speechOn) return false;
    const ac = Driver.audioCtx ??= new (window.AudioContext || window.webkitAudioContext)();   // one per page
    const an = ac.createAnalyser(); an.fftSize = 512; const src = ac.createMediaElementSource(el);
    src.connect(an); an.connect(ac.destination);
    this.audio = { an, buf: new Float32Array(an.fftSize), env: 0 };
  }

  // jaw from an AnalyserNode the caller owns (null detaches). For a host that must not reroute its
  // audio: attachAudio() pulls the element into a WebAudio graph, so a suspended context would
  // silence it. Kairos feeds element.captureStream() into its own analyser instead (M6).
  attachAnalyser(an) {
    if (!this.speechOn) return false;
    this.audio = an ? { an, buf: new Float32Array(an.fftSize), env: 0 } : null;
    return true;
  }

  // ── idle pieces ──────────────────────────────────────────────────────────────────
  _p(name, fallback) {                          // idle parameter blended across moods
    const base = this.D.idle[name] ?? fallback; let v = 0, w = 0;
    for (const m in this.moodW) { const mw = this.moodW[m]; if (!mw) continue; const mv = this.moods[m].idle?.[name]; v += mw * (mv ?? base); w += mw; }
    return w ? v / w : base;
  }
  _blinkEvent(t) {
    return { t, close: this._p('blink_close'), hold: this._p('blink_hold'), open: this._p('blink_open') };
  }
  _blinkValue(t) {
    while (this.nextBlink <= t) {
      this.blinks.push(this._blinkEvent(this.nextBlink));
      if (this.rng.blink() < this.D.idle.blink_double) this.blinks.push(this._blinkEvent(this.nextBlink + 0.32));
      const mean = this._p('blink_mean'); const r = this.rng.blink();
      this.nextBlink += Math.max(this.D.idle.blink_min, -Math.log(1 - r) * mean);
    }
    let v = 0;
    this.blinks = this.blinks.filter(b => t < b.t + b.close + b.hold + b.open + 0.5);
    for (const b of this.blinks) {
      const u = t - b.t; if (u < 0) continue;
      const x = u < b.close ? ease(u / b.close) : u < b.close + b.hold ? 1 : 1 - ease((u - b.close - b.hold) / b.open);
      v = Math.max(v, x);
    }
    return v;
  }
  _gaze(t) {
    if (this.look && t < this.look.until) return [this.look.x, this.look.y];
    while (this.nextSacc <= t) {
      const [h0, h1] = this.D.idle.saccade_hold, amp = this.D.idle.saccade_amp * this._p('motion', 1);
      const g = () => { const u = this.rng.sacc(), w = this.rng.sacc(); return Math.sqrt(-2 * Math.log(u + 1e-9)) * Math.cos(6.2832 * w); };
      this.sacc = { t0: this.nextSacc, t1: this.nextSacc + 0.06, from: this.sacc.to, to: [Math.max(-1, Math.min(1, g() * amp)), Math.max(-1, Math.min(1, g() * amp * 0.6))] };
      this.nextSacc += h0 + (h1 - h0) * this.rng.sacc();
    }
    const s = this.sacc, k = ease((t - s.t0) / (s.t1 - s.t0));
    return [s.from[0] + (s.to[0] - s.from[0]) * k, s.from[1] + (s.to[1] - s.from[1]) * k];
  }

  // ── one frame ────────────────────────────────────────────────────────────────────
  update(t) {
    if (this.lastT !== null && t < this.lastT) { this._reset(); this.lastT = 0; this._advance(t); }
    else this._advance(t);
    return this.values;
  }
  _advance(t) {
    // breathing phase and mood weights integrate over time: step in <= 1/48 s so a capture at
    // any frame rate gives the same motion as live playback
    let t0 = this.lastT ?? 0;
    const tau = this.D.transition || 1.5;
    while (t0 < t) {
      const dt = Math.min(1 / 48, t - t0); t0 += dt;
      const rate = (this.breathRate ?? 1) * this._p('breath_rate', 1);
      const per = this.D.idle.breath_period * (1 + this.D.idle.breath_period_var * noise(t0, 11, 6));
      this.phase += dt * rate / per;
      // two first-order stages in series: the mood eases IN as well as out (one stage started
      // abruptly; M4 review). Each stage at tau/2 keeps the overall settling time about tau.
      const a = 1 - Math.exp(-dt / (tau / 2));
      for (const m in this.moodW) {
        this.moodW1[m] += ((m === this.target ? 1 : 0) - this.moodW1[m]) * a;
        this.moodW[m] += (this.moodW1[m] - this.moodW[m]) * a;
      }
      // visemes: low-passed (tau 60 ms) so the mouth patch does not flicker letter by letter
      // (M4 review: mouthClosed 0 -> 1 -> 0.89 -> 0 on consecutive frames)
      const sp = this.speech.find(s => t0 >= s.t0 && t0 < s.t1);
      const vis = this.D.speech?.visemes || {};
      const tgt = sp ? (sp.v === 'C' ? { jawOpen: 0.25, mouthClosed: 0.2 } : vis[sp.v] || {}) : null;
      const b = 1 - Math.exp(-dt / 0.06);
      this.sw += ((tgt ? 1 : 0) - this.sw) * b;
      if (tgt) for (const [c, x] of Object.entries(tgt)) this.sv[c] = (this.sv[c] ?? x) + (x - (this.sv[c] ?? x)) * b;
      for (const k in this.over) {
        const cur = this.overVal[k] ?? this.over[k]; this.overVal[k] = cur + (this.over[k] - cur) * (1 - Math.exp(-dt / 0.12));
      }
      for (const k in this.overVal) if (!(k in this.over)) {
        this.overVal[k] = undefined; delete this.overVal[k];
      }
      // the head follows the eyes: two first-order stages, so it starts moving after the saccade
      // instead of with it, and settles without a kink
      const fh = this.D.idle.head;
      if (fh && fh.follow) {
        const g = this._gaze(t0), c = 1 - Math.exp(-dt / (fh.follow_tau / 2));
        for (let i = 0; i < 2; i++) { this.gl1[i] += (g[i] - this.gl1[i]) * c; this.gl[i] += (this.gl1[i] - this.gl[i]) * c; }
      }
    }
    this.t = t; this.lastT = t;
    const v = {}, motion = this._p('motion', 1), [ts0, ts1] = this.D.idle.wander_timescale;
    for (const k in this.C) v[k] = this.C[k].default ?? 0;
    // fitted modes wander inside their measured spread
    for (const k of this.modes) {
      const s = this.stats[k], ts = ts0 + (ts1 - ts0) * ((this.streamId[k] >>> 3) % 1000) / 1000;
      const w = k.startsWith('cam') ? this.D.idle.camera_wander : this.D.idle.mode_wander;
      v[k] = s.mean + s.std * w * motion * noise(t, this.streamId[k], ts);
    }
    // breathing: the fitted breath mode, with drifting depth; inhale a little quicker than exhale
    const bs = this.stats[this.D.breath];
    if (bs) {
      // centred in its range with headroom, so depth variation never reaches a limit (it did:
      // pink sat on its exhale limit 13% of frames, silver on its inhale limit 15%, in plateaus)
      const ph = this.phase % 1, wave = Math.sin(2 * Math.PI * (ph + 0.08 * Math.sin(2 * Math.PI * ph)));
      const mid = (bs.max + bs.min) / 2, half = (bs.max - bs.min) / 2;
      const depth = 0.8 * (1 + this.D.idle.breath_amp_var * noise(t, 23, 9)) / (1 + this.D.idle.breath_amp_var);
      v[this.D.breath] = mid + half * depth * wave;
    }
    for (const [k, amp] of Object.entries(this.D.idle.named_wander || {}))
      if (k in v) v[k] += amp * motion * noise(t, (this.streamId[k] ^ 0x5bd1) | 0, ts1);
    // head: a fast wander and a slow posture drift, each a fraction of the control's safe half-range,
    // plus a lagged follow of the gaze (idle.head, tools/drive_defaults.json)
    const H = this.D.idle.head;
    if (H) for (const k of this.headC) {
      const c = this.C[k], R = ((c.max ?? 1) - (c.min ?? -1)) / 2, sid = this.streamId[k];
      const u = ((sid >>> 5) % 1000) / 1000, [s0, s1] = H.slow_timescale;
      const x = H.fast * noise(t, (sid ^ 0x1f3a) | 0, ts0 + (ts1 - ts0) * u)
              + H.slow * noise(t, (sid ^ 0x2e7b) | 0, s0 + (s1 - s0) * u);
      v[k] += R * x * motion + R * (H.follow?.[k] ?? 0) * (k === 'headNod' ? this.gl[1] : this.gl[0]);
    }
    // limbs: a slow settle and a small fast drift, as fractions of each limb's safe half-range
    // (idle.limbs); pose patches are held on or off for seeded random times and switch quickly
    // (idle.poses): a slow crossfade between two finger poses shows both at once
    const LI = this.D.idle.limbs;
    if (LI) for (const k of this.limbC) {
      const c = this.C[k], R = ((c.max ?? 1) - (c.min ?? -1)) / 2, sid = this.streamId[k];
      const u = ((sid >>> 5) % 1000) / 1000, [s0, s1] = LI.slow_timescale;
      v[k] += R * motion * (LI.fast * noise(t, (sid ^ 0x3c51) | 0, ts0 + (ts1 - ts0) * u)
                          + LI.slow * noise(t, (sid ^ 0x4d62) | 0, s0 + (s1 - s0) * u));
    }
    for (const k of this.poseC) v[k] = this._poseValue(k, t);
    const [gx, gy] = this._gaze(t); if ('gazeX' in v) { v.gazeX += gx; v.gazeY += gy; }
    if ('eyesClosed' in v) v.eyesClosed = this._blinkValue(t);
    // mood offsets
    // (an avatar without speech has no mouth to open: moods do not move its jaw either; on silver,
    // sleepy's jawOpen only dropped her chin with closed lips - second M4 review)
    const mute = this.speechOn ? null : new Set(['jawOpen', 'mouthWidth']);
    for (const m in this.moodW) { const mw = this.moodW[m]; if (mw < 1e-4) continue;
      for (const [k, d] of Object.entries(this.moods[m].controls || {})) if (k in v && !mute?.has(k)) v[k] += mw * d; }
    // speech: smoothed visemes blended over the idle by their weight, or jaw from audio loudness
    this.speech = this.speech.filter(s => s.t1 > t - 1);
    if (this.sw > 1e-3) for (const [c, x] of Object.entries(this.sv)) if (c in v) v[c] = v[c] + (x - v[c]) * this.sw;
    if (this.audio) {
      this.audio.an.getFloatTimeDomainData(this.audio.buf); let s = 0; for (const x of this.audio.buf) s += x * x;
      const rms = Math.sqrt(s / this.audio.buf.length); this.audio.env += (Math.min(1, rms * 6) - this.audio.env) * 0.35;
      if ('jawOpen' in v) v.jawOpen = Math.max(v.jawOpen, this.audio.env * 0.8);
      if ('mouthClosed' in v) v.mouthClosed *= 1 - this.audio.env;
    }
    // live overrides replace, eased; released ones ease back into the idle
    for (const [k, x] of Object.entries(this.overVal)) if (x !== undefined) v[k] = x;
    for (const [k, r] of Object.entries(this.releasing)) {
      const u = ease((t - r.t0) / 0.3);
      if (u >= 1) { delete this.releasing[k]; continue; }
      v[k] = r.from + (v[k] - r.from) * u;
    }
    for (const k in v) { const c = this.C[k]; v[k] = Math.max(c.min ?? -Infinity, Math.min(c.max ?? Infinity, v[k])); this.av.set(k, v[k]); }
    // mood grade and light, eased
    const post = this.av.spec.post || (this.av.spec.post = {});
    const g = { gain: [0, 0, 0], offset: [0, 0, 0] }; let vig = 0, wsum = 0;
    for (const m in this.moodW) { const mw = this.moodW[m]; if (!mw) continue; const mo = this.moods[m]; wsum += mw;
      for (let i = 0; i < 3; i++) { g.gain[i] += mw * (mo.grade?.gain?.[i] ?? 1); g.offset[i] += mw * (mo.grade?.offset?.[i] ?? 0); }
      vig += mw * (mo.vignette ?? 0); }
    if (wsum > 0) {
      const base = this.post0.grade || {};
      post.grade = { gain: g.gain.map((x, i) => x / wsum * (base.gain?.[i] ?? 1)), offset: g.offset.map((x, i) => x / wsum + (base.offset?.[i] ?? 0)) };
      post.vignette = { amount: vig / wsum, radius: this.post0.vignette?.radius ?? 0.7 };
    }
    this.values = v;
  }

  start() {
    if (this._raf) return;
    const t0 = performance.now() - this.t * 1000;
    const tick = now => { const t = (now - t0) / 1000; this.update(t); this.av.renderFrame(t * this.av.fps); this._raf = requestAnimationFrame(tick); };
    this._raf = requestAnimationFrame(tick);
  }
  stop() { cancelAnimationFrame(this._raf); this._raf = 0; }
}
