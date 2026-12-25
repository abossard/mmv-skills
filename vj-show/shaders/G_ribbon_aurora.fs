/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Ribbon: curtains of light whose lower hem is the waveform; rays rise from it into the dark. The near curtain is now, the ones behind are one and two beats old. Variant: 0 three curtains in depth, 1 one great curtain, 2 a curtain over dark water, 3 a crown of light round a dark middle. ParamA ray height, ParamB ray fineness. Wave: the hem. Spectrum: the height of the rays along the curtain. Beat: the folds drift. Kick: the hem flares. Snare: white streaks run up the rays. Hat: stars. Bass: the folds deepen. Energy: brightness of the rays. Tension: the curtain rises and draws thin. Drop: the rays shoot to the top.",
  "CATEGORIES": ["ribbon"],
  "CREDIT": "mmv-skills",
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
    {"TARGET": "past", "WIDTH": "128", "HEIGHT": "64", "PERSISTENT": true, "FLOAT": true},
    {}
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.

#define TAU 6.2831853
#define SLOTS 64.0
#define RATE 8.0

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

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

// past: one row for each slot of time, RATE slots a beat: r waveform, g spectrum, b loudness, a the slot it holds.
// The row of the running slot follows the ear; then it is frozen.
vec4 remember() {
    float slot = floor(Beat * RATE);
    float row = floor(gl_FragCoord.y);
    float u = gl_FragCoord.x / EARS;
    if (abs(row - mod(slot, SLOTS)) > 0.5) return IMG_NORM_PIXEL(past, vec2(u, (row + 0.5) / SLOTS));
    return vec4(IMG_NORM_PIXEL(ear, vec2(u, 0.5)).rg, max(Energy, 0.8 * Kick), mod(slot, 512.0));
}

// the sound k slots ago at u 0..1: waveform, spectrum, loudness; 0 when that slot was never heard
vec3 back(float u, float k) {
    float slot = floor(Beat * RATE) - k;
    float x = clamp(u, 0.0, 1.0) * (EARS - 1.0);
    float i = floor(x);
    float v = (mod(slot, SLOTS) + 0.5) / SLOTS;
    vec4 a = IMG_NORM_PIXEL(past, vec2((i + 0.5) / EARS, v));
    vec4 b = IMG_NORM_PIXEL(past, vec2((i + 1.5) / EARS, v));
    return mix(a.rgb, b.rgb, x - i) * step(abs(a.a - mod(slot, 512.0)), 0.5);
}

float smooth_noise(float x, float seed) {
    float i = floor(x), f = fract(x);
    return mix(hash(vec2(i, seed)), hash(vec2(i + 1.0, seed)), f * f * (3.0 - 2.0 * f));
}

// one curtain at s along its hem (0..1 across), `above` the height over its resting line
vec3 curtain(float s, float above, float ago, float seed, float px, float grow) {
    float fold = sin(s * 7.0 + seed * 3.0 + Beat * TAU / 16.0) + 0.5 * sin(s * 17.0 - Beat * TAU / 24.0 + seed);
    float along = s + (0.022 + 0.020 * Bass) * fold;
    vec3 near = back(clamp(along, 0.0, 1.0), ago);
    float wide = 0.6 * back(clamp(along - 0.04, 0.0, 1.0), ago).y + 0.8 * near.y + 0.6 * back(along + 0.04, ago).y;
    float hem = grow * (0.085 * near.x + 0.020 * fold * (0.4 + 0.6 * Bass));
    float over = above - hem;
    if (over < -0.08) return vec3(0.0);
    // where the cloth turns toward the eye its light adds up
    float dense = 0.55 + 0.45 * cos(s * 7.0 + seed * 3.0 + Beat * TAU / 16.0);
    float fine = mix(38.0, 90.0, ParamB);
    // the rays lean and bend as they rise, so they hang like cloth and never stand like bars
    float lean = along + max(over, 0.0) * (0.10 * sin(s * 4.0 + Beat * TAU / 32.0 + seed) + 0.04 * fold);
    float ray = 0.62 * smooth_noise(lean * fine + seed * 7.0, seed) + 0.38 * smooth_noise(lean * fine * 2.3, seed + 4.0);
    ray = 0.25 + 1.15 * ray * ray;
    float height = grow * mix(0.08, 0.20, ParamA) * (0.35 + 0.8 * wide) * (1.0 + 0.8 * Drop) * (0.5 + ray * 0.6)
        * (1.0 + 0.5 * Tension);
    height /= 1.0 + 2.5 * height;
    float body = smoothstep(-px * 2.0, px * 2.0 + 0.004, over) * exp(-max(over, 0.0) / height);
    float shine = (0.50 + 0.30 * Energy) * dense * ray * body;
    // the hem is a soft band of light, not a trace
    float line = exp(-over * over / max(0.000045, 4.0 * px * px)) * (0.45 + 0.55 * dense) * (0.6 + 0.4 * ray);
    float under = exp(min(over, 0.0) * 55.0) * (1.0 - smoothstep(-px, px, over)) * 0.20;
    float high = smoothstep(0.1, 1.3, over / height);
    float streak = Snare * body * high * smoothstep(0.72, 0.95, smooth_noise(lean * 60.0, floor(Beat) + seed));
    float flare = line * (0.38 + 0.75 * Kick);
    return vec3(shine * (1.0 - high) + flare + under, shine * high * 1.5,
                line * (0.65 * Kick + 0.4 * Drop) + streak * 0.7);
}

