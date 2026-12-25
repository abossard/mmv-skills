/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Tunnel: a flight through lit portals, one portal passes each beat, into a small far mouth. Variant: 0 square gates, 1 arches, 2 hexagons, 3 triangles. ParamA portal face width, ParamB opening size. Beat: forward flight, surging on each beat. Kick: the nearest portal flares. Snare: accent bars light on the portal flanks. Hat: corner lamps spark. Bass: the openings widen. Energy: size of the far mouth. Tension: the corridor twists and leans. Drop: every portal lights with a white edge. Wave: bends the openings. Spectrum: each portal swings with its own band.",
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
    {}
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.

#define TAU 6.2831853
#define PORTALS 13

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

float hash(float n) { return fract(sin(n * 91.3458) * 47453.5453); }

float stroke(float d, float width, float aa) { return 1.0 - smoothstep(width - aa, width + aa, abs(d)); }

// distance to the opening of a portal of half size 1; negative inside the opening
float opening(vec2 q, float shape) {
    if (shape < 0.5) {
        vec2 d = abs(q) - vec2(1.0, 0.86);
        return max(d.x, d.y);
    }
    if (shape < 1.5) {
        if (q.y > 0.1) return length(q - vec2(0.0, 0.1)) - 0.78;
        return max(abs(q.x) - 0.78, -q.y - 0.9);
    }
    if (shape < 2.5) {
        vec2 a = abs(q);
        return max(a.y - 0.9, a.x * 0.866 + a.y * 0.5 - 0.9);
    }
    return max(abs(q.x) * 0.866 + q.y * 0.5 - 0.62, -q.y - 0.62);
}

void main() {
    if (PASSINDEX == 0) {
        gl_FragColor = listen(gl_FragCoord.x / EARS);
        return;
    }
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    float shape = floor(Variant + 0.5);
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);

    float travel = Beat + 0.11 * sin(Beat * TAU);
    float first = floor(travel);
    float base = mix(0.55, 0.95, ParamB) * (1.0 + 0.10 * Bass);
    float face = mix(0.05, 0.30, ParamA);
    vec2 drift = vec2(sin(Beat * TAU / 64.0), 0.6 * sin(Beat * TAU / 48.0)) * 0.10;
    float lift = smoothstep(0.0, 1.0, Tension);

    vec3 light = vec3(0.0);
    float through = 1.0;                                       // light that nearer faces let pass
    for (int i = 0; i < PORTALS; i++) {
        float id = first + 1.0 + float(i);
        float z = id - travel;                                  // 0 = at the camera
        float depth = z * 0.85 + 0.12;
        float size = base / depth;
        vec2 centre = drift * (1.0 - 1.0 / (1.0 + z * 0.45));
        float turn = lift * 0.16 * (z - 2.0) + 0.05 * sin(id * 0.35 + Beat * TAU / 32.0);
        float c = cos(turn), s = sin(turn);
        vec2 q = mat2(c, -s, s, c) * (p - centre) / size;
        float d = opening(q, shape) * size;                     // screen distance to the inner edge
        // the waveform bends each opening, as far as the band of this portal is loud
        float wide = face * size * 0.62;
        float reach = size * (0.04 + 0.14 * IMG_NORM_PIXEL(ear, vec2(0.08 + 0.15 * mod(id, 6.0), 0.5)).g);
        if (abs(d - wide * 0.5) < wide * 0.5 + reach + 0.04)        // the bend is read only near the opening
            d -= reach * IMG_NORM_PIXEL(ear, vec2(abs(atan(q.x, q.y)) / 3.14159, 0.5)).r;

        float fog = exp(-z * 0.27);
        float near = smoothstep(0.02, 0.55, z);                 // fade while it passes the camera
        float aa = px * 1.2;

        float edge = stroke(d, max(px * 0.9, 0.0028 / depth), aa);
        float band = smoothstep(-aa, aa, d) * (1.0 - smoothstep(wide - aa, wide + aa, d));
        float slope = band * exp(-max(d, 0.0) / max(wide * 0.45, 1e-4));
        float below = 0.30 + 0.70 * smoothstep(0.9, -0.9, q.y);        // the face is lit from the floor side
        float slab = band * below * (1.0 - 0.6 * clamp(d / max(wide, 1e-4), 0.0, 1.0));
        float back = stroke(d - wide, px * 0.8, aa);
        float halo = exp(-abs(d) / (0.010 + 0.020 / depth));

        float hit = exp(-pow((z - 1.5) / 0.65, 2.0));          // the nearest whole portal
        float alt = mod(id, 4.0);
        float level = 0.22 + 0.08 * hit + 1.0 * Kick * hit + 0.7 * Drop;

        float main_light = edge * level * 1.6 + slope * below * level * 0.60 + halo * Kick * hit * 0.35;
        float accent = back * 0.20 + slab * (alt < 0.5 ? 0.17 : 0.03);
        float white = edge * (Kick * hit * 0.55 + Drop * 0.8);

        // flank bars on the sides of the face
        float flank = band * (1.0 - smoothstep(0.30, 0.34, abs(q.y + 0.05))) * step(0.0, abs(q.x) - 0.3);
        flank *= stroke(d - wide * 0.5, wide * 0.16, aa);
        accent += flank * (0.05 + 0.95 * Snare) * step(shape, 2.5);
        accent += stroke(d - wide * 0.5, max(px, wide * 0.07), aa) * Snare * step(2.5, shape) * 0.8;

        // corner lamps
        vec2 lamp = shape < 0.5 ? vec2(1.0, 0.86) : shape < 1.5 ? vec2(0.78, -0.9) : shape < 2.5 ? vec2(1.04, 0.0) : vec2(1.07, -0.62);
        vec2 corner = vec2(abs(q.x), shape < 0.5 ? abs(q.y) : q.y) - lamp;
        float spot = exp(-dot(corner, corner) * size * size / (0.00016 + 0.0009 / (depth * depth + 1.0)));
        float spark = step(0.45, hash(mod(id, 289.0) * 3.1 + mod(floor(Beat * 2.0), 289.0) + step(0.0, q.x) * 7.0));
        white += spot * Hat * spark * 1.4;

        light += vec3(main_light, accent, white) * fog * near * through;
        through *= 1.0 - band * 0.72 * near;
    }

    // the far mouth
    float mouth = 0.018 + 0.040 * Energy;
    float r = length(p - drift * 0.85);
    light.g += (exp(-r / mouth) * 0.70 + exp(-r * 7.0) * 0.05) * through;
    light.b += exp(-r * r / (mouth * mouth * 0.15)) * (0.35 + 0.5 * Drop) * through;

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
