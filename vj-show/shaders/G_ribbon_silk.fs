/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Ribbon: silk of fine threads that twists in depth; front face main light, back face accent. Variant: 0 one broad sheet, 1 braid of two, 2 closed ring, 3 three hanging strips. ParamA ribbon width, ParamB twist rate. Beat: the twist and the wave travel. Kick: a light packet runs from the centre to both ends. Snare: the edge threads flare. Hat: beads on single threads. Bass: wave depth. Energy: far echo sheet. Tension: more twists, narrower, near dark before the drop. Drop: the sheet unfurls wide. Wave: folds and twists the silk. Spectrum: swells its width, low in the left.",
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
    {}
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.

#define TAU 6.2831853
#define THREADS 22.0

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

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float stroke(float d, float width, float aa) { return 1.0 - smoothstep(width - aa, width + aa, abs(d)); }

// s runs along the ribbon; returns centre offset, signed half width (sign = the face we see) and twist angle
vec3 ribbon(float s, float k, float kind, float lag) {
    float t = Beat * TAU / 32.0 - lag;
    float wide = (0.085 + 0.15 * ParamA) * (1.0 + 0.75 * Drop) * (1.0 - 0.3 * Tension);
    float rate = 1.5 + 2.6 * ParamB + 4.0 * Tension;
    float swing = 0.05 + 0.13 * Bass;
    float centre = swing * (sin(s * 2.2 + t * 2.0) * 0.7 + 0.45 * sin(s * 4.1 - t * 3.0 + 1.3));
    float twist = s * rate - t * 2.0;
    if (kind > 0.5 && kind < 1.5) {
        centre = (0.11 + 0.12 * Bass) * sin(s * 2.7 + t * 2.0 + k * TAU * 0.5) + 0.03 * sin(s * 5.0 - t);
        twist = s * rate * 1.2 - t * 2.0 + k * 1.9;
        wide *= 0.62;
    } else if (kind > 1.5 && kind < 2.5) {
        centre = swing * 0.55 * sin(3.0 * s + t * 2.0) + 0.25 * swing * sin(5.0 * s - t * 3.0);
        twist = 3.0 * s - t * 2.0;
        wide *= 0.80;
    } else if (kind > 2.5) {
        centre = swing * 0.8 * sin(s * 3.1 + t * 2.0 + k * 2.1) + 0.035 * sin(s * 7.0 - t * 3.0 + k);
        twist = s * rate * 1.3 + t * 2.0 + k * 2.4;
        wide *= 0.55;
    }
    // the waveform folds the silk and twists it, the spectrum swells its width
    float along = kind > 2.5 ? s - k * 0.7 + 0.5 : s * 0.55 + 0.5 + 0.08 * k;
    vec2 now = hear(kind > 1.5 && kind < 2.5 ? abs(s) / 3.14159 : along);
    centre += now.x * (kind > 1.5 && kind < 2.5 ? 0.055 : 0.105);
    twist += now.x * 0.9;
    wide *= 0.75 + 0.70 * now.y;
    // whole cycles on the ring, so it closes without a seam
    wide *= 0.78 + 0.22 * sin(s * (kind > 1.5 && kind < 2.5 ? 2.0 : 1.9) + t + k);
    return vec3(centre, wide * cos(twist), twist);
}

