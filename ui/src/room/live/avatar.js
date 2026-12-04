// VENDORED from Avatar3 src/avatar.js — do not edit here. Change it in Avatar3 and re-vendor;
// G-ROOM-LIVE fails if this body's sha256 (LF line endings) stops matching the line below.
// avatar3-sha256: 6a06ed7de512af9651f17d2448f8928b5c4c51662eef4aa33f00156be78a0a66
// avatar.js — Avatar3 renderer. Layers + mesh rig + clips + post, WebGL2, no dependencies.
// The format it reads is docs/format.md; this file is the only reader of it.
//
//   import { loadAvatar } from './avatar.js'
//   const av = await loadAvatar('/avatars/pink/avatar.json', canvas)
//   av.play('repro'); av.renderFrame(12)        // deterministic, for capture
//   av.set('lidL', 1); av.start()                // live, requestAnimationFrame
//
// Embeddable: one module, one canvas, nothing global. Textures are the only extra fetches.

const VS_LAYER = `#version 300 es
in vec2 a_pos; in vec2 a_uv;
uniform vec2 u_size;
out vec2 v_uv; out vec2 v_apos;
void main() {
  v_uv = a_uv; v_apos = a_pos;               // avatar px, for screen-space ambient effects (rain)
  vec2 n = a_pos / u_size * 2.0 - 1.0;
  gl_Position = vec4(n.x, -n.y, 0.0, 1.0);
}`;

