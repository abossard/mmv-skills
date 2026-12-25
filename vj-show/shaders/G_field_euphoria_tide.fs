/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field: giant folds of satin lit by two coloured lamps, rolling outward like a long breath out. Variant: 0 diagonal silk, 1 tide from below, 2 slow whirlpool, 3 poured marble. ParamA number of folds, ParamB fine threads on the cloth. Beat: the folds roll, the lamps circle. Kick: a swell runs out through the cloth. Snare: the hairs of light on the crests flare. Hat: glints on the crests. Bass: the folds bend more. Energy: sheen. Tension: the cloth is drawn tight to the middle. Drop: it lets go, one great wave. Wave: runs across the folds. Spectrum: swells the cloth, bass below, treble above.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["field"],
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
    {"TARGET": "soft", "WIDTH": "256", "HEIGHT": "1", "FLOAT": true, "PERSISTENT": true},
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

// the ear through a cubic B-spline over 14 knots: a surface made from it has no creases. Drawn once into
// `soft`, which follows in a quarter of a second: faster folds flash, and S_Safety then shows its cells.
vec2 rounded(float u) {
    float x = clamp(u, 0.0, 1.0) * 14.0;
    float i = floor(x);
    float t = x - i;
    float s = 1.0 - t;
    return (s * s * s * hear((i - 1.0) / 14.0) + (3.0 * t * t * t - 6.0 * t * t + 4.0) * hear(i / 14.0)
        + (-3.0 * t * t * t + 3.0 * t * t + 3.0 * t + 1.0) * hear((i + 1.0) / 14.0)
        + t * t * t * hear((i + 2.0) / 14.0)) / 6.0;
}

vec2 soft_hear(float u) { return IMG_NORM_PIXEL(soft, vec2((clamp(u, 0.0, 1.0) * 255.0 + 0.5) / 256.0, 0.5)).rg; }

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(float x) {
    float i = floor(x);
    return mix(hash(vec2(i, 3.0)), hash(vec2(i + 1.0, 3.0)), smoothstep(0.0, 1.0, x - i));
}

// The height of the cloth (x) and the phase across its main folds (y): long waves through a bent plane.
vec2 cloth(vec2 p, float variant, float t) {
    float close = smoothstep(0.0, 1.0, Tension);
    float len = length(p);
    p *= 1.0 + close * 0.55 * exp(-len * 1.6) - 0.10 * Drop;
    vec2 q = p;
    if (variant > 0.5 && variant < 1.5) {
        vec2 from = p - vec2(0.0, -0.95);
        q = vec2(atan(from.x, from.y) * 1.15, length(from) * 1.5 - t * 0.9);
    } else if (variant > 1.5 && variant < 2.5) {
        float swirl = 2.6 * exp(-len * 1.3) + t * 0.12 + close;
        q = mat2(cos(swirl), sin(swirl), -sin(swirl), cos(swirl)) * p * 1.15;
    } else {
        q = mat2(0.80, 0.60, -0.60, 0.80) * p;
    }
    float bend = (variant > 2.5 ? 1.6 : 1.0) * (0.94 + 0.10 * Bass);
    q += bend * 0.30 * vec2(sin(q.y * 2.1 + t * 0.7), sin(q.x * 1.6 - t * 0.5));
    q += bend * 0.14 * vec2(sin(q.y * 4.3 - t * 0.6 + 2.0), sin(q.x * 3.7 + t * 0.8));
    float f = mix(3.3, 5.6, ParamA);
    float wave = soft_hear(0.5 + 0.42 * sin(q.x * 1.3)).x;
    float phase = (q.y * 0.80 + 0.14 * sin(q.x * 1.3 + t)) * f - t + 0.9 * wave;     // the waveform bends the folds
    float a = 1.0 - sqrt(pow(sin(phase), 2.0) + 0.012);              // narrow crests, broad hollows
    float b = sin((q.y * 1.7 + q.x * 0.65) * f * 0.8 + t * 1.3 + 1.6 * sin(q.x * 1.1));
    float c = sin((q.x * 1.15 - q.y * 0.4) * f * 0.55 - t * 0.6);
    float h = 0.62 * a + 0.20 * b * (0.5 + 0.5 * c) + 0.22 * c;
    // the swell of each kick and the one great wave after a drop roll up from below the screen
    float from = length((p - vec2(0.0, -1.0)) * vec2(0.8, 1.0));
    float ring = (from - 0.25 - 1.6 * sqrt(fract(Beat))) / 0.16;           // below the screen when the beat starts
    float great = (from - 0.5 - 2.0 * (1.0 - Drop)) / 0.28;
    h += 0.09 * exp(-ring * ring) * sqrt(sqrt(Kick)) + 0.50 * exp(-great * great) * Drop;
    // the waveform also lifts the cloth, and each band of the spectrum swells the cloth at its own distance
    h += 0.24 * wave + 0.11 * soft_hear(from * 0.45).y;
    return vec2(h, phase);
}