// s position along, y position across, ds one pixel step in s, px one pixel
vec3 sheet(float s, float y, float ds, float k, float kind, float px, float lag, float detail) {
    vec3 here = ribbon(s, k, kind, lag);
    float extent = max(abs(here.y), 1.4 * px);
    float u = (y - here.x) / (here.y < 0.0 ? -extent : extent);
    if (abs(u) > 1.12) return vec3(0.0);
    vec3 next = ribbon(s + ds, k, kind, lag);
    float slope = (next.x - here.x + u * (next.y - here.y)) / px;
    float shrink = inversesqrt(1.0 + slope * slope);

    float v = (u + 1.0) * 0.5 * THREADS;
    float id = clamp(floor(v), 0.0, THREADS - 1.0);
    float spacing = 2.0 * extent * shrink / THREADS;
    float width = max(0.0008, 0.6 * px);
    float thread = stroke((v - id - 0.5) * spacing, width, px);
    thread = mix(min(1.0, 1.7 * width / spacing), thread, smoothstep(1.8 * px, 3.5 * px, spacing));
    thread *= 1.0 - smoothstep(1.0, 1.0 + 2.0 * px / extent, abs(u));

    float face = cos(here.z);
    float tone = 0.45 + 0.55 * hash(vec2(id, 4.0 + k));
    float lum = thread * tone * (0.22 + 0.62 * face * face);

    float front = step(0.0, face);
    vec3 light = vec3(lum * front, lum * (1.0 - front) * 0.85, 0.0);
    if (detail > 0.5) {
        float sheen = pow(max(cos(here.z - 0.55), 0.0), 24.0);
        light.b += thread * sheen * 0.35;
        float from_centre = kind > 1.5 && kind < 2.5 ? abs(s) / 3.14159 : abs(s);
        float packet = (from_centre - 0.05 - fract(Beat) * 0.95) / 0.11;
        float beat_light = Kick * exp(-packet * packet) * thread;
        light.r += beat_light * 0.75;
        light.b += beat_light * 0.20;
        float edge = smoothstep(0.78, 0.90, abs(u)) * thread * Snare;
        light.r += edge * 0.6;
        light.b += edge * 0.25;
        float cell = s * 28.0 - Beat * 3.0;
        float bead = step(0.93, hash(vec2(floor(cell) , id + 17.0 * k))) * exp(-pow((fract(cell) - 0.5) * 3.5, 2.0));
        light.b += bead * thread * Hat * 0.9;
    }
    return light;
}

void main() {
    if (PASSINDEX == 0) {
        gl_FragColor = listen(gl_FragCoord.x / EARS);
        return;
    }
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float kind = floor(Variant + 0.5);
    vec3 light = vec3(0.0);

    if (kind < 0.5 || (kind > 0.5 && kind < 1.5)) {
        float fade = exp(-pow(abs(p.x) / (0.47 * aspect), 8.0));
        light += sheet(p.x, p.y, px, 0.0, kind, px, 0.0, 1.0);
        if (kind > 0.5) light += sheet(p.x, p.y, px, 1.0, kind, px, 0.0, 1.0);
        light += sheet(p.x * 1.25 + 0.4, p.y - 0.02, px * 1.25, 0.0, kind, px, 1.4, 0.0) * 0.30 * Energy;
        light *= fade;
    } else if (kind < 2.5) {
        float r = max(length(p), 0.02);
        float s = atan(p.x, p.y);
        float radius = 0.29 - 0.07 * Tension + 0.05 * Drop;
        light += sheet(s, r - radius, px / r, 0.0, kind, px, 0.0, 1.0);
        light += sheet(s, (r - radius * 1.32) * 1.0, px / r, 1.0, kind, px, 2.2, 0.0) * 0.28 * Energy;
        light.r += stroke(r - 0.075, 0.0012, px) * 0.45;
    } else {
        float fade = exp(-pow(abs(p.y) / 0.45, 8.0));
        for (int i = 0; i < 3; i++) {
            float k = float(i);
            float off = (k - 1.0) * aspect * 0.27;
            float lift = k == 1.0 ? 1.0 : 0.72;
            light += sheet(p.y + k * 0.7, p.x - off, px, k, kind, px, 0.0, 1.0) * lift;
        }
        light *= fade;
        light.r += stroke(p.y - 0.45, 0.0009, px) * step(abs(p.x), aspect * 0.38) * 0.3;
    }

    light *= 1.0 - 0.8 * smoothstep(0.84, 1.0, Tension);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