const FS_LAYER = `#version 300 es
precision highp float;
in vec2 v_uv; in vec2 v_apos;
uniform sampler2D u_t0; uniform sampler2D u_t1; uniform sampler2D u_t2; uniform sampler2D u_t3;
uniform vec4 u_w; uniform float u_opacity; uniform bool u_cubic;
// rain (layer "rain"): procedural streaks, masked by a texture in the layer's own uv, so the rain
// rides with the mesh and stays behind whatever moves over the masked area
uniform bool u_rain; uniform sampler2D u_rmask; uniform float u_rframe; uniform int u_rn;
// per-keyframe rain masks (rain.masks, M7 w044): sky that only some keyframes show; blended with
// the same weights as the textures, so the rain follows the sky the blended texture shows
uniform bool u_rkeyed; uniform sampler2D u_m0; uniform sampler2D u_m1; uniform sampler2D u_m2; uniform sampler2D u_m3;
// revealed sky (rain.sky): the masks' G channel marks sky a keyframe shows only because the head
// moved off it. In reference geometry that sky is squeezed into a few texture rows, and the mesh
// stretched it back into fans, so it is painted from a screen-space plate that follows the camera
uniform bool u_rsky; uniform sampler2D u_sky; uniform vec2 u_skyshift; uniform vec2 u_size;
uniform vec2 u_rcell[2]; uniform float u_rp[2]; uniform float u_rsurv[2]; uniform vec2 u_rlen[2]; uniform vec2 u_ramp[2];
uniform vec3 u_rtint; uniform float u_rseed;
uniform float u_rslant[2]; uniform vec3 u_rclus;          // slant sd (dx per dy); clustering: amp, scale px, time scale frames
out vec4 o;
float h1(vec3 p) { p = fract(p * vec3(.1031, .1030, .0973)); p += dot(p, p.yzx + 33.33); return fract((p.x + p.y) * p.z); }
float lognorm(float med, float p90, float a, float b) {   // median/p90 parameterised log-normal from two uniforms
  float s = log(max(p90, med + 1e-3) / med) / 1.2816;
  float z = sqrt(-2.0 * log(max(a, 1e-6))) * cos(6.2831853 * b);
  return med * exp(s * z);
}
float vnoise(vec3 q) {                                      // smooth value noise, for rain clustering
  vec3 i = floor(q), f = fract(q); f = f * f * (3.0 - 2.0 * f);
  float a = mix(mix(h1(i), h1(i + vec3(1,0,0)), f.x), mix(h1(i + vec3(0,1,0)), h1(i + vec3(1,1,0)), f.x), f.y);
  float b = mix(mix(h1(i + vec3(0,0,1)), h1(i + vec3(1,0,1)), f.x), mix(h1(i + vec3(0,1,1)), h1(i + vec3(1,1,1)), f.x), f.y);
  return mix(a, b, f.z);
}
float rainPop(vec2 p, int i) {
  float acc = 0.0;
  vec2 cs = u_rcell[i], cell = floor(p / cs);
  // slanted streaks can start a cell to either side, and up to 3 cells above
  for (int gen = 0; gen < 2; gen++) {                       // this frame's streaks, and last frame's survivors
    float g = floor(u_rframe) - float(gen);
    for (int dx = -1; dx <= 1; dx++)
    for (int dy = 0; dy < 4; dy++)
    for (int s = 0; s < 2; s++) {                           // two slots per cell: counts are not capped at one
      vec2 c = cell + vec2(float(dx), -float(dy));
      vec3 k = vec3(c, g + u_rseed * 1000.0 + float(i) * 517.0 + float(s) * 0.37);
      // clustering: the chance of a streak follows a slowly drifting density field (bursts)
      float dens = 1.0 + u_rclus.x * (2.0 * vnoise(vec3(c * cs / max(u_rclus.y, 1.0), g / max(u_rclus.z, 1.0))) - 1.0);
      if (h1(k) > 0.5 * u_rp[i] * dens) continue;
      if (gen == 1 && h1(k + 7.1) > u_rsurv[i]) continue;
      float x = (c.x + h1(k + 1.3)) * cs.x, y0 = (c.y + h1(k + 2.7)) * cs.y;
      float len = clamp(lognorm(u_rlen[i].x, u_rlen[i].y, h1(k + 3.9), h1(k + 4.4)), 2.0, 3.0 * cs.y);
      float t = (p.y - y0) / len;
      if (t < 0.0 || t > 1.0) continue;
      float slope = u_rslant[i] * sqrt(-2.0 * log(max(h1(k + 8.3), 1e-6))) * cos(6.2831853 * h1(k + 9.1));
      float cov = max(0.0, 1.0 - abs(p.x - x - slope * (p.y - y0)));   // 1 px wide, anti-aliased
      float amp = lognorm(u_ramp[i].x, u_ramp[i].y, h1(k + 5.2), h1(k + 6.8));
      acc += cov * amp * smoothstep(0.0, 0.15, t) * smoothstep(1.0, 0.85, t);
    }
  }
  return acc;
}
float rainAt(vec2 p) {                                      // up to two populations: visible streaks, faint haze
  float acc = rainPop(p, 0);
  if (u_rn > 1) acc += rainPop(p, 1);
  return acc / 255.0;
}
// Catmull-Rom bicubic in 9 bilinear taps (level 0). Bilinear resampling of a texture that was
// itself resampled out of a video frame halves its fine detail (M2, measured); this keeps it.
vec4 cr(sampler2D t, vec2 uv) {
  vec2 sz = vec2(textureSize(t, 0)), sp = uv * sz, p1 = floor(sp - 0.5) + 0.5, f = sp - p1;
  vec2 w0 = f * (-0.5 + f * (1.0 - 0.5 * f)), w1 = 1.0 + f * f * (-2.5 + 1.5 * f);
  vec2 w2 = f * (0.5 + f * (2.0 - 1.5 * f)), w3 = f * f * (-0.5 + 0.5 * f);
  vec2 w12 = w1 + w2, p0 = (p1 - 1.0) / sz, p3 = (p1 + 2.0) / sz, p12 = (p1 + w2 / w12) / sz;
  vec4 r = textureLod(t, vec2(p0.x, p0.y), 0.0) * w0.x * w0.y
         + textureLod(t, vec2(p12.x, p0.y), 0.0) * w12.x * w0.y
         + textureLod(t, vec2(p3.x, p0.y), 0.0) * w3.x * w0.y
         + textureLod(t, vec2(p0.x, p12.y), 0.0) * w0.x * w12.y
         + textureLod(t, vec2(p12.x, p12.y), 0.0) * w12.x * w12.y
         + textureLod(t, vec2(p3.x, p12.y), 0.0) * w3.x * w12.y
         + textureLod(t, vec2(p0.x, p3.y), 0.0) * w0.x * w3.y
         + textureLod(t, vec2(p12.x, p3.y), 0.0) * w12.x * w3.y
         + textureLod(t, vec2(p3.x, p3.y), 0.0) * w3.x * w3.y;
  r = clamp(r, 0.0, 1.0); r.rgb = min(r.rgb, vec3(r.a));   // no overshoot past premultiplied alpha
  return r;
}
void main() {                                 // weighted blend of up to four textures (texmix)
  // bicubic only near 1:1 (or magnified); when drawn smaller, mipmapped sampling avoids aliasing
  vec2 sz = vec2(textureSize(u_t0, 0)), dx = dFdx(v_uv * sz), dy = dFdy(v_uv * sz);
  bool cub = u_cubic && max(dot(dx, dx), dot(dy, dy)) < 1.6;
  vec4 c;
  if (cub) {
    c = cr(u_t0, v_uv) * u_w.x;
    if (u_w.y > 0.0) c += cr(u_t1, v_uv) * u_w.y;
    if (u_w.z > 0.0) c += cr(u_t2, v_uv) * u_w.z;
    if (u_w.w > 0.0) c += cr(u_t3, v_uv) * u_w.w;
  } else {
    c = texture(u_t0, v_uv) * u_w.x;
    if (u_w.y > 0.0) c += texture(u_t1, v_uv) * u_w.y;
    if (u_w.z > 0.0) c += texture(u_t2, v_uv) * u_w.z;
    if (u_w.w > 0.0) c += texture(u_t3, v_uv) * u_w.w;
  }
  if (u_rain) {
    float m;
    if (u_rkeyed) {
      vec2 mk = (texture(u_m0, v_uv).rg * u_w.x + texture(u_m1, v_uv).rg * u_w.y + texture(u_m2, v_uv).rg * u_w.z
                 + texture(u_m3, v_uv).rg * u_w.w) / max(u_w.x + u_w.y + u_w.z + u_w.w, 1e-6);
      m = mk.r;
      if (u_rsky && mk.g > 0.0) c.rgb = mix(c.rgb, texture(u_sky, (v_apos - u_skyshift) / u_size).rgb * c.a, mk.g);
    } else {
      m = texture(u_rmask, v_uv).r;
    }
    if (m > 0.0) c.rgb += u_rtint * rainAt(v_apos) * m * c.a;
  }
  o = c * u_opacity;                          // premultiplied throughout
}`;

