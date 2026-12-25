/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Optic: a black pool that the sound falls into. Rings leave their source with the shape of the waveform of that moment, and two low lamps glance off the slopes. Variant: 0 one source, 1 two sources that interfere, 2 three sources, 3 one source seen from above. ParamA ring spacing, ParamB lamp height. Wave: bends each ring. Spectrum: fine ripples on the rings. Beat: the rings travel. Kick: the sources glow and the new ring is steep. Snare: white glints flare. Hat: drops. Bass: deeper waves. Energy: brighter lamps. Tension: the rings draw tight. Drop: one great ring.",
  "CATEGORIES": ["optic"],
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
    vec2 sound = vec2(0.0);                                  // without the finest ripples: they glittered like grain
    for (int i = -4; i <= 4; i++) sound += (5.0 - abs(float(i))) * IMG_NORM_PIXEL(ear, vec2(u + float(i) / EARS, 0.5)).rg;
    return vec4(sound / 25.0, max(Energy, 0.8 * Kick), mod(slot, 512.0));
}

// the sound k slots ago at u 0..1: waveform, spectrum, loudness; 0 when that slot was never heard
vec3 back(float u, float k) {
    float slot = floor(Beat * RATE) - k;
    float x = clamp(u, 0.0, 1.0) * (EARS - 1.0);
    float i = floor(x);
    float v = (mod(slot, SLOTS) + 0.5) / SLOTS;
    vec4 a = IMG_NORM_PIXEL(past, vec2((i + 0.5) / EARS, v));
    vec4 b = IMG_NORM_PIXEL(past, vec2((i + 1.5) / EARS, v));
    return mix(a.rgb, b.rgb, smoothstep(0.0, 1.0, x - i)) * step(abs(a.a - mod(slot, 512.0)), 0.5);
}

// height of the water at w from one source: the sound of the moment when this ring left it
float ring(vec2 w, float phase) {
    float r = length(w);
    float age = r * 30.0;                                    // slots ago
    float k = min(floor(age), 62.0);
    float part = smoothstep(0.0, 1.0, age - k);
    float turn = atan(w.y, w.x) / TAU;
    float u = 0.5 + 0.4 * cos(TAU * 3.0 * (turn + 0.13 * phase));       // three smooth lobes, no seam
    vec3 sound = mix(back(u, k), back(u, k + 1.0), part);
    sound.xy *= smoothstep(0.04, 0.45, r);                   // the lobes would crowd into grain at the source
    float count = mix(10.0, 6.0, ParamA) * (1.0 + 0.5 * Tension);
    float wave = sin(TAU * (r * count - Beat * 1.0 + phase) + 3.4 * sound.x);
    float depth = (0.20 + 0.80 * sound.z) * exp(-r * 1.1) * smoothstep(0.02, 0.12, r);
    return (wave * (0.75 + 0.35 * sound.y) + 0.55 * sound.x) * depth;
}

float water(vec2 w, float kind) {
    float h;
    if (kind < 0.5 || kind > 2.5) {
        h = ring(w, 0.0);
    } else if (kind < 1.5) {
        h = 0.7 * (ring(w - vec2(0.42, 0.0), 0.0) + ring(w + vec2(0.42, 0.0), 0.37));
    } else {
        h = 0.58 * (ring(w - vec2(0.0, 0.40), 0.0) + ring(w - vec2(0.46, -0.24), 0.33) + ring(w - vec2(-0.46, -0.24), 0.66));
    }
    float great = (length(w) - 1.6 * (1.0 - Drop)) / 0.09;
    return h + 1.3 * exp(-great * great) * Drop;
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
    float above = step(2.5, kind);
    float horizon = 0.27;
    vec2 w;
    float pixel;                                             // size of one pixel on the water
    vec3 eye;
    if (above < 0.5) {
        if (p.y > horizon - 0.012) {
            float glow = 0.6 * exp(-(p.y - horizon) * (p.y - horizon) * 1200.0) * exp(-p.x * p.x * 5.0)
                * smoothstep(horizon - 0.012, horizon + 0.012, p.y);   // no hard edge over the water
            gl_FragColor = vec4(glow * (0.10 + 0.20 * Kick), glow * 0.14, 0.0, 1.0);
            return;
        }
        float down = horizon - p.y;
        float far = 0.62 / down;
        w = vec2(p.x * far * 1.05, far - 1.75);
        pixel = px * far / down;
        eye = normalize(vec3(-p.x * 1.05, -1.0, down));
    } else {
        w = p * 2.3;
        pixel = px * 2.3;
        eye = normalize(vec3(-p * 0.6, 1.0));
    }
    float e = 0.012;
    float h = water(w, kind);
    float deep = (0.030 + 0.022 * Bass + 0.012 * Kick * exp(-dot(w, w) * 6.0));
    float calm = 1.0 - smoothstep(0.010, 0.045, pixel);        // no detail finer than the pixels far away
    vec3 n = normalize(vec3(-(water(w + vec2(e, 0.0), kind) - h) / e * deep * calm,
                            -(water(w + vec2(0.0, e), kind) - h) / e * deep * calm, 1.0));

    // two low lamps far behind the pool and one high and white
    float low = mix(0.20, 0.55, ParamB) + 0.55 * above;
    vec3 mirror = reflect(-eye, n);
    vec3 first = normalize(vec3(-0.75 + 0.15 * sin(Beat * TAU / 32.0), 1.0, low));
    vec3 second = normalize(vec3(0.80, 0.55 + 0.15 * cos(Beat * TAU / 48.0), low + 0.1));
    float a = max(dot(mirror, first), 0.0);
    float b = max(dot(mirror, second), 0.0);
    float lamp = 0.55 + 0.45 * Energy + 0.3 * Drop;
    float steep = smoothstep(0.015, 0.16, length(n.xy));       // flat water mirrors only the dark
    vec3 light = vec3(0.0);
    float gloss = mix(22.0, 7.0, above);                    // seen from above, broad glints: no grain
    light.r = (pow(a, gloss) * 0.85 + pow(a, 3.0) * 0.045) * steep * lamp;
    light.g = (pow(b, gloss) * 0.85 + pow(b, 3.0) * 0.045) * steep * lamp;
    light.b = (pow(a, 70.0) + pow(b, 70.0)) * steep * calm * (0.18 + 0.8 * Snare) * (1.0 - 0.85 * above);
    float crest = smoothstep(0.45, 1.05, h) * calm;
    light.r += crest * 0.16;

    float dist = length(w);
    float fade = above < 0.5 ? (1.0 - smoothstep(1.0, 2.9, dist)) : (1.0 - smoothstep(0.55, 1.15, dist));
    light *= fade;
    light.r += exp(-dist * dist * 90.0) * (0.15 + 0.75 * Kick) * step(kind, 0.5);
    vec2 cell = w * 9.0;
    float seed = hash(floor(cell) + floor(Beat * 2.0) * 1.7);
    float spot = length(fract(cell) - 0.5);
    float drop = 1.0 - smoothstep(0.03, 0.03 + 1.5 * pixel * 9.0, abs(spot - 0.20 * (1.0 - Hat) - 0.05));
    light.b += drop * step(0.965, seed) * Hat * fade * calm;

    light *= 1.0 - 0.8 * smoothstep(0.84, 1.0, Tension);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
