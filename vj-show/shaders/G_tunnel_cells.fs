/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Tunnel: the inside of a round tube of dark cells, flying toward a far mouth. Variant: 0 honeycomb, 1 data rows that turn against each other, 2 diamond lattice with a slow screw, 3 long light dashes on rails. ParamA cells around the tube, ParamB share of cells that stay lit. Beat: forward flight. Kick: one ring of light runs from the mouth to the viewer. Snare: six rails light in accent. Hat: single cells spark. Bass: the mouth widens. Energy: mouth light reaches farther up the wall. Tension: the tube screws into a twist. Drop: the walls fill with light. Wave: shapes the wall and the mouth. Spectrum: lights the lattice, bass far, treble near.",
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

void main() {
    if (PASSINDEX == 0) {
        gl_FragColor = listen(gl_FragCoord.x / EARS);
        return;
    }
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    float variant = floor(Variant + 0.5);
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    vec2 mouth_at = vec2(sin(Beat * TAU / 64.0) * 0.13, sin(Beat * TAU / 40.0) * 0.06);
    // the wall bends: far parts follow the mouth, near parts stay around the screen centre
    vec2 q = p - mouth_at / (1.0 + 5.0 * dot(p, p));
    float r = max(length(q), 1e-4);
    float a = atan(q.y, q.x) / TAU + 0.5;

    // the waveform shapes the wall, three mirrored copies around the tube, none at the mouth
    r *= 1.0 + 0.14 * hear(folded(a, 3.0)).x * smoothstep(0.03, 0.30, r);
    float around = 2.0 * floor(mix(9.0, 20.0, ParamA) + 0.5);       // even, so every lattice closes on itself
    float unit = TAU * r / around;                                   // screen size of one lattice unit here
    float aa = px / unit;                                            // one pixel in lattice units
    float travel = Beat + 0.11 * sin(Beat * TAU);
    float deep = log(r) * around / TAU;                              // conformal depth: cells keep their shape
    float screw = smoothstep(0.0, 1.0, Tension) * 1.4 + (variant > 1.5 && variant < 2.5 ? 0.5 : 0.0);
    float x = a * around + deep * screw + Beat / 16.0;
    float y = deep - travel * 1.0;

    vec2 id, local;
    float edge_distance;                                             // inside the cell, in lattice units
    if (variant < 0.5) {
        vec2 step_size = vec2(1.0, 1.7320508);
        vec2 g = vec2(x, y);
        vec2 first = mod(g, step_size) - step_size * 0.5;
        vec2 second = mod(g - step_size * 0.5, step_size) - step_size * 0.5;
        local = dot(first, first) < dot(second, second) ? first : second;
        id = floor((g - local) * vec2(2.0, 1.1547005) + 0.5);
        id.x = mod(id.x, around * 2.0);
        edge_distance = 0.5 - max(abs(local.x), dot(abs(local), vec2(0.5, 0.8660254)));
    } else if (variant < 1.5) {
        float row = floor(y * 1.5);
        float speed = (hash(vec2(row, 5.0)) - 0.5) * 1.2;
        float along = (x + Beat * speed) * 0.5;
        id = vec2(mod(floor(along), around * 0.5), row);
        local = vec2(fract(along) - 0.5, fract(y * 1.5) - 0.5) * vec2(2.0, 0.6667);
        vec2 d = vec2(1.0, 0.3333) - abs(local) - vec2(0.12, 0.13);
        edge_distance = min(d.x, d.y);
    } else if (variant < 2.5) {
        vec2 g = vec2(x + y, x - y) * 0.5;
        id = floor(g);
        vec2 sum = vec2(id.x + id.y, id.x - id.y);
        sum.x = mod(sum.x, around);
        id = sum;
        local = fract(g) - 0.5;
        edge_distance = (0.5 - max(abs(local.x), abs(local.y))) * 1.4142;
    } else {
        float column = floor(x);
        float speed = 0.3 + 0.9 * hash(vec2(mod(column, around), 9.0));
        float along = (y - travel * speed) / 4.0 + hash(vec2(mod(column, around), 2.0));
        id = vec2(mod(column, around), floor(along));
        local = vec2(fract(x) - 0.5, (fract(along) - 0.5) * 4.0);
        vec2 d = vec2(0.20, 1.5) - abs(local);
        edge_distance = min(d.x, d.y);
    }

    id.y = mod(id.y, 289.0);
    float resolve = smoothstep(2.5, 9.0, unit / px);                 // fade the lattice before it aliases
    float opening = 0.045 + 0.075 * Bass;
    float wall = smoothstep(opening * 0.7, opening * 2.4, r);
    float fog = wall * resolve * smoothstep(0.0, 0.42, r) * (1.0 - 0.35 * smoothstep(0.55, 1.05, r));
    float from_mouth = exp(-(r - opening) / (0.10 + 0.22 * Energy));

    float thick = max(aa * 0.7, 0.018);
    float line = 1.0 - smoothstep(thick - aa, thick + aa, abs(edge_distance - thick));
    float inside = smoothstep(-aa, aa, edge_distance - 0.07);
    float seed = hash(id);

    // one ring per kick, running outward
    float ring_at = mix(log(opening * 2.6), log(1.1), clamp(1.0 - Kick, 0.0, 1.0));
    float ring = exp(-pow((log(r) - ring_at) / 0.22, 2.0)) * Kick;

    // every fourth depth of cells is a rib that carries more light
    float rib = exp(-pow(sin(y * TAU / 14.0) * 3.2, 2.0));

    float share = mix(0.008, 0.09, ParamB);
    float held = step(1.0 - share, seed) * (0.55 + 0.45 * sin(Beat * TAU / 8.0 + seed * 40.0));
    float spark = step(variant > 2.5 ? 0.84 : 0.94, hash(id + mod(floor(Beat * 2.0 + 0.5), 289.0) * vec2(13.0, 7.0))) * Hat;

    float rail_at = abs(fract(a * 6.0 + 0.25) - 0.5) * TAU * r / 6.0;
    float rail = (1.0 - smoothstep(px, px * 2.6, rail_at)) * wall;

    // one soft key light circles the tube, so most of the wall stays in shadow
    float facing = 0.5 + 0.5 * cos(a * TAU - Beat * TAU / 32.0);
    float key = mix(0.16 + 0.84 * facing * facing, 1.0, max(ring, Drop * 0.6));

    vec3 light = vec3(0.0);
    float solid = variant > 2.5 || (variant > 0.5 && variant < 1.5) ? 1.0 : 0.0;
    if (solid > 0.5) {
        float shown = step(1.0 - mix(0.16, 0.60, ParamB) - 0.3 * Drop, seed);
        light.r += inside * shown * (0.17 + 0.36 * rib + 0.9 * ring + 0.12 * Drop);
        light.g += inside * (1.0 - shown) * 0.025 + inside * held * 0.3;
        light.r += line * 0.07;
        light *= variant > 2.5 ? 1.9 : 1.0;                       // thin dashes need more light than broad rows
    } else {
        light.r += line * (0.075 + 0.34 * rib + 1.1 * ring + 0.22 * Drop);
        light.r += inside * (held * 0.55 + ring * 0.22 + Drop * step(0.72, seed) * 0.42);
        light.g += line * from_mouth * 0.30 + inside * from_mouth * 0.02;
    }
    light.g += inside * spark * 0.55;
    light.b += inside * spark * 0.55 * step(0.975, hash(id + 3.0 + mod(floor(Beat * 2.0 + 0.5), 289.0))) + line * ring * 0.25 + line * Drop * 0.3;
    light.r += line * 0.45 * hear(clamp(r * 1.3, 0.0, 1.0)).y;            // bass at the mouth, treble near
    light *= fog * key;
    light.r += exp(-pow((log(r) - ring_at) / 0.06, 2.0)) * Kick * 0.45 * wall;       // the ring front itself
    light.g += rail * (0.02 + 0.55 * Snare) * smoothstep(0.03, 0.35, r);

    // the far mouth: a small bright throat with a thin rim
    float d = length(p - mouth_at) * (1.0 + 0.16 * hear(folded(atan(p.y - mouth_at.y, p.x - mouth_at.x) / TAU, 4.0)).x);
    float throat = 1.0 - smoothstep(opening * 0.55 - px, opening * 0.55 + px, d);
    float rim = 1.0 - smoothstep(0.0012, 0.0012 + 1.5 * px, abs(d - opening));
    light.g += throat * (0.45 + 0.35 * d / opening) + rim * 0.45 + exp(-d / opening) * 0.07;
    light.b += exp(-pow(d / (opening * 0.30), 2.0)) * (0.55 + 0.45 * Drop);

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
