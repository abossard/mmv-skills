/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Terrain: the sound of the last twelve beats as a land. The front ridge is the live waveform, older ridges travel away into the dark, each hiding what is behind it. Variant: 0 one massif, 1 a canyon between two walls, 2 one broad sheet, 3 land and sky that mirror each other. ParamA distance between ridges, ParamB camera height. Wave: the shape of each crest. Spectrum: the height, bass in the middle. Beat: the land travels. Kick: the near ridges light. Snare: the crests turn accent. Hat: sparks on the crests. Bass: taller land. Energy: light on the slopes. Tension: the camera climbs. Drop: white crests.",
  "CATEGORIES": ["terrain"],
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
    // the spectrum is laid across the land here: bass in the middle, in the canyon bass on the walls
    float across = abs(2.0 * u - 1.0);
    float band = floor(Variant + 0.5) == 1.0 ? 1.0 - across : across;
    return vec4(IMG_NORM_PIXEL(ear, vec2(u, 0.5)).r, IMG_NORM_PIXEL(ear, vec2(band * 0.85 + 0.02, 0.5)).g,
                max(Energy, 0.8 * Kick), mod(slot, 512.0));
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

// where land stands, x across (-1..1)
float ground(float x, float kind) {
    if (kind < 0.5) return 0.10 + 0.90 * exp(-x * x / 0.13);
    if (kind < 1.5) return smoothstep(0.08, 0.62, abs(x)) * 0.95;
    if (kind < 2.5) return 1.0 - x * x * x * x;
    return 0.10 + 0.90 * exp(-x * x / 0.24);
}

// height of the ridge that was born k slots ago
float land(float x, float k, float where) {
    vec3 sound = back(x * 0.5 + 0.5, k);
    float loud = 0.35 + 0.65 * sound.z;
    return where * (loud * (0.10 * sound.y * sound.y + 0.16 * abs(sound.x) + 0.10 * sound.x + 0.012)
        + 0.004 * sin(x * 23.0 + k));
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
    float twin = step(2.5, kind);
    float y = mix(p.y, -abs(p.y), twin);
    float lift = smoothstep(0.0, 1.0, Tension);
    float horizon = mix(0.24, 0.035, twin);
    float camera = mix(0.52, 0.76, ParamB) * mix(1.0, 0.68, twin) + 0.12 * lift;
    float spacing = mix(0.042, 0.085, ParamA);
    float part = fract(Beat * RATE);
    float tall = 1.85 * (1.0 + 0.30 * Bass + 0.45 * lift * lift + 0.30 * Drop) * mix(1.0, 0.75, twin);
    float wide = 0.50 * aspect * 1.06;

    vec3 light = vec3(0.0);
    for (int i = 0; i < 48; i++) {
        float n = float(i) + part;                          // 0 is born at the front, then it moves away
        float z = 1.0 + n * spacing;
        float y0 = horizon - camera / z;
        float x = p.x * z / wide;
        if (abs(x) > 1.0) continue;
        float where = ground(x, kind);
        if (y > y0 + (where * 0.42 + 0.004) * tall / z) continue;   // higher than this ridge can be
        float young = mix(0.5, 1.0, smoothstep(0.0, 9.0, n));   // the front ridges are low: the land stays in view
        float h = land(x, float(i), where) * young * tall / z;
        float d = y - y0 - h;
        if (d > 0.012) continue;                            // above this ridge: look further back

        float e = 0.008;
        float slope = d < -0.014 ? 0.0 : (land(x + e, float(i), ground(x + e, kind)) * young * tall / z - h) / (e * wide / z);
        float dist = abs(d) / sqrt(1.0 + slope * slope);
        float far = n / 48.0;
        float width = max(0.0019 / sqrt(z), 0.55 * px);
        float ends = (1.0 - smoothstep(0.62, 1.0, abs(x))) * smoothstep(0.0, 1.0, n) * (1.0 - smoothstep(0.55, 0.95, far));
        float line = 1.0 - smoothstep(width - 0.7 * px, width + 0.7 * px, dist);
        float near_kick = Kick * exp(-n * 0.22);
        float level = (1.0 - 0.75 * far) * (1.0 + 0.9 * near_kick + 0.35 * Drop);
        line *= level * ends;
        float turned = clamp(smoothstep(0.05, 0.75, far) + Snare * smoothstep(0.02, 0.07, h) * 1.2, 0.0, 1.0);
        light.r = line * (1.0 - turned);
        light.g = line * turned * 1.05;
        light.b = line * (near_kick * 0.45 + Drop * 0.5 * smoothstep(0.03, 0.09, h));
        // the slope under the crest catches light from above: this makes the ridges one surface
        if (d < 0.0) {
            float slant = clamp(0.5 - 0.8 * slope, 0.0, 1.0);
            float body = exp(d * 55.0) * smoothstep(0.008, 0.07, h) * (0.05 + 0.22 * Energy) * (0.3 + slant) * ends * (1.0 - far);
            light.r += body * (1.0 - turned);
            light.g += body * turned;
        }
        float cell = floor(x * 46.0);
        float spark = step(0.86, hash(vec2(cell, floor(Beat * RATE) - float(i)))) * smoothstep(0.01, 0.05, h);
        float aside = (fract(x * 46.0) - 0.5) / 46.0 * wide / z;
        light.b += spark * Hat * ends * exp(-(aside * aside + d * d) / 0.000030);
        if (d < 0.0) break;                                 // inside this ridge: it hides the rest
    }

    light *= 1.0 - 0.8 * smoothstep(0.84, 1.0, Tension);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
