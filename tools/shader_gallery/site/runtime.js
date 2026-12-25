"use strict";
/*
 * ShaderLab runtime: compiles Swift VJ GLSL and Magic ISF shaders in WebGL2,
 * feeds them fake music and measures what they draw.
 * No DOM except an offscreen canvas, so the gallery page and the headless
 * verifier run the same code.
 */
(function (global) {
  const BPM = 124;
  const FFT_N = 512;
  const WAVE_N = 512;
  const SILENT = Object.freeze({
    bass: 0, lowMid: 0, mid: 0, highs: 0, level: 0, energyFast: 0, energySlow: 0,
    beat: 0, kickEnv: 0, kickPulse: 0, bpm: BPM, confidence: 0, snare: 0, hat: 0,
    kickCount: 0, snareCount: 0, hatCount: 0, barPhase: 0, sinceKick: 0, ioi: 0,
  });

  /* ---------------------------------------------------------------- fake music */

  const BASS_NOTES = [55, 55, 65.41, 49];
  const CHORD = [220, 261.63, 329.63];
  const BASS_GATE = [1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0];
  // 32-bar arrangement: intro, groove, breakdown, build, drop.
  function arrangement(bar) {
    const b = ((bar % 32) + 32) % 32;
    if (b < 4) return { kick: 0, snare: 0, hat: 0.8, bass: 0.7, pad: 0.25, roll: 0, energy: 0.3 };
    if (b < 8) return { kick: 1, snare: 1, hat: 1, bass: 1, pad: 0.2, roll: 0, energy: 0.6 };
    if (b < 12) return { kick: 0, snare: 0, hat: 0.35, bass: 0, pad: 1, roll: 0, energy: 0.35 };
    if (b < 16) return { kick: b >= 14 ? 1 : 0, snare: 0.6, hat: 0.8, bass: 0, pad: 0.7, roll: (b - 11) / 5, energy: 0.5 + 0.1 * (b - 12) };
    return { kick: 1, snare: 1, hat: 1, bass: 1, pad: 0.5, roll: 0, energy: 1 };
  }
  const ENERGY = Array.from({ length: 32 }, (_, i) => arrangement(i).energy);
  const hash = (n) => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
  const band = (f, lo, hi) => (f < lo ? Math.exp(-(((lo - f) / (lo * 0.5)) ** 2)) : f > hi ? Math.exp(-(((f - hi) / (hi * 0.4)) ** 2)) : 1);

  class FakeMusic {
    constructor() {
      this.s = { ...SILENT };
      this.fft = new Uint8Array(FFT_N * 4);
      this.wave = new Uint8Array(WAVE_N * 4);
      this.spec = new Float32Array(FFT_N);
    }
    // Fills this.s, this.fft and this.wave for time t. Same t gives the same result.
    update(t, on) {
      const s = this.s, spec = this.spec;
      if (!on) {
        Object.assign(s, SILENT);
        this.fft.fill(0);
        for (let i = 0; i < WAVE_N; i++) this.wave.set([128, 128, 128, 255], i * 4);
        for (let i = 0; i < FFT_N; i++) this.fft[i * 4 + 3] = 255;
        return this;
      }
      const beat = (t * BPM) / 60, bar = Math.floor(beat / 4), beatIdx = Math.floor(beat), ph = beat - beatIdx;
      const sec = arrangement(bar);
      const kickEnv = sec.kick * Math.exp(-ph * 5.5);
      const rollSteps = beat * 4, rollEnv = sec.roll * Math.exp(-(rollSteps % 1) * 6);
      const snareEnv = Math.min(1, sec.snare * (beatIdx % 2 ? Math.exp(-ph * 8) : 0) + rollEnv);
      const eighth = beat * 2, hatEnv = sec.hat * (Math.floor(eighth) % 2 ? 1 : 0.55) * Math.exp(-(eighth % 1) * 12);
      const step = Math.floor(beat * 4) % 16;
      const bassEnv = sec.bass * BASS_GATE[step] * (0.55 + 0.45 * Math.exp(-((beat * 4) % 1) * 3));
      const bassF = BASS_NOTES[bar % 4];
      const frameSeed = Math.floor(t * 60) * 7.31;
      for (let i = 0; i < FFT_N; i++) {
        const f = i * (22050 / FFT_N);
        let v = 0.012 + 0.03 / (1 + i * 0.08);
        v += kickEnv * (1.1 * Math.exp(-(((f - 58) / 28) ** 2)) + 0.22 * kickEnv * Math.exp(-f / 2200));
        for (let h = 1; h <= 6; h++) v += (bassEnv * 0.9 * Math.exp(-(((f - bassF * h) / 36) ** 2))) / (h ** 0.8);
        const noise = 0.55 + 0.45 * hash(i + frameSeed);
        v += snareEnv * 0.75 * band(f, 180, 7000) * noise;
        v += hatEnv * 0.5 * band(f, 6500, 19000) * noise;
        for (const c of CHORD) for (let h = 1; h <= 4; h++) v += ((sec.pad * 0.3) / h) * (0.75 + 0.25 * Math.sin(t * 0.7 + c)) * Math.exp(-(((f - c * h) / 30) ** 2));
        spec[i] = Math.min(1, 1 - Math.exp(-v * 1.9));
      }
      const mean = (a, b) => { let x = 0; for (let i = a; i < b; i++) x += spec[i]; return x / (b - a); };
      const bass = Math.min(1, mean(0, 4) * 1.6), lowMid = mean(4, 12) * 1.8, mid = mean(12, 46) * 2.2, highs = mean(46, 256) * 3;
      const level = Math.min(1, (bass + lowMid + mid + highs) / 3.2);
      const e0 = ENERGY[bar % 32], e1 = ENERGY[(bar + 1) % 32], fb = (beat / 4) % 1;
      s.bass = bass; s.lowMid = Math.min(1, lowMid); s.mid = Math.min(1, mid); s.highs = Math.min(1, highs);
      s.level = level; s.energyFast = Math.min(1, level * 1.25); s.energySlow = e0 + (e1 - e0) * fb * fb * (3 - 2 * fb);
      s.beat = Math.exp(-ph * 12); s.kickEnv = kickEnv; s.kickPulse = sec.kick * Math.exp(-ph * 18);
      s.bpm = BPM; s.confidence = 0.92; s.snare = snareEnv; s.hat = hatEnv;
      s.kickCount = beatIdx; s.snareCount = Math.floor(beat / 2); s.hatCount = Math.floor(eighth);
      s.barPhase = beat % 4; s.sinceKick = (ph * 60) / BPM; s.ioi = 60000 / BPM;
      for (let i = 0; i < FFT_N; i++) {
        const v = (spec[i] * 255) | 0;
        this.fft.set([v, v, v, 255], i * 4);
      }
      for (let i = 0; i < WAVE_N; i++) {
        const x = i / WAVE_N;
        let w = kickEnv * 0.8 * Math.sin(2 * Math.PI * (2.2 + 0.6 * ph) * x);
        w += bassEnv * 0.45 * (Math.sin(2 * Math.PI * 3 * x) + 0.5 * Math.sin(2 * Math.PI * 6 * x + 1) + 0.25 * Math.sin(2 * Math.PI * 9 * x + 2));
        w += sec.pad * 0.12 * (Math.sin(2 * Math.PI * 5 * x + t) + Math.sin(2 * Math.PI * 7 * x + 2 * t));
        w += (snareEnv * 0.5 + hatEnv * 0.3) * (hash(i * 1.7 + frameSeed) * 2 - 1);
        const v = Math.max(0, Math.min(255, Math.round(128 + 127 * Math.max(-1, Math.min(1, w)))));
        this.wave.set([v, v, v, 255], i * 4);
      }
      return this;
    }
  }

  // A float input named like an audio signal follows that signal while music plays.
  // Counters, tempo and times take their true value. Every other role fills the input's MIN to MAX range.
  const ABSOLUTE_ROLES = new Set(["kickCount", "snareCount", "hatCount", "bpm", "barPhase", "sinceKick", "ioi"]);
  const ROLES = [
    [/kick.?count/i, "kickCount"], [/snare.?count/i, "snareCount"], [/hat.?count/i, "hatCount"], [/^bpm$|^tempo$/i, "bpm"],
    [/^phase$|bar.?phase/i, "barPhase"], [/since.?kick/i, "sinceKick"], [/^ioi$/i, "ioi"],
    [/kick/i, "kickEnv"], [/snare/i, "snare"], [/hat|treble|high|^air$/i, "highs"], [/low.?mid/i, "lowMid"],
    [/bass|\blow|^sub/i, "bass"], [/mid/i, "mid"], [/beat|pulse|bang|hit/i, "beat"], [/energy.*slow|tension/i, "energySlow"],
    [/energy|loud|level|volume|rms|amp|audio|sound|music|signal|fft|spectrum/i, "level"],
  ];
  function audioRole(input) {
    const text = String(input.NAME || "") + " " + String(input.LABEL || "");
    for (const [rx, key] of ROLES) if (rx.test(text)) return key;
    return null;
  }

  /* ---------------------------------------------------------------- source translation */

  const ES3_BUILTINS = [
    "round", "roundEven", "trunc", "sinh", "cosh", "tanh", "asinh", "acosh", "atanh", "isnan", "isinf",
    "transpose", "inverse", "determinant", "outerProduct", "floatBitsToInt", "floatBitsToUint", "intBitsToFloat",
    "uintBitsToFloat", "texelFetch", "textureSize", "smooth", "flat", "sample", "centroid", "layout", "patch",
  ];
  const ES3_ALIASES = `#define texture2D texture
#define texture2DLod textureLod
#define texture2DLodEXT textureLod
#define texture2DProj textureProj
#define textureCube texture
`;

  function matchingParen(src, open) {
    const args = [];
    let depth = 0, argStart = open + 1;
    for (let j = open; j < src.length; j++) {
      const c = src[j];
      if (c === "(") depth++;
      else if (c === ")") { if (--depth === 0) { args.push(src.slice(argStart, j)); return { end: j, args }; } }
      else if (c === "," && depth === 1) { args.push(src.slice(argStart, j)); argStart = j + 1; }
    }
    return null;
  }

  // ISF image macros take the image name as a bare word, so they become plain texture() calls.
  function rewriteImageMacros(src) {
    const rx = /\b(IMG_THIS_NORM_PIXEL|IMG_THIS_PIXEL|IMG_NORM_PIXEL|IMG_PIXEL|IMG_SIZE)\s*\(/g;
    let out = "", last = 0, m;
    while ((m = rx.exec(src))) {
      const call = matchingParen(src, rx.lastIndex - 1);
      if (!call) break;
      const img = call.args[0].trim();
      if (!/^\w+$/.test(img)) continue;
      const coord = call.args[1] === undefined ? "" : rewriteImageMacros(call.args[1]);
      const repl = {
        IMG_THIS_NORM_PIXEL: `textureLod(${img}, isf_FragNormCoord, 0.0)`,
        IMG_THIS_PIXEL: `textureLod(${img}, isf_FragNormCoord, 0.0)`,
        IMG_NORM_PIXEL: `textureLod(${img}, ${coord}, 0.0)`,
        IMG_PIXEL: `textureLod(${img}, (${coord}) / _${img}_imgSize, 0.0)`,
        IMG_SIZE: `_${img}_imgSize`,
      }[m[1]];
      out += src.slice(last, m.index) + repl;
      last = call.end + 1;
      rx.lastIndex = last;
    }
    return out + src.slice(last);
  }

  function stripDirectives(src) {
    return src.replace(/^[ \t]*#\s*version[^\n]*$/gm, "").replace(/^[ \t]*#\s*extension[^\n]*$/gm, "");
  }

  // Desktop GLSL allows "float t = time * 2.0;" at file scope; ES does not. Those initialisers move into _initGlobals().
  function hoistGlobalInits(src) {
    const edits = [], inits = [];
    const DECL = /^\s*(?:(?:highp|mediump|lowp)\s+)?(float|int|bool|vec[234]|ivec[234]|bvec[234]|mat[234](?:x[234])?)\s+([\s\S]+);\s*$/;
    let i = 0, depth = 0, paren = 0, start = 0;
    const n = src.length;
    while (i < n) {
      const c = src[i], d = src[i + 1];
      if (c === "/" && d === "/") { const e = src.indexOf("\n", i); i = e < 0 ? n : e; continue; }
      if (c === "/" && d === "*") { const e = src.indexOf("*/", i + 2); i = e < 0 ? n : e + 2; continue; }
      if (c === "#" && /^[ \t]*$/.test(src.slice(src.lastIndexOf("\n", i - 1) + 1, i))) {
        let e = i;
        while (e < n && (src[e] !== "\n" || src[e - 1] === "\\")) e++;
        i = start = e;
        continue;
      }
      if (c === "{") depth++;
      else if (c === "}") { if (--depth === 0) start = i + 1; }
      else if (c === "(" || c === "[") paren++;
      else if (c === ")" || c === "]") paren--;
      else if (c === ";" && depth === 0 && paren === 0) {
        const clean = src.slice(start, i + 1).replace(/\/\/[^\n]*|\/\*[\s\S]*?\*\//g, "");
        const m = DECL.exec(clean);
        if (m && m[2].includes("=") && !m[2].includes("[")) {
          const parts = [];
          let dp = 0, cur = "";
          for (const ch of m[2]) {
            if (ch === "(") dp++; else if (ch === ")") dp--;
            if (ch === "," && dp === 0) { parts.push(cur); cur = ""; } else cur += ch;
          }
          parts.push(cur);
          const names = [];
          for (const part of parts) {
            const eq = part.indexOf("=");
            const name = (eq < 0 ? part : part.slice(0, eq)).trim();
            names.push(name);
            if (eq >= 0) inits.push(`${name} = ${part.slice(eq + 1).trim()};`);
          }
          edits.push([start, i + 1, `\n${m[1]} ${names.join(", ")};`]);
        }
        start = i + 1;
      }
      i++;
    }
    let out = "", last = 0;
    for (const [a, b, text] of edits) { out += src.slice(last, a) + text; last = b; }
    return { src: out + src.slice(last), inits: inits.join("\n  ") };
  }

  // User functions with the name of a GLSL ES 3.00 built-in would clash, so they get a private name.
  function protectBuiltins(src, extra) {
    const defs = [...extra].map((name) => `#define ${name} ${name}_user`);
    for (const name of ES3_BUILTINS) {
      const rx = new RegExp(`\\b(?:float|vec[234]|int|ivec[234]|mat[234]|bool|bvec[234]|void)\\s+${name}\\s*[\\(=;,]`);
      if (rx.test(src) && !extra.has(name)) defs.push(`#define ${name} ${name}_user`);
    }
    return defs.join("\n");
  }

  const SHADERTOY_NAMES = {
    iResolution: "uniform vec3 iResolution;", iTime: "uniform float iTime;", iTimeDelta: "uniform float iTimeDelta;",
    iFrame: "uniform int iFrame;", iMouse: "uniform vec4 iMouse;", iDate: "uniform vec4 iDate;",
    iChannel0: "uniform sampler2D iChannel0;", iChannel1: "uniform sampler2D iChannel1;",
    iChannel2: "uniform sampler2D iChannel2;", iChannel3: "uniform sampler2D iChannel3;",
    iSampleRate: "uniform float iSampleRate;", iGlobalTime: "uniform float iGlobalTime;",
    iAudioBands: "uniform vec4 iAudioBands;", iAudioEnergy: "uniform vec4 iAudioEnergy;", iKick: "uniform vec4 iKick;",
  };
  const SHADERTOY_MACROS = {
    iBass: "iAudioBands.x", iLowMid: "iAudioBands.y", iMid: "iAudioBands.z", iHighs: "iAudioBands.w",
    iLevel: "iAudioEnergy.w", iBeat: "iAudioEnergy.z", iKickEnv: "iKick.x",
  };

  const PRELUDE_HEAD = `#version 300 es
precision highp float;
precision highp int;
precision highp sampler2D;
layout(location = 0) out vec4 _fragOut;
in vec2 isf_FragNormCoord;
#define varying in
#define vv_FragNormCoord isf_FragNormCoord
#define gl_FragColor _fragOut
${ES3_ALIASES}`;

  // Returns { source, headerLines, samplers: [{name, kind, arg}] } for one shader.
  function translate(shader, fixes = { hoist: false, rename: new Set() }) {
    const isf = shader.fmt === "isf";
    const decls = [];
    let renamed = "";
    const vdecls = []; // plain uniforms that a custom vertex shader may read
    const samplers = [];
    let body = stripDirectives(shader.src);
    const sampler = (name, kind, arg) => {
      samplers.push({ name, kind, arg });
      decls.push(`uniform sampler2D ${name};`);
      vdecls.push(`uniform vec2 _${name}_imgSize;`, `uniform vec4 _${name}_imgRect;`, `uniform bool _${name}_flip;`);
    };
    if (isf) {
      vdecls.push("uniform float TIME;", "uniform float TIMEDELTA;", "uniform vec2 RENDERSIZE;", "uniform int PASSINDEX;",
        "uniform int FRAMEINDEX;", "uniform vec4 DATE;");
      let imageCount = 0;
      for (const input of shader.inputs || []) {
        const n = input.NAME;
        if (!/^[A-Za-z_]\w*$/.test(n)) continue;
        switch (input.TYPE) {
          case "float": vdecls.push(`uniform float ${n};`); break;
          case "bool": case "event": vdecls.push(`uniform bool ${n};`); break;
          case "long": vdecls.push(`uniform int ${n};`); break;
          case "color": vdecls.push(`uniform vec4 ${n};`); break;
          case "point2D": vdecls.push(`uniform vec2 ${n};`); break;
          case "image": sampler(n, "image", imageCount++); break;
          case "audio": sampler(n, "wave"); break;
          case "audioFFT": sampler(n, "fft"); break;
        }
      }
      for (const name of Object.keys(shader.imported || {})) sampler(name, "image", imageCount++);
      const targets = new Set();
      for (const p of shader.passes || []) if (p.TARGET && !targets.has(p.TARGET)) { targets.add(p.TARGET); sampler(p.TARGET, "buffer", p.TARGET); }
      for (const n of shader.persistentBuffers || []) if (!targets.has(n)) { targets.add(n); sampler(n, "buffer", n); }
      body = rewriteImageMacros(body);
      if (samplers.some((x) => x.name === "texture")) {
        // The built-in texture() is hidden by a variable of that name: rename the variable and sample with textureLod.
        renamed = "#define texture isf_texture_var\n#undef texture2D\n#define texture2D(s, uv) textureLod(s, uv, 0.0)\n";
      }
    } else {
      const declared = new Set((shader.uniforms || []).map((u) => u[1]));
      for (const [name, decl] of Object.entries(SHADERTOY_NAMES)) {
        if (!declared.has(name) && new RegExp(`\\b${name}\\b`).test(body)) decls.push(decl);
      }
      for (const [name, expr] of Object.entries(SHADERTOY_MACROS)) {
        if (new RegExp(`\\b${name}\\b`).test(body)) decls.push(`#define ${name} ${expr}`);
      }
      for (const [type, name] of shader.uniforms || []) {
        if (type !== "sampler2D") continue;
        samplers.push({ name, kind: /^(backbuffer|bb)$/.test(name) ? "backbuffer" : "noise" });
      }
      for (const name of ["iChannel0", "iChannel1", "iChannel2", "iChannel3"]) {
        if (new RegExp(`\\b${name}\\b`).test(body) && !(shader.uniforms || []).some((u) => u[1] === name)) samplers.push({ name, kind: "noise" });
      }
    }
    decls.unshift(...vdecls);
    const varyings = [...body.matchAll(/^[ \t]*varying\s+\w+\s+(\w+)/gm)].map((m) => m[1]).filter((v) => v !== "surfacePosition");
    if (varyings.length && !shader.vs) throw new Error(`Needs a vertex shader (.vs file) that is not in the source folder: it reads the custom varying ${varyings.join(", ")}.`);
    let tail = "";
    let init = "";
    if (fixes.hoist) {
      const h = hoistGlobalInits(body);
      body = h.src;
      init = "_initGlobals();";
      decls.push("void _initGlobals();");
      tail += `\nvoid _initGlobals() {\n  ${h.inits}\n}\n`;
    }
    if (!isf && /\bmainImage\s*\(/.test(body) && !/\bvoid\s+main\s*\(/.test(body)) {
      tail += `\nvoid main() { ${init} vec4 c = vec4(0.0, 0.0, 0.0, 1.0); mainImage(c, gl_FragCoord.xy); _fragOut = c; }\n`;
    } else if (init) body = body.replace(/(\bvoid\s+main\s*\(\s*(?:void)?\s*\)\s*\{)/, `$1 ${init}`);
    const head = PRELUDE_HEAD + renamed + protectBuiltins(decls.join("\n") + "\n" + body, fixes.rename) + "\n" + decls.join("\n") + "\n#line 1\n";
    let vertex = "";
    if (shader.vs) {
      // ISF vertex shaders call isf_vertShaderInit() first, then set their own varyings.
      vertex = `#version 300 es
precision highp float;
precision highp int;
layout(location = 0) in vec2 _vpos;
out vec2 isf_FragNormCoord;
#define varying out
#define attribute in
#define vv_FragNormCoord isf_FragNormCoord
${vdecls.join("\n")}
void isf_vertShaderInit() { isf_FragNormCoord = _vpos * 0.5 + 0.5; gl_Position = vec4(_vpos, 0.0, 1.0); }
#define vv_vertShaderInit isf_vertShaderInit
#line 1
${stripDirectives(shader.vs)}`;
    }
    return { source: head + body + tail, vertex, headerLines: head.split("\n").length - 1, samplers };
  }

  /* ---------------------------------------------------------------- tiny expression evaluator (ISF pass sizes) */

  function evalExpr(text, vars) {
    const s = String(text).replace(/\s+/g, "");
    let i = 0;
    const fns = { floor: Math.floor, ceil: Math.ceil, round: Math.round, min: Math.min, max: Math.max, abs: Math.abs, pow: Math.pow, sqrt: Math.sqrt };
    function primary() {
      if (s[i] === "(") { i++; const v = sum(); i++; return v; }
      const num = /^\d*\.?\d+(?:e[+-]?\d+)?/i.exec(s.slice(i));
      if (num) { i += num[0].length; return parseFloat(num[0]); }
      const id = /^\$?[A-Za-z_]\w*/.exec(s.slice(i));
      if (!id) throw new Error("bad expression " + text);
      i += id[0].length;
      const name = id[0].replace("$", "");
      if (s[i] === "(") {
        i++;
        const args = [];
        while (s[i] !== ")") { args.push(sum()); if (s[i] === ",") i++; }
        i++;
        if (!fns[name]) throw new Error("bad function " + name);
        return fns[name](...args);
      }
      if (!(name in vars)) throw new Error("unknown name " + name);
      return Number(vars[name]);
    }
    function unary() { if (s[i] === "-") { i++; return -unary(); } if (s[i] === "+") i++; return primary(); }
    function product() {
      let v = unary();
      while (s[i] === "*" || s[i] === "/" || s[i] === "%") { const op = s[i++], r = unary(); v = op === "*" ? v * r : op === "/" ? v / r : v % r; }
      return v;
    }
    function sum() { let v = product(); while (s[i] === "+" || s[i] === "-") { const op = s[i++], r = product(); v = op === "+" ? v + r : v - r; } return v; }
    return sum();
  }

  /* ---------------------------------------------------------------- renderer */

  const VERT = `#version 300 es
layout(location = 0) in vec2 pos;
out vec2 isf_FragNormCoord;
out vec2 surfacePosition;
void main() { isf_FragNormCoord = pos * 0.5 + 0.5; surfacePosition = pos; gl_Position = vec4(pos, 0.0, 1.0); }`;

  const PRESENT = `#version 300 es
precision highp float;
uniform sampler2D img;
uniform float useAlpha;
in vec2 isf_FragNormCoord;
out vec4 o;
void main() {
  vec4 c = texture(img, isf_FragNormCoord);
  if (any(isnan(c)) || any(isinf(c))) c = vec4(0.0);
  c = clamp(c, 0.0, 1.0);
  o = vec4(useAlpha > 0.5 ? c.rgb * c.a : c.rgb, 1.0);
}`;

  // A mask shows source A where it is white and source B where it is black.
  const MASK_MIX = `#version 300 es
precision highp float;
uniform sampler2D a, b, m;
uniform vec3 useAlpha;
in vec2 isf_FragNormCoord;
out vec4 o;
vec3 rgb(vec4 c, float alpha) { return alpha > 0.5 ? c.rgb * c.a : c.rgb; }
void main() {
  vec2 uv = isf_FragNormCoord;
  float w = dot(rgb(texture(m, uv), useAlpha.z), vec3(0.2126, 0.7152, 0.0722));
  o = vec4(mix(rgb(texture(b, uv), useAlpha.y), rgb(texture(a, uv), useAlpha.x), clamp(w, 0.0, 1.0)), 1.0);
}`;

  // Stand-in for camera or video input of effects: colour fields, moving shapes, a grid and colour bars.
  const TEST_IMAGE = `#version 300 es
precision highp float;
uniform float t;
uniform float variant;
uniform vec2 size;
in vec2 isf_FragNormCoord;
out vec4 o;
vec3 pal(float x) { return 0.5 + 0.5 * cos(6.2831 * (x + vec3(0.0, 0.33, 0.67) + variant * 0.3)); }
void main() {
  vec2 uv = isf_FragNormCoord;
  vec2 p = (uv - 0.5) * vec2(size.x / size.y, 1.0);
  vec3 c = mix(pal(0.05 + 0.1 * sin(t * 0.2)), pal(0.5 + uv.y * 0.4 + 0.1 * sin(t * 0.3)), uv.y);
  c *= 0.55 + 0.45 * sin(p.x * 5.0 + t * 0.6) * sin(p.y * 4.0 - t * 0.4);
  for (int i = 0; i < 4; i++) {
    float fi = float(i);
    vec2 q = vec2(0.5 * sin(t * (0.4 + 0.15 * fi) + fi * 1.7), 0.28 * cos(t * (0.5 + 0.1 * fi) + fi * 2.3));
    float d = length(p - q) - (0.09 + 0.03 * fi);
    c = mix(c, pal(fi * 0.23 + t * 0.05 + 0.5), smoothstep(0.004, -0.004, d));
    c = mix(c, vec3(1.0), smoothstep(0.004, 0.0, abs(d) - 0.003));
  }
  vec2 g = abs(fract(p * 6.0 + 0.5) - 0.5);
  c = mix(c, vec3(1.0), 0.25 * smoothstep(0.02, 0.0, min(g.x, g.y)));
  if (uv.y < 0.1) c = pal(floor(uv.x * 8.0) / 8.0 + 0.2);
  o = vec4(c, 1.0);
}`;

  function makeShader(gl, type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    return sh;
  }

  class Renderer {
    constructor(opts = {}) {
      this.canvas = opts.canvas || document.createElement("canvas");
      this.w = opts.width || 480;
      this.h = opts.height || 270;
      this.canvas.width = this.w;
      this.canvas.height = this.h;
      const gl = (this.gl = this.canvas.getContext("webgl2", { alpha: false, antialias: false, preserveDrawingBuffer: true, powerPreference: "high-performance" }));
      if (!gl) throw new Error("This browser has no WebGL2.");
      this.floatTargets = !!gl.getExtension("EXT_color_buffer_float");
      this.floatLinear = !!gl.getExtension("OES_texture_float_linear");
      this.lost = false;
      this.canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); this.lost = true; });
      this.vao = gl.createVertexArray();
      gl.bindVertexArray(this.vao);
      const vb = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, vb);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      this.fbo = gl.createFramebuffer();
      this.vs = makeShader(gl, gl.VERTEX_SHADER, VERT);
      this.present = this.link(PRESENT);
      this.testProgram = this.link(TEST_IMAGE);
      this.maskProgram = this.link(MASK_MIX);
      this.fftTex = this.texture(FFT_N, 1, new Uint8Array(FFT_N * 4), gl.RGBA8, true);
      this.waveTex = this.texture(WAVE_N, 1, new Uint8Array(WAVE_N * 4), gl.RGBA8, true);
      const noise = new Uint8Array(256 * 256 * 4);
      for (let i = 0; i < noise.length; i++) noise[i] = (hash(i * 0.37) * 256) | 0;
      this.noiseTex = this.texture(256, 256, noise, gl.RGBA8, true, true);
      this.music = new FakeMusic();
      this.testTex = [];
      this.sceneTex = null;
      this.allocate();
    }

    link(fragSrc) {
      const gl = this.gl;
      const fs = makeShader(gl, gl.FRAGMENT_SHADER, fragSrc);
      const p = gl.createProgram();
      gl.attachShader(p, this.vs);
      gl.attachShader(p, fs);
      gl.bindAttribLocation(p, 0, "pos");
      gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
        const log = gl.getShaderInfoLog(fs) || gl.getProgramInfoLog(p);
        gl.deleteProgram(p);
        gl.deleteShader(fs);
        const err = new Error(log);
        err.glLog = log;
        throw err;
      }
      gl.deleteShader(fs);
      return p;
    }

    texture(w, h, data, internal, linear = true, repeat = false) {
      const gl = this.gl;
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texImage2D(gl.TEXTURE_2D, 0, internal, w, h, 0, gl.RGBA, internal === gl.RGBA32F ? gl.FLOAT : gl.UNSIGNED_BYTE, data || null);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, linear ? gl.LINEAR : gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, linear ? gl.LINEAR : gl.NEAREST);
      const wrap = repeat ? gl.REPEAT : gl.CLAMP_TO_EDGE;
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrap);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wrap);
      return { tex, w, h, internal };
    }

    allocate() {
      const gl = this.gl;
      for (const t of [...this.testTex, this.sceneTex]) if (t) gl.deleteTexture(t.tex);
      this.testTex = [0, 1, 2].map(() => this.texture(this.w, this.h, null, gl.RGBA8));
      this.sceneTex = this.texture(this.w, this.h, null, gl.RGBA8);
      this.testFrame = null;
    }

    setSize(w, h) {
      if (w === this.w && h === this.h) return;
      this.w = this.canvas.width = w;
      this.h = this.canvas.height = h;
      this.allocate();
    }

    target(tex) {
      const gl = this.gl;
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbo);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex.tex, 0);
      gl.viewport(0, 0, tex.w, tex.h);
    }

    clearTexture(tex) {
      const gl = this.gl;
      this.target(tex);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
    }

    // Compile a catalog record. Returns a Compiled object, or throws an Error whose message is the GL log.
    // Desktop GLSL is looser than WebGL2. On known complaints the source is translated again with a fix.
    compile(shader) {
      const gl = this.gl;
      const fixes = { hoist: false, rename: new Set() };
      let log = "";
      for (let attempt = 0; attempt < 5; attempt++) {
        const tr = translate(shader, fixes);
        const fs = makeShader(gl, gl.FRAGMENT_SHADER, tr.source);
        const vs = tr.vertex ? makeShader(gl, gl.VERTEX_SHADER, tr.vertex) : this.vs;
        const program = gl.createProgram();
        gl.attachShader(program, vs);
        gl.attachShader(program, fs);
        gl.bindAttribLocation(program, 0, "pos");
        gl.linkProgram(program);
        if (gl.getProgramParameter(program, gl.LINK_STATUS)) {
          gl.deleteShader(fs);
          if (tr.vertex) gl.deleteShader(vs);
          const c = new Compiled(this, shader, program, tr);
          c.fixes = [fixes.hoist ? "global initialisers moved into main" : "", ...[...fixes.rename].map((n) => `renamed ${n}`)].filter(Boolean);
          return c;
        }
        log = (gl.getShaderInfoLog(fs) || (tr.vertex && gl.getShaderInfoLog(vs) ? "Vertex shader: " + gl.getShaderInfoLog(vs) : "") || gl.getProgramInfoLog(program) || "link failed").replace(/ERROR: (\d+):(\d+)/g, (m, a, n) => `ERROR: line ${Math.max(1, Number(n))}`).trim();
        gl.deleteProgram(program);
        gl.deleteShader(fs);
        if (tr.vertex) gl.deleteShader(vs);
        const before = fixes.hoist + [...fixes.rename].join();
        if (/global variable initializers must be constant/.test(log)) fixes.hoist = true;
        for (const m of log.matchAll(/'(\w+)' : (?:Name of a built-in function cannot be redeclared as function|Illegal use of reserved word|syntax error)/g)) fixes.rename.add(m[1]);
        if (fixes.hoist + [...fixes.rename].join() === before) break;
      }
      throw new Error(log);
    }

    disposeCompiled(c) {
      const gl = this.gl;
      gl.deleteProgram(c.program);
      for (const b of c.buffers.values()) for (const t of b.tex) gl.deleteTexture(t.tex);
      for (const t of c.out || []) gl.deleteTexture(t.tex);
    }

    testImage(t, frame) {
      if (this.testFrame === frame) return;
      this.testFrame = frame;
      const gl = this.gl;
      gl.useProgram(this.testProgram);
      gl.uniform1f(gl.getUniformLocation(this.testProgram, "t"), t);
      gl.uniform2f(gl.getUniformLocation(this.testProgram, "size"), this.w, this.h);
      this.testTex.forEach((tex, i) => {
        this.target(tex);
        gl.uniform1f(gl.getUniformLocation(this.testProgram, "variant"), i);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      });
    }

    // Draws one frame of a compiled shader into its own output texture and returns that texture.
    // state: { t, dt, frame, music: bool, mouse: [x, y], params: {name: value}, inputTex: [texture or null] }
    draw(c, state) {
      const gl = this.gl;
      gl.bindVertexArray(this.vao);
      gl.disable(gl.BLEND);
      const mus = this.music.update(state.t, state.music);
      if (c.usesImage) this.testImage(state.t, state.t);
      if (c.usesFft) { gl.bindTexture(gl.TEXTURE_2D, this.fftTex.tex); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, FFT_N, 1, gl.RGBA, gl.UNSIGNED_BYTE, mus.fft); }
      if (c.usesWave) { gl.bindTexture(gl.TEXTURE_2D, this.waveTex.tex); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, WAVE_N, 1, gl.RGBA, gl.UNSIGNED_BYTE, mus.wave); }
      c.ensureBuffers(this.w, this.h, state.params);
      c.ensureOut(this.w, this.h);
      gl.useProgram(c.program);
      const passes = c.passes;
      const outWrite = 1 - c.outRead;
      for (let i = 0; i < passes.length; i++) {
        const last = i === passes.length - 1;
        let buf = null, tw = this.w, th = this.h;
        if (last) this.target(c.out[outWrite]);
        else if (passes[i].TARGET && c.buffers.has(passes[i].TARGET)) {
          buf = c.buffers.get(passes[i].TARGET);
          this.target(buf.tex[1 - buf.read]);
          tw = buf.w; th = buf.h;
        } else { this.target(c.scratch(this.w, this.h)); }
        const ctx = { ...state, pass: i, rw: tw, rh: th, sig: mus.s, date: c.date() };
        c.bind(ctx);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        if (buf) buf.read = 1 - buf.read;
      }
      c.outRead = outWrite;
      return c.out[c.outRead];
    }

    // Puts a texture on the canvas. ISF output is straight alpha over black.
    show(tex, useAlpha) {
      const gl = this.gl;
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, this.w, this.h);
      gl.useProgram(this.present);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, tex.tex);
      gl.uniform1i(gl.getUniformLocation(this.present, "img"), 0);
      gl.uniform1f(gl.getUniformLocation(this.present, "useAlpha"), useAlpha);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }

    // Draws one frame of a compiled shader to the canvas.
    frame(c, state) {
      this.show(this.draw(c, state), c.shader.fmt === "isf" ? 1 : 0);
    }

    // Draws a shader with its input generators.
    // sc: { type: "generator" | "effect" | "mask", main: Compiled, a: Compiled or null, b: Compiled or null }
    // An effect reads generator a as its input image. A mask mixes a (where white) and b (where black).
    // Where a generator is missing, the built-in test picture stands in.
    scene(sc, state) {
      const gl = this.gl;
      const alpha = (c) => (c && c.shader.fmt === "isf" ? 1 : 0);
      if (sc.type === "generator") { this.frame(sc.main, state); return; }
      if (sc.type !== "effect" && sc.type !== "mask") throw new Error("unknown scene type " + sc.type);
      this.testImage(state.t, state.t);
      const source = (g) => (g ? this.draw(g, { ...state, frame: g.frames++, inputTex: null, params: g.sourceParams }) : null);
      const a = source(sc.a);
      if (sc.type === "effect") { this.frame(sc.main, { ...state, inputTex: [a] }); return; }
      const b = source(sc.b);
      const m = this.draw(sc.main, { ...state, inputTex: [a] });
      this.target(this.sceneTex);
      gl.useProgram(this.maskProgram);
      [[a || this.testTex[0], "a"], [b || this.testTex[1], "b"], [m, "m"]].forEach(([tex, name], i) => {
        gl.activeTexture(gl.TEXTURE0 + i);
        gl.bindTexture(gl.TEXTURE_2D, tex.tex);
        gl.uniform1i(gl.getUniformLocation(this.maskProgram, name), i);
      });
      gl.uniform3f(gl.getUniformLocation(this.maskProgram, "useAlpha"), alpha(sc.a), alpha(sc.b), alpha(sc.main));
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.activeTexture(gl.TEXTURE0);
      this.show(this.sceneTex, 0);
    }

    // RGBA bytes of the last frame, rows bottom to top.
    pixels() {
      const gl = this.gl;
      const px = new Uint8Array(this.w * this.h * 4);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.readPixels(0, 0, this.w, this.h, gl.RGBA, gl.UNSIGNED_BYTE, px);
      return px;
    }
  }

  class Compiled {
    constructor(r, shader, program, tr) {
      this.r = r;
      this.shader = shader;
      this.program = program;
      this.samplers = tr.samplers;
      this.headerLines = tr.headerLines;
      this.buffers = new Map();
      this.scratchTex = null;
      this.isf = shader.fmt === "isf";
      this.passes = this.isf && shader.passes && shader.passes.length ? shader.passes : [{}];
      this.persistent = new Set([...(shader.passes || []).filter((p) => p.PERSISTENT && p.TARGET).map((p) => p.TARGET), ...(shader.persistentBuffers || [])]);
      this.feedback = this.persistent.size > 0 || this.samplers.some((s) => s.kind === "backbuffer");
      this.usesImage = this.samplers.some((s) => s.kind === "image" || s.kind === "noise");
      this.usesFft = this.samplers.some((s) => s.kind === "fft");
      this.usesWave = this.samplers.some((s) => s.kind === "wave");
      this.params = this.describeParams();
      this.audioParams = this.params.filter((p) => p.role);
      this.uniforms = this.collectUniforms();
      this.version = 0;
      this.frames = 0;
      this.sourceParams = this.defaults();
    }

    describeParams() {
      const out = [];
      const sh = this.shader;
      if (this.isf) {
        for (const i of sh.inputs || []) {
          if (["image", "audio", "audioFFT"].includes(i.TYPE)) continue;
          const p = { name: i.NAME, label: i.LABEL || i.NAME, type: i.TYPE, min: i.MIN, max: i.MAX, values: i.VALUES, labels: i.LABELS };
          if (i.TYPE === "float") {
            p.min = Number.isFinite(i.MIN) ? i.MIN : 0;
            p.max = Number.isFinite(i.MAX) ? i.MAX : Math.max(1, Number.isFinite(i.DEFAULT) ? i.DEFAULT * 2 : 1);
            p.def = Number.isFinite(i.DEFAULT) ? i.DEFAULT : p.min;
            p.role = sh.kind === "effect" ? null : audioRole(i);
          } else if (i.TYPE === "long") p.def = i.DEFAULT ?? (i.VALUES ? i.VALUES[0] : 0);
          else if (i.TYPE === "bool" || i.TYPE === "event") p.def = Number(i.DEFAULT ?? 0);
          else if (i.TYPE === "color") p.def = Array.isArray(i.DEFAULT) ? i.DEFAULT : [1, 1, 1, 1];
          else if (i.TYPE === "point2D") p.def = Array.isArray(i.DEFAULT) ? i.DEFAULT : [0.5, 0.5];
          else continue;
          out.push(p);
        }
      } else {
        const known = new Set(["time", "resolution", "mouse", "surfaceSize", "backbuffer", "bb", "tex0", "tex1", "tex2", "tex3", "speed", ...Object.keys(SIGNAL_UNIFORMS)]);
        for (const [type, name] of sh.uniforms || []) {
          if (known.has(name) || /^i[A-Z]/.test(name) || type === "sampler2D") continue;
          if (type === "float") out.push({ name, label: name, type: "float", min: 0, max: 4, def: DEFAULT_FLOATS[name] ?? 1 });
          else if (type === "vec2") out.push({ name, label: name, type: "point2D", def: [0.5, 0.5] });
          else if (type === "int") out.push({ name, label: name, type: "long", def: 1, values: [0, 1, 2, 3, 4] });
        }
      }
      return out;
    }

    defaults() {
      const v = {};
      for (const p of this.params) v[p.name] = p.def;
      return v;
    }

    collectUniforms() {
      const gl = this.r.gl;
      const n = gl.getProgramParameter(this.program, gl.ACTIVE_UNIFORMS);
      const list = [];
      for (let i = 0; i < n; i++) {
        const info = gl.getActiveUniform(this.program, i);
        const name = info.name.replace(/\[0\]$/, "").replace(/_user$/, "").replace(/^isf_texture_var$/, "texture");
        list.push({ name, type: info.type, loc: gl.getUniformLocation(this.program, info.name) });
      }
      return list;
    }

    date() {
      const d = new Date();
      return [d.getFullYear(), d.getMonth() + 1, d.getDate(), d.getHours() * 3600 + d.getMinutes() * 60 + d.getSeconds()];
    }

    scratch(w, h) {
      if (!this.scratchTex || this.scratchTex.w !== w || this.scratchTex.h !== h) {
        if (this.scratchTex) this.r.gl.deleteTexture(this.scratchTex.tex);
        this.scratchTex = this.r.texture(w, h, null, this.r.gl.RGBA8);
      }
      return this.scratchTex;
    }

    // (Re)creates pass buffers when the output size or a size expression changes.
    ensureBuffers(w, h, params) {
      const r = this.r, gl = r.gl;
      const vars = { WIDTH: w, HEIGHT: h, ...(params || {}) };
      const wanted = new Map();
      for (const p of this.passes) {
        if (!p.TARGET || wanted.has(p.TARGET)) continue;
        let bw = w, bh = h;
        try {
          if (p.WIDTH !== undefined) bw = evalExpr(p.WIDTH, vars);
          if (p.HEIGHT !== undefined) bh = evalExpr(p.HEIGHT, vars);
        } catch (e) { /* keep output size */ }
        wanted.set(p.TARGET, { w: Math.max(1, Math.min(4096, Math.round(bw))), h: Math.max(1, Math.min(4096, Math.round(bh))), float: !!p.FLOAT });
      }
      for (const name of this.persistent) if (!wanted.has(name) && !this.buffers.has(name)) wanted.set(name, { w, h, float: false });
      for (const [name, spec] of wanted) {
        const have = this.buffers.get(name);
        if (have && have.w === spec.w && have.h === spec.h) continue;
        if (have) for (const t of have.tex) gl.deleteTexture(t.tex);
        // ISF FLOAT means 32-bit: shaders store counters such as 4242 that 16-bit floats cannot hold.
        const internal = spec.float && r.floatTargets ? gl.RGBA32F : gl.RGBA8;
        const tex = [0, 1].map(() => r.texture(spec.w, spec.h, null, internal, internal !== gl.RGBA32F || r.floatLinear));
        tex.forEach((t) => r.clearTexture(t));
        this.buffers.set(name, { ...spec, tex, read: 0 });
      }
    }

    // Clears feedback state so a run starts from frame 0.
    reset() {
      for (const b of this.buffers.values()) { b.tex.forEach((t) => this.r.clearTexture(t)); b.read = 0; }
      for (const t of this.out || []) this.r.clearTexture(t);
      this.frames = 0;
    }

    // Two textures: the frame being drawn and the one before (sandbox shaders read it as "backbuffer").
    ensureOut(w, h) {
      const r = this.r, gl = r.gl;
      if (this.out && this.out[0].w === w && this.out[0].h === h) return;
      for (const t of this.out || []) gl.deleteTexture(t.tex);
      this.out = [0, 1].map(() => r.texture(w, h, null, gl.RGBA8));
      this.outRead = 0;
    }

    bind(ctx) {
      const gl = this.r.gl, r = this.r;
      const sig = ctx.sig, mouse = ctx.mouse || [0.5, 0.5];
      const params = ctx.params || {};
      const vec = (u, a) => { const f = { [gl.FLOAT_VEC2]: gl.uniform2fv, [gl.FLOAT_VEC3]: gl.uniform3fv, [gl.FLOAT_VEC4]: gl.uniform4fv }[u.type]; if (f) f.call(gl, u.loc, a.slice(0, { [gl.FLOAT_VEC2]: 2, [gl.FLOAT_VEC3]: 3, [gl.FLOAT_VEC4]: 4 }[u.type])); };
      let unit = 0;
      for (const u of this.uniforms) {
        if (!u.loc) continue;
        const n = u.name;
        if (u.type === gl.SAMPLER_2D) {
          const s = this.samplers.find((x) => x.name === n);
          if (!s) continue;
          let tex;
          if (s.kind === "image") tex = (ctx.inputTex && ctx.inputTex[s.arg || 0]) || r.testTex[Math.min(2, s.arg || 0)];
          else if (s.kind === "noise") tex = r.noiseTex;
          else if (s.kind === "fft") tex = r.fftTex;
          else if (s.kind === "wave") tex = r.waveTex;
          else if (s.kind === "backbuffer") tex = this.out[this.outRead];
          else if (s.kind === "buffer") { const b = this.buffers.get(s.arg); tex = b ? b.tex[b.read] : r.noiseTex; }
          gl.activeTexture(gl.TEXTURE0 + unit);
          gl.bindTexture(gl.TEXTURE_2D, tex.tex);
          gl.uniform1i(u.loc, unit++);
          continue;
        }
        if (/^_.+_imgRect$/.test(n)) {
          const tex = r.testTex[0];
          gl.uniform4f(u.loc, 0, 0, tex.w, tex.h);
          continue;
        }
        if (/^_.+_flip$/.test(n)) { gl.uniform1i(u.loc, 0); continue; }
        if (/^_.+_imgSize$/.test(n)) {
          const s = this.samplers.find((x) => `_${x.name}_imgSize` === n);
          let tex = r.testTex[0];
          if (s && s.kind === "fft") tex = r.fftTex; else if (s && s.kind === "wave") tex = r.waveTex;
          else if (s && s.kind === "buffer") { const b = this.buffers.get(s.arg); if (b) tex = b.tex[0]; }
          gl.uniform2f(u.loc, tex.w, tex.h);
          continue;
        }
        switch (n) {
          case "TIME": case "time": case "iTime": case "iGlobalTime": gl.uniform1f(u.loc, ctx.t); continue;
          case "TIMEDELTA": case "iTimeDelta": gl.uniform1f(u.loc, ctx.dt || 1 / 60); continue;
          case "FRAMEINDEX": case "iFrame": gl.uniform1i(u.loc, ctx.frame | 0); continue;
          case "PASSINDEX": gl.uniform1i(u.loc, ctx.pass | 0); continue;
          case "RENDERSIZE": gl.uniform2f(u.loc, ctx.rw, ctx.rh); continue;
          case "surfaceSize": gl.uniform2f(u.loc, r.w, r.h); continue;
          case "resolution": u.type === gl.FLOAT_VEC3 ? gl.uniform3f(u.loc, r.w, r.h, 1) : gl.uniform2f(u.loc, r.w, r.h); continue;
          case "iResolution": gl.uniform3f(u.loc, r.w, r.h, 1); continue;
          case "mouse": u.type === gl.FLOAT_VEC4 ? gl.uniform4f(u.loc, mouse[0], mouse[1], mouse[0], mouse[1]) : gl.uniform2f(u.loc, mouse[0], mouse[1]); continue;
          case "iMouse": gl.uniform4f(u.loc, mouse[0] * r.w, mouse[1] * r.h, 0, 0); continue;
          case "DATE": case "iDate": gl.uniform4fv(u.loc, ctx.date); continue;
          case "iSampleRate": gl.uniform1f(u.loc, 44100); continue;
          case "iAudioBands": gl.uniform4f(u.loc, sig.bass, sig.lowMid, sig.mid, sig.highs); continue;
          case "iAudioEnergy": gl.uniform4f(u.loc, sig.energyFast, sig.energySlow, sig.beat, sig.level); continue;
          case "iKick": gl.uniform4f(u.loc, sig.kickEnv, sig.kickPulse, sig.bpm, sig.confidence); continue;
          case "speed": gl.uniform1f(u.loc, 1); continue;
        }
        if (n in SIGNAL_UNIFORMS) { gl.uniform1f(u.loc, SIGNAL_UNIFORMS[n](sig)); continue; }
        const p = this.params.find((x) => x.name === n);
        if (!p) continue;
        let v = params[n] ?? p.def;
        if (p.role && ctx.music !== false) v = ABSOLUTE_ROLES.has(p.role) ? sig[p.role] : p.min + (p.max - p.min) * (sig[p.role] ?? 0);
        else if (p.role) v = p.min;
        switch (p.type) {
          case "float": gl.uniform1f(u.loc, Number(v)); break;
          case "bool": case "event": gl.uniform1i(u.loc, Number(v) ? 1 : 0); break;
          case "long": gl.uniform1i(u.loc, Number(v) | 0); break;
          case "color": case "point2D": vec(u, Array.from(v)); break;
        }
      }
      gl.activeTexture(gl.TEXTURE0);
    }
  }

  const SIGNAL_UNIFORMS = {
    bass: (s) => s.bass, lowMid: (s) => s.lowMid, mid: (s) => s.mid, highs: (s) => s.highs, level: (s) => s.level,
    kickEnv: (s) => s.kickEnv, kickPulse: (s) => s.kickPulse, energyFast: (s) => s.energyFast, energySlow: (s) => s.energySlow,
    beat: (s) => s.beat, snare: (s) => s.snare, hat: (s) => s.hat, bin0: (s) => s.bass, bin1: (s) => s.mid, bin2: (s) => s.highs,
  };
  const DEFAULT_FLOATS = { zoom: 1 };

  /* ---------------------------------------------------------------- measuring */

  const SAMPLE_T = 11.7;
  const WARM_FRAMES = 120;
  const FPS = 30;

  // Renders a short deterministic run and returns RGBA frames at SAMPLE_T, +0.5 s and +1.5 s.
  function capture(r, c, music, onFrame) {
    const times = [SAMPLE_T, SAMPLE_T + 0.5, SAMPLE_T + 1.5];
    const frames = [];
    const params = c.defaults();
    c.reset();
    r.testFrame = -1;
    let frame = 0;
    const draw = (t) => r.frame(c, { t, dt: 1 / FPS, frame: frame++, music, mouse: [0.5, 0.5], params });
    if (c.feedback) {
      for (let i = WARM_FRAMES; i > 0; i--) draw(SAMPLE_T - i / FPS);
    } else frame = Math.round(SAMPLE_T * FPS);
    for (let k = 0; k < times.length; k++) {
      if (c.feedback && k > 0) for (let t = times[k - 1] + 1 / FPS; t < times[k] - 1e-6; t += 1 / FPS) draw(t);
      draw(times[k]);
      frames.push(r.pixels());
      if (onFrame) onFrame(k);
    }
    return frames;
  }

  function stats(px) {
    const n = px.length / 4;
    let sum = 0, sum2 = 0, sat = 0, hx = 0, hy = 0, hw = 0, bright = 0, gray = 0, hard = 0;
    for (let i = 0; i < px.length; i += 4) {
      const R = px[i] / 255, G = px[i + 1] / 255, B = px[i + 2] / 255;
      const mx = Math.max(R, G, B), mn = Math.min(R, G, B);
      const l = 0.2126 * R + 0.7152 * G + 0.0722 * B;
      sum += l; sum2 += l * l; sat += mx - mn;
      if (mx - mn > 0.15 && mx > 0.15) {
        let h = mx === R ? ((G - B) / (mx - mn)) % 6 : mx === G ? (B - R) / (mx - mn) + 2 : (R - G) / (mx - mn) + 4;
        h *= Math.PI / 3;
        const w = (mx - mn) * mx;
        hx += Math.cos(h) * w; hy += Math.sin(h) * w; hw += w;
      }
      if (l > 0.5) bright++;
      if (mx - mn < 0.04) gray++;
      if (l < 0.08 || l > 0.92) hard++;
    }
    const mean = sum / n;
    const hue = hw > 0.002 * n ? ((Math.atan2(hy, hx) * 180) / Math.PI + 360) % 360 : null;
    return { mean, std: Math.sqrt(Math.max(0, sum2 / n - mean * mean)), sat: sat / n, hue, bright: bright / n, gray: gray / n, hard: hard / n };
  }
  const diff = (a, b) => { let d = 0; for (let i = 0; i < a.length; i += 4) d += Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]); return d / ((a.length / 4) * 3 * 255); };
  const HUES = ["Red", "Orange", "Yellow", "Green", "Cyan", "Blue", "Purple", "Magenta"];
  const hueName = (h) => HUES[Math.floor(((h + 22.5) % 360) / 45)] || "Red";

  // Compile and measure one shader. Never throws.
  // thumb: optional { ctx, x, y, w, h }, the 2D canvas place that gets the music-on frame at SAMPLE_T.
  function verifyOne(r, shader, thumb) {
    const t0 = performance.now();
    let c;
    try { c = r.compile(shader); } catch (e) { return { status: "error", error: String(e.message || e).slice(0, 600) }; }
    try {
      const on = capture(r, c, true, (k) => { if (k === 0 && thumb) thumb.ctx.drawImage(r.canvas, thumb.x, thumb.y, thumb.w, thumb.h); });
      const st = on.map(stats);
      const motion = diff(on[0], on[1]);
      const off = capture(r, c, false);
      const reactive = diff(on[0], off[0]);
      const spatial = Math.max(...st.map((s) => s.std));
      const meanLuma = st[0].mean;
      let status = "ok";
      if (spatial < 0.006) status = meanLuma < 0.02 ? "blank" : "flat";
      else if (motion < 0.002 && Math.max(diff(on[1], on[2]), diff(on[0], on[2])) < 0.002) status = "static";
      const look = status === "blank" ? "Dark" : meanLuma < 0.06 ? "Dark" : st[0].sat < 0.07 || st[0].hue === null ? "Gray" : hueName(st[0].hue);
      return {
        status, mean: +meanLuma.toFixed(3), std: +spatial.toFixed(3), sat: +st[0].sat.toFixed(3), motion: +motion.toFixed(4),
        reactive: +reactive.toFixed(4), gray: +Math.min(...st.map((x) => x.gray)).toFixed(3), hard: +Math.min(...st.map((x) => x.hard)).toFixed(3), look, ms: Math.round(performance.now() - t0), feedback: c.feedback,
      };
    } finally { r.disposeCompiled(c); }
  }

  global.ShaderLab = { Renderer, FakeMusic, translate, verifyOne, evalExpr, audioRole, SAMPLE_T, BPM, FFT_N, WAVE_N };
})(window);
