/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Tunnel: a throat of rings that the sound makes. Each ring leaves the viewer with the shape of the waveform at its birth and travels into the dark; ribs join them to one surface. Variant: 0 two mirrored halves, 1 three lobes, 2 a flower of seven, 3 a square shaft. ParamA ring size, ParamB number of ribs. Wave: the shape of each ring. Spectrum: how far it swells. Beat: the rings travel and the throat rolls. Kick: the near rings light. Snare: the ribs flare. Hat: points spark on the rings. Bass: the throat widens. Energy: light on the walls. Tension: the throat twists. Drop: the walls burn.",
  "CATEGORIES": ["tunnel"],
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
#define RATE 4.0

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

// radius of the ring born k slots ago at an angle (turns), as a factor on its plain radius
float swell(float turn, float k, float folds) {
    vec3 sound = back(folded(turn, folds) * min(0.9, 2.0 / folds) + 0.05, k);
    return 1.0 + (0.27 * sound.x + 0.30 * sound.y * sound.y) * (0.45 + 0.55 * sound.z);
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
    float folds = kind < 0.5 ? 1.0 : kind < 1.5 ? 3.0 : kind < 2.5 ? 7.0 : 2.0;
    vec2 drift = vec2(sin(Beat * TAU / 64.0), 0.7 * sin(Beat * TAU / 48.0)) * 0.13;
    float base = mix(0.20, 0.31, ParamA) * (1.0 + 0.10 * Bass + 0.08 * Drop);
    float part = fract(Beat * RATE);
    float twist = smoothstep(0.0, 1.0, Tension) * 0.012 + 0.0016 * sin(Beat * TAU / 32.0);
    float ribs = floor(mix(12.0, 36.0, ParamB) + 0.5);

    vec3 light = vec3(0.0);
    float inner = -1.0;                                     // radius of the ring before, for the wall between
    for (int i = 0; i < 28; i++) {
        float n = float(i) + part;
        float z = 0.55 + n * 0.23;
        float far = n / 28.0;
        // farther rings stand nearer to the far end of the bent throat
        vec2 q = p - drift * (1.0 - 0.55 / z);
        float r = length(q);
        if (kind > 2.5) r = pow(pow(abs(q.x), 6.0) + pow(abs(q.y), 6.0), 1.0 / 6.0);
        float plain = base / z;
        if (r > plain * 1.75 + 0.02 || r < plain * 0.55 - 0.02) {
            inner = -1.0;
            continue;
        }
        float turn = atan(q.x, q.y) / TAU + twist * n;
        float radius = plain * swell(turn, float(i), folds);
        float fog = smoothstep(0.0, 1.0, n) * pow(1.0 - far, 2.2);
        float d = abs(r - radius);
        float width = max(0.0017 / z, 0.55 * px);
        float line = 1.0 - smoothstep(width - 0.7 * px, width + 0.7 * px, d);
        float glow = exp(-d / (0.003 + 0.005 / z)) * (0.03 + 0.09 * Energy);
        float hit = Kick * exp(-n * 0.16);
        float level = fog * (0.50 + 0.85 * hit + 0.35 * Drop);
        float tone = smoothstep(0.15, 0.75, far);
        light.r += (line + glow) * level * (1.0 - tone);
        light.g += (line + glow) * level * tone * 1.1;
        light.b += line * fog * (hit * 0.5 + Drop * 0.45);

        if (inner >= 0.0) {
            // the wall between this ring and the one before: ribs, and a shade that shows its slope
            float low = min(inner, radius), high = max(inner, radius);
            float wall = smoothstep(low - px, low + px, r) * (1.0 - smoothstep(high - px, high + px, r));
            float slant = clamp((inner - radius) / plain * 2.5, 0.0, 1.0);
            float spoke = abs(fract(turn * ribs) - 0.5) * TAU * r / ribs;
            float rib = 1.0 - smoothstep(px * 0.3, px * 1.5, spoke);
            light.g += wall * rib * fog * (0.20 + 0.70 * Snare);
            light.r += wall * fog * slant * (0.02 + 0.05 * Energy + 0.03 * Drop);
        }
        inner = radius;

        float cell = turn * 40.0;
        float spark = step(0.90, hash(vec2(mod(floor(cell), 40.0), floor(Beat * RATE) - float(i))));
        float aside = (fract(cell) - 0.5) * TAU * r / 40.0;
        light.b += spark * Hat * fog * exp(-(aside * aside + d * d) / 0.000025);
    }

    // the far end
    float end = length(p - drift);
    light.g += exp(-end / (0.012 + 0.025 * Energy)) * 0.55;
    light.b += exp(-end * end / 0.00008) * (0.35 + 0.4 * Drop);

    light *= 1.0 - 0.8 * smoothstep(0.84, 1.0, Tension);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