void main() {
    if (PASSINDEX == 0) {
        gl_FragColor = listen(gl_FragCoord.x / EARS);
        return;
    }
    if (PASSINDEX == 1) {
        gl_FragColor = remember();
        return;
    }
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float kind = floor(Variant + 0.5);
    float rise = 0.08 * smoothstep(0.0, 1.0, Tension);
    float sway = 0.03 * sin(Beat * TAU / 32.0);
    float across = p.x / (aspect * 0.96) + 0.5;
    float ends = smoothstep(0.0, 0.18, across) * (1.0 - smoothstep(0.82, 1.0, across));
    vec3 light = vec3(0.0);

    if (kind < 0.5) {
        light += curtain(across + sway, p.y + 0.24 - rise, 0.0, 1.0, px, 1.0) * ends;
        light += curtain(across * 1.3 - 0.12 - sway, p.y + 0.02 - 0.08 * (across - 0.5) - rise, 8.0, 2.0, px, 0.8) * ends * 0.55;
        light += curtain(across * 1.7 - 0.38 + sway, p.y - 0.19 + 0.10 * (across - 0.5) - rise, 16.0, 3.0, px, 0.6) * ends * 0.30;
    } else if (kind < 1.5) {
        float slant = 0.20 * (across - 0.5) * sin(Beat * TAU / 64.0);
        light += curtain(across + sway, p.y + 0.20 - slant - rise, 0.0, 5.0, px, 1.8) * ends;
    } else if (kind < 2.5) {
        float water = -0.16;
        float mirrored = step(p.y, water);
        float depth = max(water - p.y, 0.0);
        float ripple = mirrored * sin(depth * 190.0 / (0.6 + depth * 5.0) - Beat * TAU / 4.0 + p.x * 9.0);
        float y = mix(p.y, 2.0 * water - p.y, mirrored);
        float s = across + sway + ripple * 0.006;
        light += curtain(s, y - 0.02 - rise, 0.0, 6.0, px, 1.15) * ends * (1.0 - mirrored * (0.62 + 0.30 * ripple));
    } else {
        float radius = length(p);
        float turn = atan(p.x, -p.y) / TAU;
        float s = folded(turn + sway * 0.6, 1.0);
        light += curtain(s, radius - 0.20 - rise * 0.5, 0.0, 7.0, px / max(radius * 3.0, 0.3), 0.85);
        light += curtain(folded(turn - 0.25 - sway, 2.0), radius - 0.115, 8.0, 8.0, px, 0.45) * 0.35;
    }

    vec2 cell = p * 26.0;
    float seed = hash(floor(cell));
    vec2 spot = fract(cell) - 0.5 - 0.6 * (vec2(fract(seed * 31.0), fract(seed * 57.0)) - 0.5);
    light.b += step(0.93, seed) * exp(-dot(spot, spot) * 110.0) * (0.05 + Hat * step(0.5, fract(seed * 9.0 + floor(Beat * 2.0) * 0.37)));

    light *= 1.0 - 0.8 * smoothstep(0.84, 1.0, Tension);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