void main() {
    if (PASSINDEX == 0) {
        gl_FragColor = listen(gl_FragCoord.x / EARS);
        return;
    }
    if (PASSINDEX == 1) {
        vec2 before = IMG_NORM_PIXEL(soft, vec2(gl_FragCoord.x / 256.0, 0.5)).rg;
        gl_FragColor = vec4(mix(before, rounded(floor(gl_FragCoord.x) / 255.0), 1.0 - exp(-clamp(TIMEDELTA, 0.008, 0.1) / 0.25)), 0.0, 1.0);
        return;
    }
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    float variant = floor(Variant + 0.5);
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float t = (Beat + 0.10 * sin(Beat * TAU)) * TAU / 24.0;
    float depth = 0.23 + 0.05 * Drop;

    float e = 0.004;
    vec2 here = cloth(p, variant, t);
    float h = here.x;
    vec2 slope = vec2(cloth(p + vec2(e, 0.0), variant, t).x - h, cloth(p + vec2(0.0, e), variant, t).x - h) / e;
    vec3 n = normalize(vec3(-slope * depth, 1.0));

    // two lamps from opposite sides, and a white one above
    float swing = Beat * TAU / 48.0;
    vec3 first = normalize(vec3(cos(swing), sin(swing), 0.55));
    vec3 second = normalize(vec3(-cos(swing + 0.5), -sin(swing + 0.5), 0.55));
    float a = max(dot(n, first), 0.0);
    float b = max(dot(n, second), 0.0);
    float valley = smoothstep(-0.55, 0.60, h);
    float ao = 0.22 + 0.78 * valley;

    vec3 halfway = normalize(first + vec3(0.0, 0.0, 1.0));
    vec3 other = normalize(second + vec3(0.0, 0.0, 1.0));
    float gloss = pow(max(dot(n, halfway), 0.0), 28.0);
    float gloss2 = pow(max(dot(n, other), 0.0), 28.0);

    // a fold between a lamp and the cloth shades it: this is what gives the folds their depth
    float over = cloth(p + first.xy * 0.09, variant, t).x - h;
    float over2 = cloth(p + second.xy * 0.09, variant, t).x - h;

    // brushed silk: uneven threads that run along the folds, and one hair of light on every crest
    float phase = here.y;
    float fine = 1.0 - smoothstep(0.25, 0.8, fwidth(phase) * 22.0);
    float grain = noise(phase * 9.0 + p.x * 0.7) - 0.5 + fine * (noise(phase * 23.0 - p.x * 1.3) - 0.5);
    float crest = 1.0 - smoothstep(0.0, max(fwidth(phase) * 1.6, 0.012), abs(sin(phase)));

    vec3 light = vec3(0.0);
    light.r = pow(a, 3.0) * 0.48 * ao * (1.0 - 0.65 * smoothstep(0.02, 0.35, over)) + gloss * 0.20 + 0.02;
    light.g = pow(b, 3.0) * 0.48 * ao * (1.0 - 0.65 * smoothstep(0.02, 0.35, over2)) + gloss2 * 0.20 + 0.02;
    light.rg *= 1.0 + (0.22 + 0.66 * ParamB) * grain;
    light.rg += crest * valley * (0.05 + 0.13 * ParamB + 0.10 * Snare) * vec2(0.3 + a, 0.3 + b);
    light.b = pow(gloss, 3.0) * (0.16 + 0.22 * Energy) + pow(gloss2, 3.0) * 0.10 + crest * valley * (gloss * 0.45 + 0.10 * Snare);

    vec2 cell = (p + n.xy * 0.05) * 34.0;
    float seed = hash(floor(cell));
    vec2 spot = fract(cell) - 0.5 - 0.6 * (vec2(fract(seed * 31.0), fract(seed * 57.0)) - 0.5);
    float glint = exp(-dot(spot, spot) / (0.004 + 0.018 * fract(seed * 13.0)));
    light.b += glint * step(0.93, fract(seed * 7.0 + floor(Beat * 2.0 + 0.5) * 0.37)) * smoothstep(0.35, 0.75, h) * Hat * 0.7;

    gl_FragColor = vec4(clamp(light * (1.0 - 0.20 * Drop), 0.0, 1.0), 1.0);
}
