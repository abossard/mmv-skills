/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Fluid: the boiling edge of a star in black space. Convection cells flow on the surface, plasma loops rise and fall. Variant: 0 giant limb, 1 whole star, 2 limb from the left side, 3 two stars with a plasma bridge. ParamA loop height, ParamB cell size. Beat: the star turns, loops breathe over 16 beats. Kick: the atmosphere at the limb. Snare: one loop flares white. Hat: sparks leave the limb. Bass: boil of the cells and of the edge. Tension: loops pull in, the surface darkens. Drop: a shell of plasma leaves the star. Wave: the limb moves in its shape. Spectrum: height of the atmosphere.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["fluid"],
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

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(vec2 x) {
    vec2 i = floor(x), f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

float fbm(vec2 p) { return 0.57 * noise(p) + 0.29 * noise(p * 2.03 + 7.1) + 0.14 * noise(p * 4.11 + 3.7); }

// Distance to the border between two convection cells, and the heat of the nearest one.
vec2 cells(vec2 x, float time) {
    vec2 i = floor(x), f = fract(x);
    float first = 8.0, second = 8.0, heat = 0.0;
    for (int a = -1; a <= 1; a++) {
        for (int b = -1; b <= 1; b++) {
            vec2 g = vec2(float(a), float(b));
            vec2 seed = vec2(hash(i + g), hash(i + g + 17.3));
            vec2 r = g + 0.5 + 0.38 * sin(time * (0.7 + 0.6 * seed.x) + seed * TAU) - f;
            float d = dot(r, r);
            if (d < first) { second = first; first = d; heat = seed.y; }
            else if (d < second) second = d;
        }
    }
    return vec2(sqrt(second) - sqrt(first), heat);
}

// One star. Returns main, accent and white light; `alive` is 0 where nothing of this star can be.
vec3 star(vec2 p, vec2 centre, float radius, float seed, float loops, float from, float to) {
    float px = 1.0 / RENDERSIZE.y;
    float tension = smoothstep(0.0, 1.0, Tension);
    vec2 q = p - centre;
    float len = length(q);
    vec2 up = q / max(len, 1e-4);
    float angle = atan(q.x, q.y);
    float arc = angle * radius;                                  // distance along the limb
    float ripple = (noise(up * radius * 26.0 + Beat * 0.35 + seed) - 0.5) * (0.004 + 0.012 * Bass);
    // the waveform all round the limb, in whole mirrored copies, so there is no seam
    vec2 now = hear(folded(angle / TAU, floor(radius * 9.0) + 2.0));
    float wave = now.x * (0.030 + 0.055 * now.y) * min(1.0, radius * 2.0);
    float d = len - radius - ripple - wave;
    vec3 light = vec3(0.0);

    if (d < 0.004) {
        float r = clamp(len / (radius + wave * smoothstep(0.88, 1.0, len / radius)), 0.0, 1.0);
        float z = sqrt(max(1.0 - r * r, 0.0));
        // wrap the flat cells on the ball so that they get thin toward the edge
        vec2 s = q / radius / (z + 0.45) * min(radius, 0.75) * mix(16.0, 7.0, ParamB);
        s.x += Beat * 0.035 + seed * 9.0;
        vec2 warp = vec2(fbm(s * 0.9 + Beat * 0.05), fbm(s * 0.9 - Beat * 0.04 + 5.0)) - 0.5;
        vec2 big = cells(s + warp * (0.9 + 1.2 * Bass), Beat * 0.20);
        vec2 small = cells(s * 2.7 + warp * 2.0, Beat * 0.35);
        float seam = exp(-big.x * 9.0) * 0.8 + exp(-small.x * 11.0) * 0.35;
        float patchy = smoothstep(0.30, 0.75, fbm(s * 0.33 + seed + Beat * 0.02));
        float edge = pow(1.0 - z, 2.2);
        float surface = seam * (0.03 + 0.27 * patchy) * (0.35 + 0.65 * z + 0.9 * edge)
                      + 0.07 * patchy * big.y * big.y * z + edge * edge * edge * 0.70;
        light.r += surface * (1.0 - 0.55 * tension);
        light.b += max(surface - 0.55, 0.0) * 0.5;
    }

    float out_side = smoothstep(-px, px, d);
    float spicule = fbm(up * radius * 85.0 + vec2(seed, d * 30.0 - Beat * 0.6));   // on the circle, so no seam
    float atmosphere = exp(-max(d, 0.0) / (0.006 + 0.052 * spicule * spicule + 0.030 * now.y)) * out_side;
    light.r += atmosphere * (0.45 + 0.45 * Kick);
    light.g += exp(-max(d, 0.0) / (0.05 + 0.04 * Kick)) * out_side * (0.02 + 0.10 * Kick);
    float rim = 1.0 - smoothstep(0.0, max(2.0 * px, 0.0022), abs(d));
    light += vec3(rim * 0.85, 0.0, rim * (0.25 + 0.55 * Kick));

    // plasma loops: half ellipses standing on the limb, drawn as a few loose strands
    float flaring = mod(floor(Beat * 0.5), loops);
    for (int i = 0; i < 6; i++) {
        float n = float(i);
        if (n >= loops) break;
        float pick = hash(vec2(n, seed + 2.0));
        float at = mix(from, to, (n + 0.2 + 0.6 * pick) / loops);
        float tide = 0.5 - 0.5 * cos(TAU * (Beat / 16.0 + hash(vec2(n, seed + 5.0))));
        float wide = 0.035 + 0.085 * pick;
        float tall = wide * (0.45 + 1.7 * ParamA * tide) * (1.0 - 0.7 * tension);
        float away = mod(angle - at + 3.14159265, TAU) - 3.14159265;
        vec2 l = vec2(away * radius, len - radius - wave * exp(-max(d, 0.0) / 0.03) + 0.008);     // the feet ride the limb
        if (abs(l.x) > wide * 1.9 || l.y > tall * 1.9 || l.y < -0.004) continue;
        l.x -= l.y * (pick - 0.5) * 0.9;
        float along = atan(l.y / max(tall, 0.01), l.x / wide);
        float wobble = fbm(vec2(along * 3.0 - Beat * 0.5, n * 3.1 + seed)) - 0.5;
        float e = length(l / vec2(wide, max(tall, 0.01)));
        float dist = (e - 1.0) * min(wide, max(tall, 0.012));
        float flare = mod(abs(n - flaring), 3.0) < 0.5 ? Snare : 0.0;
        float glow = 0.0;
        for (int k = 0; k < 3; k++) {
            float m = float(k);
            float strand = dist + wobble * 0.030 * (m - 0.6) + (m - 1.0) * 0.006;
            float gas = 0.35 + 0.9 * noise(vec2(along * 6.0 - Beat * (0.9 + 0.3 * m), m + n * 7.0));
            glow += (1.0 - smoothstep(0.0, max(2.2 * px, 0.0030), abs(strand))) * gas * 0.55;
            glow += exp(-abs(strand) * (110.0 - 45.0 * flare)) * gas * (0.10 + 0.12 * flare);
        }
        float inside_box = (1.0 - smoothstep(1.35, 1.9, abs(l.x) / wide)) * (1.0 - smoothstep(1.35, 1.9, l.y / max(tall, 0.01)));
        glow *= out_side * (0.75 + 0.25 * tide) * inside_box;
        light.g += glow * (0.85 + flare);
        light.b += glow * flare * 1.2;
    }

    // sparks thrown off the limb
    vec2 cell = vec2(arc * 46.0, (d - Beat * 0.045) * 30.0);
    vec2 jitter = vec2(hash(floor(cell)), hash(floor(cell) + 4.1)) - 0.5;
    float spark = 1.0 - smoothstep(0.07, 0.20, length((fract(cell) - 0.5 - jitter * 0.7) * vec2(1.0, 0.55)));
    spark *= step(0.68, hash(floor(cell) + 9.0)) * exp(-max(d - 0.01, 0.0) / 0.11) * out_side;
    light.b += spark * Hat;
    light.r += spark * Hat * 0.6;

    float shell = d - 0.45 * (1.0 - Drop);
    float torn = 0.45 + 1.1 * fbm(up * radius * 14.0 + vec2(seed, Beat));
    float blast = exp(-shell * shell / (0.00003 + 0.0008 * (1.0 - Drop))) * Drop * torn * step(0.0, d);
    light += vec3(blast * 0.55, blast * 0.25, blast * 0.30);
    return light;
}

void main() {
    if (PASSINDEX == 0) {
        gl_FragColor = listen(gl_FragCoord.x / EARS);
        return;
    }
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float shape = floor(Variant + 0.5);
    float tension = smoothstep(0.0, 1.0, Tension);
    float breathe = 0.006 * sin(Beat * TAU / 32.0);
    vec3 light = vec3(0.0);

    if (shape < 0.5) {
        float radius = 1.15;
        light = star(p, vec2(0.0, -radius - 0.17 + breathe - 0.06 * tension), radius, 1.0, 6.0, -0.62, 0.62);
    } else if (shape < 1.5) {
        float radius = 0.27 * (1.0 - 0.16 * tension) + breathe;
        light = star(p, vec2(0.0), radius, 4.0, 6.0, -3.14, 3.14);
    } else if (shape < 2.5) {
        float radius = 0.95;
        light = star(p, vec2(-aspect * 0.5 - radius + 0.46 + breathe - 0.08 * tension, -0.10), radius, 7.0, 5.0, 1.05, 2.25);
    } else {
        float gap = 0.50 - 0.06 * tension;
        vec2 one = vec2(-gap, -0.05 + 0.04 * sin(Beat * TAU / 64.0));
        vec2 two = vec2(gap, -one.y - 0.02);
        light = star(p, one, 0.22 + breathe, 9.0, 3.0, -2.9, -0.2)
              + star(p, two, 0.13 - breathe, 12.0, 3.0, 0.2, 2.9);
        // the bridge: gas that falls from the large star to the small one
        float along = clamp((p.x - one.x) / (two.x - one.x), 0.0, 1.0);
        float y = mix(one.y, two.y, along) + 0.11 * sin(along * 3.14159);
        float flow = fbm(vec2(along * 9.0 - Beat * 0.5, (p.y - y) * 34.0));
        float thread = abs(p.y - y + (flow - 0.5) * (0.05 + 0.05 * Bass));
        float free = smoothstep(0.19, 0.25, length(p - one)) * smoothstep(0.11, 0.16, length(p - two));
        float bridge = (exp(-thread * 150.0) + 0.3 * exp(-thread * 30.0)) * flow * free;
        bridge *= smoothstep(0.0, 0.02, along) * (1.0 - smoothstep(0.98, 1.0, along));
        light.g += bridge * (0.9 + 0.5 * Kick);
        light.b += bridge * Snare * 0.5;
    }

    gl_FragColor = vec4(clamp(light * (0.9 + 0.2 * Drop), 0.0, 1.0), 1.0);
}
