/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Void: thin rings in precession around a small dark body, each with one travelling light. Variant: 0 armillary sphere, 1 nested square gimbals, 2 one plane of many fine rings, 3 three crossed orbits. ParamA size, ParamB viewing tilt. Beat: the rings turn and the lights travel. Kick: the edge of the body lights. Snare: one ring flashes, the next one on the next hit; off during a snare roll. Hat: the travelling lights sparkle. Bass: the rings breathe. Energy: glow around the body. Tension: all rings fold into one plane. Drop: the rings open outward and light up. Wave: runs round the round rings. Spectrum: each ring swings with its own band.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["void"],
  "INPUTS": [
    {"NAME": "Beat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 100000},
    {"NAME": "Kick", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Snare", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Hat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Bass", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Energy", "TYPE": "float", "DEFAULT": 0.3, "MIN": 0, "MAX": 1},
    {"NAME": "Tension", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Drop", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "ParamA", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "ParamB", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "Variant", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 3},
    {"NAME": "inputWave", "TYPE": "audio"},
    {"NAME": "inputFFT", "TYPE": "audioFFT"}
  ],
  "PASSES": [
    {"TARGET": "ear", "WIDTH": "128", "HEIGHT": "1", "PERSISTENT": true, "FLOAT": true},
    {}
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.

#define TAU 6.2831853

// The ear: what the sound looks like now, 128 texels. r is the waveform -1..1, locked to its last shape and
// eased, so that a tone stands still. g is the spectrum 0..1, 44 Hz to 5 kHz on a log scale. Each is gained to its
// own recent peak, which b and a keep. Without a sound source all of it stays 0.
#define EARS 128.0

float raw_wave(float t) { return IMG_NORM_PIXEL(inputWave, vec2(t, 0.5)).r; }

// the waveform from `at`, without its finest ripples
float soft_wave(float at) {
    float sum = 0.0;
    for (int i = -4; i <= 4; i++) sum += (5.0 - abs(float(i))) * raw_wave(at + float(i) * 0.007);
    return sum / 25.0;
}

float raw_tone(float u) {
    return IMG_NORM_PIXEL(inputFFT, vec2(0.002 * pow(125.0, clamp(u, 0.0, 1.0)), 0.5)).r * (0.6 + 3.0 * u * u);
}

vec4 listen(float u) {
    float mean = 0.0;
    for (int i = 0; i < 32; i++) mean += raw_wave((float(i) + 0.5) / 32.0);
    mean /= 32.0;
    float peak = 0.0, top = 0.0;
    for (int i = 0; i < 20; i++) {
        peak = max(peak, abs(soft_wave(0.03 + 0.94 * float(i) / 19.0) - mean));
        top = max(top, raw_tone((float(i) + 0.5) / 20.0));
    }
    // the window starts where it looks most like the shape so far, so that a tone stands still
    float start = 0.0, best = -1000.0;
    for (int i = 0; i < 24; i++) {
        float from = float(i) * 0.016;
        float match = 0.0;
        for (int k = 0; k < 10; k++) {
            float w = (float(k) + 0.5) / 10.0;
            match += (raw_wave(from + 0.03 + w * 0.55) - mean) * IMG_NORM_PIXEL(ear, vec2(w, 0.5)).r;
        }
        if (match > best) {
            best = match;
            start = from;
        }
    }
    float shape = soft_wave(start + 0.03 + u * 0.55) - mean;
    float tone = 0.25 * raw_tone(u - 0.012) + 0.5 * raw_tone(u) + 0.25 * raw_tone(u + 0.012);

    vec4 old = IMG_NORM_PIXEL(ear, vec2(u, 0.5));
    float dt = clamp(TIMEDELTA, 0.008, 0.1);
    float loud = max(max(top, 0.08), old.b * exp(-dt / 4.0));
    float gain = max(max(peak, 0.02), old.a * exp(-dt / 4.0));
    float level = sqrt(clamp(tone / loud, 0.0, 1.0));
    return vec4(mix(old.r, clamp(0.8 * shape / gain, -1.0, 1.0), 1.0 - exp(-dt / 0.06)),
                mix(old.g, level, 1.0 - exp(-dt / (level > old.g ? 0.07 : 0.25))), loud, gain);
}

// the ear at u 0..1, even between its texels: x waveform, y spectrum
vec2 hear(float u) {
    float x = clamp(u, 0.0, 1.0) * (EARS - 1.0);
    float i = floor(x);
    return mix(IMG_NORM_PIXEL(ear, vec2((i + 0.5) / EARS, 0.5)), IMG_NORM_PIXEL(ear, vec2((i + 1.5) / EARS, 0.5)),
               x - i).rg;
}

// a closed ring of `folds` mirrored copies: turn 0..1 -> u, without a seam
float folded(float turn, float folds) { return abs(fract(turn * folds) * 2.0 - 1.0); }

mat3 turnX(float a) { float c = cos(a), s = sin(a); return mat3(1.0, 0.0, 0.0, 0.0, c, s, 0.0, -s, c); }
mat3 turnY(float a) { float c = cos(a), s = sin(a); return mat3(c, 0.0, -s, 0.0, 1.0, 0.0, s, 0.0, c); }
mat3 turnZ(float a) { float c = cos(a), s = sin(a); return mat3(c, s, 0.0, -s, c, 0.0, 0.0, 0.0, 1.0); }

// Distance from the origin in the ring's own plane: a circle, or for square > 0 a rounded square.
float shapeNorm(vec2 q, float square) {
    vec2 a = abs(q);
    float m = max(max(a.x, a.y), 1e-5);
    vec2 n = a / m;
    return mix(length(q), m * pow(pow(n.x, 10.0) + pow(n.y, 10.0), 0.1), square);
}

float segmentDistance(vec2 p, vec2 a, vec2 b) {
    vec2 ab = b - a;
    return length(p - a - ab * clamp(dot(p - a, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0));
}

void main() {
    if (PASSINDEX == 0) {
        gl_FragColor = listen(gl_FragCoord.x / EARS);
        return;
    }
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float shape = floor(Variant + 0.5);
    float size = mix(0.28, 0.43, ParamA);
    float fold = smoothstep(0.0, 0.95, Tension);
    float open = 1.0 - exp(-Drop * 3.0);
    float core = 0.075 + 0.008 * sin(Beat * TAU / 8.0);
    float square = shape > 0.5 && shape < 1.5 ? 1.0 : 0.0;
    float turn = Beat * TAU / 64.0;
    mat3 view = turnX(mix(0.15, 0.75, ParamB));
    if (shape > 1.5 && shape < 2.5) view = turnZ(-0.30 + 0.08 * sin(turn)) * turnX(1.22 + 0.45 * (ParamB - 0.5));

    float inBody = 1.0 - smoothstep(core - px, core + px, length(p));
    vec3 light = vec3(0.0);
    float bodyZ = sqrt(max(core * core - dot(p, p), 0.0));
    float flashed = mod(floor(Beat / 2.0), 4.0);
    int count = shape > 1.5 && shape < 2.5 ? 9 : shape > 2.5 ? 3 : 4;

    for (int i = 0; i < 9; i++) {
        if (i >= count) break;
        float n = float(i);
        mat3 m;
        float radius;
        float speed = 1.0;
        if (shape < 0.5) {
            m = turnY(turn * (1.0 + 0.5 * n) * (1.0 - fold) + n * 0.9 * (1.0 - fold))
                * turnX(mix(0.5 + 0.75 * n + 0.4 * sin(turn * 2.0 + n), 1.5708, fold));
            radius = size * (1.0 - 0.17 * n);
        } else if (shape < 1.5) {
            float k = (1.0 - fold);
            m = turnY((turn * 1.0 + n * 0.42 * sin(turn * 2.0)) * k)
                * turnX(sin(turn * 2.0 - n * 0.7) * 1.1 * k)
                * turnZ((n * 0.20 * sin(turn * 4.0) + 0.785 * (1.0 - step(0.5, mod(n, 2.0))) * 0.0) * k);
            radius = size * (0.92 - 0.17 * n);
        } else if (shape < 2.5) {
            m = turnX(0.0);
            radius = size * (0.62 + 0.125 * n) + 0.012 * sin(turn * 4.0 + n * 1.7);
            speed = 1.0 - 0.07 * n;
        } else {
            m = turnZ(n * TAU / 6.0 * 2.0 + turn * 0.5 * (1.0 - fold)) * turnX(mix(1.24, 1.5708, fold));
            radius = size * 1.08;
        }
        radius *= (1.0 + 0.05 * Bass) * (1.0 + open * (0.12 + 0.07 * n));
        // the waveform runs round each ring, its band of the spectrum says how far it swings
        float swing = 0.04 + 0.13 * IMG_NORM_PIXEL(ear, vec2(0.06 + 0.11 * n, 0.5)).g;
        float turned = n * 0.17;
        m = view * m;

        // ray straight into the screen meets the ring plane
        vec3 normal = m[2];
        float nz = abs(normal.z) < 0.06 ? (normal.z < 0.0 ? -0.06 : 0.06) : normal.z;
        float z = -dot(p, normal.xy) / nz;
        vec3 hit = vec3(p, z);
        vec2 local = vec2(dot(hit, m[0]), dot(hit, m[1]));
        float f = shapeNorm(local, square) - radius;
        float slope = max(length(vec2(dFdx(f), dFdy(f))), px);
        if (square < 0.5 && abs(f) < radius * swing + 0.05)
            f -= radius * swing * hear(folded(atan(local.y, local.x) / TAU + turned, 2.0)).x;
        // the projected ring never leaves its own circle, which cuts the streaks of a ring seen edge-on
        float d = max(abs(f) / slope * px, length(p) - radius * (1.0 + swing));
        if (square > 0.5) {
            vec2 a = (m * vec3(radius, radius, 0.0)).xy;
            vec2 b = (m * vec3(-radius, radius, 0.0)).xy;
            d = min(min(segmentDistance(p, a, b), segmentDistance(p, -a, -b)),
                    min(segmentDistance(p, a, -b), segmentDistance(p, -a, b)));
        }

        float front = smoothstep(-radius, radius, z);
        float hidden = 1.0 - inBody * step(z, bodyZ);
        float mine = shape > 1.5 && shape < 2.5 ? mod(n, 4.0) : n;
        float flash = Snare * (1.0 - step(0.5, abs(mine - flashed))) * (1.0 - smoothstep(0.3, 0.6, Tension));
        float width = max(0.0011 + 0.0016 * flash, 0.6 * px);
        float line = 1.0 - smoothstep(width - px, width + px, d);
        float glow = exp(-d / 0.008) * (0.10 + 0.55 * flash + 0.25 * Drop);
        float shade = (0.16 + 0.84 * front * front) * hidden;
        float amount = (line * (0.62 + 0.4 * flash + 0.3 * Drop) + glow) * shade;
        float accent = mod(n, 2.0);
        light += amount * vec3(1.0 - 0.9 * accent, 0.9 * accent + 0.05, flash * line * 0.8);

        // one travelling light on each ring, with a short tail
        float angle = TAU * fract(Beat * speed / (8.0 + 4.0 * mod(n, 3.0)) + n * 0.37);
        vec2 dir = vec2(cos(angle), sin(angle));
        float there = square > 0.5 ? 0.0 : swing * IMG_NORM_PIXEL(ear, vec2(folded(angle / TAU + turned, 2.0), 0.5)).r;
        vec2 at = dir * radius * (1.0 + there) / max(shapeNorm(dir, square), 1e-4);
        vec3 bead = m * vec3(at, 0.0);
        float r = length(p - bead.xy);
        float seen = 1.0 - (1.0 - smoothstep(core - px, core + px, length(bead.xy))) * step(bead.z, 0.0);
        float near = 0.5 + 0.5 * clamp(bead.z / radius, -1.0, 1.0);
        float dot_ = 1.0 - smoothstep(0.0035 + 0.004 * near - px, 0.0035 + 0.004 * near + px, r);
        float halo = exp(-r / (0.010 + 0.012 * Hat));
        vec2 q = p - bead.xy;
        float star = (exp(-abs(q.y) / 0.0014) * exp(-abs(q.x) / 0.028) + exp(-abs(q.x) / 0.0014) * exp(-abs(q.y) / 0.020))
            * Hat * step(0.5, mod(n + floor(Beat), 2.0));
        float behind = fract((angle - atan(local.y, local.x)) / TAU);
        float tail = exp(-behind * 14.0) * exp(-d / 0.0025) * hidden * (0.35 + 0.65 * near);
        light += (vec3(0.55, 0.25, 0.0) * halo + vec3(0.6, 0.0, 1.0) * dot_ + vec3(0.0, 0.0, 0.8) * star) * seen
            * (0.45 + 0.55 * near);
        light += vec3(0.7, 0.1, 0.3) * tail;
    }

    // the dark body: a thin lit edge from above and a soft glow around it
    float len = length(p);
    float edge = 1.0 - smoothstep(0.0012, 0.0012 + 1.5 * px, abs(len - core));
    float above = 0.5 + 0.5 * dot(p / max(len, 1e-4), vec2(-0.45, 0.89));
    float lit = 0.08 + 0.92 * above * above * above;
    light += edge * lit * vec3(0.35 + 0.65 * Kick, 0.0, 0.5 * Kick * above);
    light += exp(-max(len - core, 0.0) / (0.015 + 0.075 * Energy)) * (1.0 - inBody) * lit * vec3(0.20 + 0.45 * Kick, 0.04, 0.0);
    light += inBody * pow(max(len / core, 0.0), 8.0) * lit * vec3(0.25 * Kick, 0.0, 0.0);

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