const VS_QUAD = `#version 300 es
in vec2 a_pos; out vec2 v_uv;
void main() { v_uv = a_pos * 0.5 + 0.5; gl_Position = vec4(a_pos, 0.0, 1.0); }`;

const FS_BLUR = `#version 300 es
precision highp float;
in vec2 v_uv;
uniform sampler2D u_src; uniform vec2 u_dir; uniform float u_sigma;
out vec4 o;
void main() {
  if (u_sigma < 0.05) { o = texture(u_src, v_uv); return; }
  int r = int(min(ceil(u_sigma * 3.0), 32.0));
  vec4 acc = vec4(0.0); float wsum = 0.0;
  for (int i = -32; i <= 32; i++) {
    if (i < -r || i > r) continue;
    float w = exp(-float(i * i) / (2.0 * u_sigma * u_sigma));
    acc += texture(u_src, v_uv + u_dir * float(i)) * w; wsum += w;
  }
  o = acc / wsum;
}`;

const FS_POST = `#version 300 es
precision highp float;
in vec2 v_uv;
uniform sampler2D u_src;
uniform vec3 u_bg; uniform vec3 u_gain; uniform vec3 u_offset;
uniform float u_vig; uniform float u_vigR;
uniform float u_grain; uniform float u_seed; uniform float u_sharpen; uniform vec2 u_px;
out vec4 o;
float hash(vec2 p) {                          // integer-ish hash, stable across GPUs at highp
  p = fract(p * vec2(443.897, 441.423));
  p += dot(p, p.yx + 19.19);
  return fract((p.x + p.y) * p.x);
}
void main() {
  vec4 s = texture(u_src, v_uv);
  if (u_sharpen != 0.0) {                     // unsharp mask against a 3x3 binomial blur
    vec4 b = s * 4.0;
    b += (texture(u_src, v_uv + vec2(u_px.x, 0.0)) + texture(u_src, v_uv - vec2(u_px.x, 0.0))
        + texture(u_src, v_uv + vec2(0.0, u_px.y)) + texture(u_src, v_uv - vec2(0.0, u_px.y))) * 2.0;
    b += texture(u_src, v_uv + u_px) + texture(u_src, v_uv - u_px)
       + texture(u_src, v_uv + vec2(u_px.x, -u_px.y)) + texture(u_src, v_uv + vec2(-u_px.x, u_px.y));
    s = s + u_sharpen * (s - b / 16.0);
  }
  vec3 c = s.rgb + u_bg * (1.0 - s.a);        // composite over background (premultiplied)
  c = c * u_gain + u_offset;
  if (u_vig > 0.0) {
    float d = length(v_uv - 0.5) / 0.7071;
    c *= 1.0 - u_vig * smoothstep(u_vigR, 1.0, d);
  }
  if (u_grain > 0.0) c += (hash(floor(gl_FragCoord.xy) + u_seed * 17.31) - 0.5) * u_grain;
  o = vec4(clamp(c, 0.0, 1.0), 1.0);
}`;

const FS_COPY = `#version 300 es
precision highp float;
in vec2 v_uv; uniform sampler2D u_src; uniform float u_opacity; out vec4 o;
void main() { o = texture(u_src, v_uv) * u_opacity; }`;

const BLEND = {
  normal:   ['ONE', 'ONE_MINUS_SRC_ALPHA'],
  add:      ['ONE', 'ONE'],
  screen:   ['ONE', 'ONE_MINUS_SRC_COLOR'],
  multiply: ['DST_COLOR', 'ONE_MINUS_SRC_ALPHA'],
};

function compile(gl, vs, fs) {
  const p = gl.createProgram();
  for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
    const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error('shader: ' + gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error('link: ' + gl.getProgramInfoLog(p));
  const u = {}; const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
  for (let i = 0; i < n; i++) { const name = gl.getActiveUniform(p, i).name; u[name] = gl.getUniformLocation(p, name); }
  return { p, u };
}

async function loadTexture(gl, url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`texture ${url}: HTTP ${r.status}`);
  const bmp = await createImageBitmap(await r.blob(), { premultiplyAlpha: 'premultiply', colorSpaceConversion: 'none' });
  const t = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, t);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, bmp);
  gl.generateMipmap(gl.TEXTURE_2D);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  const out = { tex: t, w: bmp.width, h: bmp.height }; bmp.close?.();
  return out;
}

// ── curves ──────────────────────────────────────────────────────────────────────────
function sampleCurve(c, f, length, loop) {
  if (c.samples) {
    const s = c.samples, n = s.length; if (!n) return 0;
    if (loop) { f = ((f % n) + n) % n; const i = Math.floor(f), t = f - i; return s[i] + (s[(i + 1) % n] - s[i]) * t; }
    f = Math.max(0, Math.min(n - 1, f)); const i = Math.floor(f), t = f - i; return s[i] + (s[Math.min(n - 1, i + 1)] - s[i]) * t;
  }
  const k = c.keys; if (!k || !k.length) return 0;
  if (k.length === 1) return k[0][1];
  const L = length || (k[k.length - 1][0] + 1);
  if (loop) f = ((f % L) + L) % L;
  // find segment [a, b] containing f; with loop the last key wraps to the first + L
  let ia = -1;
  for (let i = 0; i < k.length; i++) if (k[i][0] <= f) ia = i;
  if (!loop) {
    if (ia < 0) return k[0][1];
    if (ia === k.length - 1) return k[ia][1];
  }
  const n = k.length;
  const key = j => {                          // key j with periodic frame unwrapping
    if (!loop) return k[Math.max(0, Math.min(n - 1, j))];
    const w = Math.floor(j / n), m = ((j % n) + n) % n; return [k[m][0] + w * L, k[m][1]];
  };
  if (ia < 0) ia = -1;                        // loop: f before first key → segment from last key (−1)
  const a = key(ia), b = key(ia + 1);
  const span = b[0] - a[0], t = span > 0 ? (f - a[0]) / span : 0;
  const interp = c.interp || 'linear';
  if (interp === 'step') return a[1];
  if (interp === 'linear') return a[1] + (b[1] - a[1]) * t;
  // smooth: Catmull-Rom with tangents from neighbours (uniform in value, scaled by span)
  const p0 = key(ia - 1), p3 = key(ia + 2);
  const m1 = (b[1] - p0[1]) / Math.max(1e-6, b[0] - p0[0]) * span;
  const m2 = (p3[1] - a[1]) / Math.max(1e-6, p3[0] - a[0]) * span;
  const t2 = t * t, t3 = t2 * t;
  return (2 * t3 - 3 * t2 + 1) * a[1] + (t3 - 2 * t2 + t) * m1 + (-2 * t3 + 3 * t2) * b[1] + (t3 - t2) * m2;
}

const asPair = (v, d) => Array.isArray(v) ? v : [v ?? d, v ?? d];

export async function loadAvatar(url, canvas, opts = {}) {
  const spec = await (await fetch(url)).json();
  if (spec.format !== 1) throw new Error(`${url}: format ${spec.format}, this renderer reads format 1`);
  const base = new URL('.', new URL(url, location.href)).href;
  const gl = canvas.getContext('webgl2', { premultipliedAlpha: true, alpha: false, antialias: false, stencil: false,
                                          preserveDrawingBuffer: !!opts.preserveDrawingBuffer });
  if (!gl) throw new Error('WebGL2 unavailable');
  const av = new Avatar(gl, canvas, spec);
  await av._init(base);
  return av;
}

export class Avatar {
  constructor(gl, canvas, spec) {
    this.gl = gl; this.canvas = canvas; this.spec = spec;
    this.size = spec.size; this.fps = spec.fps || 24;
    this.controls = spec.controls || {};
    this.overrides = {};
    this.clip = null; this.frame = 0; this._raf = 0;
  }

  async _init(base) {
    const gl = this.gl, s = this.spec;
    this.progLayer = compile(gl, VS_LAYER, FS_LAYER);
    this.progBlur = compile(gl, VS_QUAD, FS_BLUR);
    this.progPost = compile(gl, VS_QUAD, FS_POST);
    this.progCopy = compile(gl, VS_QUAD, FS_COPY);
    // one white texel stands in for "no state texture"
    this.white = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, this.white);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([255, 255, 255, 255]));
    this.quad = gl.createVertexArray(); gl.bindVertexArray(this.quad);
    const qb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, qb);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    for (const pr of [this.progBlur, this.progPost, this.progCopy]) {
      const loc = gl.getAttribLocation(pr.p, 'a_pos'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    }
    const cache = new Map();
    const tex = p => { if (!cache.has(p)) cache.set(p, loadTexture(gl, new URL(p, base).href)); return cache.get(p); };
    this.layers = [];
    this.fbo = [this._target(), this._target()];
    for (const L of [...(s.layers || [])].sort((a, b) => (a.z || 0) - (b.z || 0))) {
      const t0 = await tex(L.texture);
      const states = {};
      for (const [k, p] of Object.entries(L.states || {})) states[k] = await tex(p);
      const lay = this._buildMesh(L, t0, states);
      if (L.rain) lay.rmask = await tex(L.rain.mask);
      if (L.rain && L.rain.masks) {
        lay.rmasks = {};
        for (const [k, p] of Object.entries(L.rain.masks)) lay.rmasks[k] = await tex(p);
        if (L.rain.sky) lay.sky = await tex(L.rain.sky.plate);
      }
      this.layers.push(lay);
    }
    this.byId = Object.fromEntries(this.layers.map(l => [l.id, l]));
    for (const d of s.rig || []) for (const id of d.layers || (d.layer ? [d.layer] : [])) {
      const l = this.byId[id];
      if (!l) throw new Error(`rig: ${d.type} names unknown layer "${id}"`);
      if (d.type === 'shape' && d.offsets.length !== l.rest.length)
        throw new Error(`rig: shape on "${id}" has ${d.offsets.length} offsets, its mesh needs ${l.rest.length}`);
      if (d.type === 'shape' && !(d.offsets instanceof Float32Array)) d.offsets = Float32Array.from(d.offsets);
      if (d.type === 'shape' && d.state && d.state !== 'base' && !l.states[d.state])
        throw new Error(`rig: shape bound to state "${d.state}", which layer "${id}" does not have`);
    }
    this.fbo.push(this._target());   // third target: per-layer accumulation for state-bound shapes
    // ...with a stencil, so a texture whose morphed mesh FOLDS still lands on each pixel once.
    // Additive accumulation doubled the weight wherever triangles overlapped, and on silver that
    // drew a bright 1 px crease along the hair edge between keyframes (M3 review: "fringe", "glint").
    this.fbo[2].ds = gl.createRenderbuffer();
    // the avatar's own size by default. (It used to take the canvas's current size, and a fresh
    // <canvas> is 300x150, so the demo page drew every avatar squashed to 2:1.)
    this.resize(s.size[0], s.size[1]);
  }

  _buildMesh(L, t0, states) {
    const gl = this.gl, [cols, rows] = L.mesh || [1, 1];
    const [x, y, w, h] = L.rect || [0, 0, this.size[0], this.size[1]];
    const [u0, v0, u1, v1] = L.uv || [0, 0, 1, 1];
    const pos = new Float32Array((cols + 1) * (rows + 1) * 2), uv = new Float32Array(pos.length);
    for (let j = 0, i = 0; j <= rows; j++) for (let c = 0; c <= cols; c++, i += 2) {
      pos[i] = x + w * c / cols; pos[i + 1] = y + h * j / rows;
      uv[i] = u0 + (u1 - u0) * c / cols; uv[i + 1] = v0 + (v1 - v0) * j / rows;
    }
    const idx = [];
    for (let j = 0; j < rows; j++) for (let c = 0; c < cols; c++) {
      const a = j * (cols + 1) + c, b = a + 1, d = a + cols + 1, e = d + 1;
      idx.push(a, b, d, b, e, d);
    }
    const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
    const pb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, pb); gl.bufferData(gl.ARRAY_BUFFER, pos, gl.DYNAMIC_DRAW);
    let loc = gl.getAttribLocation(this.progLayer.p, 'a_pos'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    const ub = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, ub); gl.bufferData(gl.ARRAY_BUFFER, uv, gl.STATIC_DRAW);
    loc = gl.getAttribLocation(this.progLayer.p, 'a_uv'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    const ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(idx), gl.STATIC_DRAW);
    return { id: L.id, spec: L, vao, pb, rest: pos, work: new Float32Array(pos.length), count: idx.length,
             tex: t0, states, depth: L.depth ?? 1, blend: L.blend || 'normal', opacity: L.opacity ?? 1 };
  }

  _target() {
    const gl = this.gl, tex = gl.createTexture(), fb = gl.createFramebuffer();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
                          [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    return { tex, fb };
  }

  resize(w, h) {
    const gl = this.gl; this.canvas.width = w; this.canvas.height = h;
    for (const t of this.fbo) {
      gl.bindTexture(gl.TEXTURE_2D, t.tex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, t.fb);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t.tex, 0);
      if (t.ds) {
        gl.bindRenderbuffer(gl.RENDERBUFFER, t.ds);
        gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH24_STENCIL8, w, h);
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_STENCIL_ATTACHMENT, gl.RENDERBUFFER, t.ds);
      }
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }

  // ── values ────────────────────────────────────────────────────────────────────────
  play(name) {
    if (name && !(this.spec.clips || {})[name]) throw new Error(`no clip "${name}"`);
    this.clip = name || null;
  }
  set(name, v) { if (!(name in this.controls)) throw new Error(`no control "${name}"`); this.overrides[name] = v; }
  clear(name) { if (name === undefined) this.overrides = {}; else delete this.overrides[name]; }

  values(f) {
    const out = {}, clip = this.clip ? this.spec.clips[this.clip] : null;
    for (const [k, c] of Object.entries(this.controls)) {
      let v = c.default ?? 0;
      const cv = clip?.curves?.[k];
      if (cv) v = sampleCurve(cv, f, clip.length, clip.loop !== false);
      if (k in this.overrides) v = this.overrides[k];
      out[k] = Math.max(c.min ?? -Infinity, Math.min(c.max ?? Infinity, v));
    }
    return out;
  }

  // ── deformation (CPU; meshes are small) ───────────────────────────────────────────
  _deform(vals) {
    const s = this.spec;
    for (const l of this.layers) { l.work.set(l.rest); l.wts = {}; l.alpha = l.opacity; l.soffOn = {}; }
    for (const d of s.rig || []) {
      const v = vals[d.control] ?? 0; if (v === 0 && d.type !== 'texmix') continue;
      for (const id of d.layers || [d.layer]) {
        const l = this.byId[id], p = l.work;
        switch (d.type) {
          case 'translate': for (let i = 0; i < p.length; i += 2) { p[i] += v * d.vec[0]; p[i + 1] += v * d.vec[1]; } break;
          case 'rotate': {
            const a = v * d.deg * Math.PI / 180, cs = Math.cos(a), sn = Math.sin(a), [px, py] = d.pivot;
            for (let i = 0; i < p.length; i += 2) { const x = p[i] - px, y = p[i + 1] - py; p[i] = px + x * cs - y * sn; p[i + 1] = py + x * sn + y * cs; }
            break;
          }
          case 'scale': {
            const [sx, sy] = asPair(d.s, 0), [px, py] = d.pivot;
            for (let i = 0; i < p.length; i += 2) { p[i] = px + (p[i] - px) * (1 + v * sx); p[i + 1] = py + (p[i + 1] - py) * (1 + v * sy); }
            break;
          }
          case 'warp': {
            const [rx, ry] = asPair(d.radius, 1), [cx, cy] = d.center;
            for (let i = 0; i < p.length; i += 2) {
              const r = Math.hypot((p[i] - cx) / rx, (p[i + 1] - cy) / ry); if (r >= 1) continue;
              const t = 1 - r, w = t * t * (3 - 2 * t);
              p[i] += v * d.vec[0] * w; p[i + 1] += v * d.vec[1] * w;
            }
            break;
          }
          case 'shape': {
            const o = d.offsets;
            if (d.state) {                      // bound to one texture: moves the mesh only while it is drawn
              l.soff ??= {};
              const acc = l.soff[d.state] ??= new Float32Array(p.length);
              if (!l.soffOn[d.state]) { acc.fill(0); l.soffOn[d.state] = true; }
              for (let i = 0; i < acc.length; i++) acc[i] += v * o[i];
            } else for (let i = 0; i < p.length; i++) p[i] += v * o[i];
            break;
          }
          case 'texmix': {
            const m = Math.max(0, Math.min(1, v * (d.amount ?? 1)));
            if (!l.states[d.state]) throw new Error(`texmix: layer "${id}" has no state "${d.state}"`);
            if (m > 0) l.wts[d.state] = (l.wts[d.state] || 0) + m;
            break;
          }
          case 'opacity': l.alpha = Math.max(0, Math.min(1, l.alpha + v * d.amount)); break;
          default: throw new Error(`unknown deformer "${d.type}"`);
        }
      }
    }
    const cam = s.camera; if (!cam) return;
    const cx = vals[cam.x] ?? 0, cy = vals[cam.y] ?? 0, z = vals[cam.zoom] ?? 0;
    const [mx, my] = [this.size[0] / 2, this.size[1] / 2];
    for (const l of this.layers) {
      const p = l.work, k = l.depth;
      for (let i = 0; i < p.length; i += 2) {
        const x = p[i] + k * cx, y = p[i + 1] + k * cy;
        p[i] = mx + (x - mx) * (1 + k * z); p[i + 1] = my + (y - my) * (1 + k * z);
      }
    }
  }

  // ── drawing ───────────────────────────────────────────────────────────────────────
  renderFrame(f) {
    this.frame = f;
    const gl = this.gl, W = this.canvas.width, H = this.canvas.height, s = this.spec;
    const vals = this.values(f);
    this._deform(vals);
    gl.viewport(0, 0, W, H);
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbo[0].fb);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND);
    const P = this.progLayer; gl.useProgram(P.p);
    gl.uniform2f(P.u.u_size, this.size[0], this.size[1]);
    for (let k = 0; k < 4; k++) gl.uniform1i(P.u['u_t' + k], k);
    gl.uniform1i(P.u.u_rmask, 4);
    for (let k = 0; k < 4; k++) gl.uniform1i(P.u['u_m' + k], 5 + k);
    // a keyframe without its own mask uses the layer's window mask
    const rmaskOf = (l, key) => (l.rmasks && l.rmasks[key]) || l.rmask;
    for (const l of this.layers) {
      if (l.alpha <= 0) continue;
      const [sf, df] = BLEND[l.blend] || BLEND.normal;
      gl.bindVertexArray(l.vao);
      gl.uniform1i(P.u.u_cubic, l.spec.sample === 'bicubic' ? 1 : 0);
      const R = l.spec.rain;
      gl.uniform1i(P.u.u_rain, R ? 1 : 0);
      gl.uniform1i(P.u.u_rkeyed, R && l.rmasks ? 1 : 0);
      gl.uniform1i(P.u.u_rsky, R && l.rmasks && l.sky ? 1 : 0);
      if (R && l.rmasks && l.sky) {
        // the plate was taken in the reveal frame's screen geometry; the camera moves it from there
        const c0 = R.sky.cam || [0, 0];
        gl.uniform2f(P.u.u_skyshift, (vals.camX ?? 0) - c0[0], (vals.camY ?? 0) - c0[1]);
        gl.uniform1i(P.u.u_sky, 9);
        gl.activeTexture(gl.TEXTURE9); gl.bindTexture(gl.TEXTURE_2D, l.sky.tex);
      }
      if (R) {
        gl.activeTexture(gl.TEXTURE4); gl.bindTexture(gl.TEXTURE_2D, l.rmask.tex);
        // population 0 is the rain spec itself; an optional `faint` population adds the haze
        const pops = [R, ...(R.faint ? [R.faint] : [])];
        gl.uniform1f(P.u.u_rframe, f * (R.rate ?? 1)); gl.uniform1i(P.u.u_rn, pops.length);
        gl.uniform2fv(P.u['u_rcell[0]'], pops.flatMap(q => q.cell || [8, 40]).concat([1, 1]).slice(0, 4));
        gl.uniform1fv(P.u['u_rp[0]'], pops.map(q => q.p).concat([0]).slice(0, 2));
        gl.uniform1fv(P.u['u_rsurv[0]'], pops.map(q => q.survive ?? 0).concat([0]).slice(0, 2));
        gl.uniform2fv(P.u['u_rlen[0]'], pops.flatMap(q => q.len).concat([1, 1]).slice(0, 4));
        gl.uniform2fv(P.u['u_ramp[0]'], pops.flatMap(q => q.amp).concat([1, 1]).slice(0, 4));
        gl.uniform3fv(P.u.u_rtint, R.tint || [1, 1, 1]); gl.uniform1f(P.u.u_rseed, R.seed || 0);
        gl.uniform1fv(P.u['u_rslant[0]'], pops.map(q => q.slant ?? 0).concat([0]).slice(0, 2));
        const C = R.cluster || {}; gl.uniform3f(P.u.u_rclus, C.amp ?? 0, C.scale ?? 60, C.tscale ?? 4);
      }
      // texture weights: base gets what the states leave; draw the four heaviest, renormalised
      let sum = 0; for (const k in l.wts) sum += l.wts[k];
      const cand = [['base', l.tex, Math.max(0, 1 - sum)], ...Object.entries(l.wts).map(([k, w]) => [k, l.states[k], w])]
        .filter(c => c[2] > 0).sort((a, b) => b[2] - a[2]).slice(0, 4);
      if (!cand.length) cand.push(['base', l.tex, 1]);
      const tot = cand.reduce((s, c) => s + c[2], 0);
      const bound = cand.some(c => l.soffOn[c[0]]);
      if (!bound) {
        // one draw, the shader blends the textures
        gl.blendFunc(gl[sf], gl[df]);
        gl.bindBuffer(gl.ARRAY_BUFFER, l.pb); gl.bufferSubData(gl.ARRAY_BUFFER, 0, l.work);
        const wv = [0, 0, 0, 0];
        for (let k = 0; k < 4; k++) {
          gl.activeTexture(gl.TEXTURE0 + k);
          gl.bindTexture(gl.TEXTURE_2D, cand[k] ? cand[k][1].tex : this.white);
          if (cand[k]) wv[k] = cand[k][2] / tot;
          if (R && l.rmasks) {
            gl.activeTexture(gl.TEXTURE5 + k);
            gl.bindTexture(gl.TEXTURE_2D, cand[k] ? rmaskOf(l, cand[k][0]).tex : this.white);
          }
        }
        gl.uniform4fv(P.u.u_w, wv); gl.uniform1f(P.u.u_opacity, l.alpha);
        gl.drawElements(gl.TRIANGLES, l.count, gl.UNSIGNED_INT, 0);
        continue;
      }
      // state-bound shapes: each texture is drawn with its own geometry, summed by weight into
      // the accumulation target, which is then composited like any layer
      const acc = this.fbo[2];
      gl.bindFramebuffer(gl.FRAMEBUFFER, acc.fb); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.blendFunc(gl.ONE, gl.ONE);
      gl.uniform1f(P.u.u_opacity, 1);
      gl.enable(gl.STENCIL_TEST); gl.stencilOp(gl.KEEP, gl.KEEP, gl.INCR);
      if (!l.tmp || l.tmp.length !== l.work.length) l.tmp = new Float32Array(l.work.length);
      gl.stencilFunc(gl.EQUAL, 0, 0xff); gl.clearStencil(0);
      for (const [key, t, w] of cand) {
        // each texture's pass starts from a clear stencil: the first triangle on a pixel wins and
        // marks it, so a fold in THIS texture's mesh adds nothing; other textures are unaffected
        gl.clear(gl.STENCIL_BUFFER_BIT);
        const off = l.soffOn[key] ? l.soff[key] : null;
        if (off) { for (let i = 0; i < l.tmp.length; i++) l.tmp[i] = l.work[i] + off[i]; }
        gl.bindBuffer(gl.ARRAY_BUFFER, l.pb); gl.bufferSubData(gl.ARRAY_BUFFER, 0, off ? l.tmp : l.work);
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, t.tex);
        for (let k = 1; k < 4; k++) { gl.activeTexture(gl.TEXTURE0 + k); gl.bindTexture(gl.TEXTURE_2D, this.white); }
        if (R && l.rmasks) { gl.activeTexture(gl.TEXTURE5); gl.bindTexture(gl.TEXTURE_2D, rmaskOf(l, key).tex); }
        gl.uniform4fv(P.u.u_w, [w / tot, 0, 0, 0]);
        gl.drawElements(gl.TRIANGLES, l.count, gl.UNSIGNED_INT, 0);
      }
      gl.disable(gl.STENCIL_TEST);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbo[0].fb);
      gl.blendFunc(gl[sf], gl[df]);
      const C = this.progCopy; gl.useProgram(C.p); gl.bindVertexArray(this.quad);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, acc.tex);
      gl.uniform1i(C.u.u_src, 0); gl.uniform1f(C.u.u_opacity, l.alpha);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.useProgram(P.p);
    }
    gl.disable(gl.BLEND);
    // post: blur (two passes, ping-pong), then grade/vignette/grain to the canvas
    const post = s.post || {}, scale = W / this.size[0];
    const sigma = (post.blur || 0) * scale;
    gl.bindVertexArray(this.quad);
    let src = this.fbo[0];
    if (sigma >= 0.05) {
      const B = this.progBlur; gl.useProgram(B.p); gl.uniform1i(B.u.u_src, 0); gl.uniform1f(B.u.u_sigma, sigma);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbo[1].fb); gl.bindTexture(gl.TEXTURE_2D, this.fbo[0].tex);
      gl.uniform2f(B.u.u_dir, 1 / W, 0); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbo[0].fb); gl.bindTexture(gl.TEXTURE_2D, this.fbo[1].tex);
      gl.uniform2f(B.u.u_dir, 0, 1 / H); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      src = this.fbo[0];
    }
    const Q = this.progPost; gl.useProgram(Q.p);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, src.tex); gl.uniform1i(Q.u.u_src, 0);
    const bg = s.background || [0, 0, 0], gr = post.grade || {}, vg = post.vignette || {}, gn = post.grain || {};
    gl.uniform3f(Q.u.u_bg, bg[0] / 255, bg[1] / 255, bg[2] / 255);
    gl.uniform3fv(Q.u.u_gain, gr.gain || [1, 1, 1]);
    gl.uniform3fv(Q.u.u_offset, (gr.offset || [0, 0, 0]).map(x => x / 255));
    gl.uniform1f(Q.u.u_vig, vg.amount || 0); gl.uniform1f(Q.u.u_vigR, vg.radius ?? 0.75);
    gl.uniform1f(Q.u.u_sharpen, post.sharpen || 0); gl.uniform2f(Q.u.u_px, 1 / W, 1 / H);
    gl.uniform1f(Q.u.u_grain, (gn.amount || 0) / 255);
    gl.uniform1f(Q.u.u_seed, (gn.seed || 0) * 1013 + Math.floor(f));
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }

  start() {
    if (this._raf) return;
    const t0 = performance.now() - this.frame / this.fps * 1000;
    const tick = now => { this.renderFrame((now - t0) / 1000 * this.fps); this._raf = requestAnimationFrame(tick); };
    this._raf = requestAnimationFrame(tick);
  }
  stop() { cancelAnimationFrame(this._raf); this._raf = 0; }
}

export { sampleCurve };
