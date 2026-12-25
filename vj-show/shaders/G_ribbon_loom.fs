/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Ribbon: a sculpture of taut strings between two frames, turning in depth. Variant: 0 upright waisted drum, 1 fan from one pin, 2 saddle between two skew bars, 3 long drum lying across the screen. ParamA sculpture size, ParamB rest twist. Beat: the sculpture turns. Kick: a bead of light climbs every string. Snare: the accent strings flare and the top frame opens. Hat: sparks at the string ends. Bass: the frames breathe wider. Energy: how much the far strings show. Tension: the twist pinches the waist, near dark before the drop. Drop: the frames burst outward, white hot. Wave: the strings vibrate in its shape. Spectrum: each string swings with its own band.",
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
    {"TARGET": "ends", "WIDTH": "89", "HEIGHT": "1", "FLOAT": true},
    {}
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.
// Pass 0 writes the string ends: texel 2i and 2i+1 are the lower and upper end of string i,
// texel 88 is the half size of the box around the whole sculpture.

#define TAU 6.2831853
#define STRINGS 44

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

float hash(float x) { return fract(sin(x * 91.345) * 47453.21); }

float kind;
float turn;
float twist;
float size;

// one end of string i: side 1 is the upper (or far) frame, -1 the lower one. xy screen, z nearness -1..1
vec3 end_point(float i, float side) {
    float f = i / float(STRINGS);
    float grow = (1.0 + 0.16 * Bass + 0.32 * Drop) * size;
    float top = side > 0.0 ? 1.0 : 0.0;
    float a = f * TAU + turn + (1.0 - top) * twist;
    vec3 q;
    if (kind < 0.5) {
        float r = 0.33 * grow * (1.0 + 0.10 * Snare * top);
        q = vec3(r * cos(a), side * 0.36 * size, r * sin(a));
    } else if (kind < 1.5) {
        float r = top > 0.5 ? 0.52 * grow * (1.0 + 0.16 * Snare) : 0.012;
        q = vec3(r * cos(a), side * 0.34 * size + 0.02 * top * sin(a * 3.0 + turn * 5.0), r * 0.75 * sin(a));
    } else if (kind < 2.5) {
        float along = (f - 0.5) * 1.25 * grow;
        float bar = turn * 0.7 + (side > 0.0 ? 0.0 : 1.2 + twist * 0.45);
        along *= 1.0 + 0.10 * Snare * top;
        q = vec3(along * cos(bar), side * 0.33 * size + along * 0.12 * side, along * sin(bar));
    } else {
        float r = 0.27 * grow * (1.0 + 0.10 * Snare * top);
        q = vec3(side * 0.70 * min(size, 1.1), r * cos(a), r * sin(a));
    }
    float tilt = kind < 2.5 ? 0.30 : 0.0;
    if (kind > 2.5) {
        float yaw = 0.28;
        q = vec3(q.x * cos(yaw) - q.z * sin(yaw), q.y, q.x * sin(yaw) * 0.5 + q.z * cos(yaw));
    }
    q.yz = vec2(q.y * cos(tilt) - q.z * sin(tilt), q.y * sin(tilt) + q.z * cos(tilt));
    float near = 1.0 / (1.0 - 0.28 * q.z);
    return vec3(q.xy * near, clamp(q.z / (0.5 * size), -1.0, 1.0));
}

vec3 stored(float i) { return IMG_NORM_PIXEL(ends, vec2((i + 0.5) / 89.0, 0.5)).xyz; }

void setup() {
    kind = floor(Variant + 0.5);
    turn = Beat * TAU / 64.0 + 0.25 * sin(Beat * TAU / 16.0);
    float rest = mix(1.3, 2.5, ParamB) + 0.25 * sin(Beat * TAU / 32.0);
    twist = mix(rest, 2.98, smoothstep(0.0, 1.0, Tension));
    size = mix(0.8, 1.15, ParamA);
}

void main() {
    if (PASSINDEX == 0) {
        gl_FragColor = listen(gl_FragCoord.x / EARS);
        return;
    }
    if (PASSINDEX == 1) {
        setup();
        float t = floor(gl_FragCoord.x);
        if (t < 87.5) {
            float n = floor(t * 0.5);
            float swing = 0.022 + 0.080 * hear(folded(n / float(STRINGS), 2.0)).y;
            gl_FragColor = vec4(end_point(n, mod(t, 2.0) * 2.0 - 1.0), swing);
        } else {
            vec2 box = vec2(0.0);
            for (int i = 0; i < STRINGS; i++) {
                box = max(box, abs(end_point(float(i), 1.0).xy));
                box = max(box, abs(end_point(float(i), -1.0).xy));
            }
            gl_FragColor = vec4(box, 0.0, 1.0);
        }
        return;
    }
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    vec2 box = stored(88.0).xy;
    if (abs(p.x) > box.x + 0.11 || abs(p.y) > box.y + 0.11) {
        gl_FragColor = vec4(0.0, 0.0, 0.0, 1.0);
        return;
    }

    float width = max(0.00075, 0.6 * px);
    vec3 light = vec3(0.0);
    vec3 last_top = stored(87.0);
    vec3 last_low = stored(86.0);
    float climb = fract(Beat);
    for (int i = 0; i < STRINGS; i++) {
        float n = float(i);
        vec4 first = IMG_NORM_PIXEL(ends, vec2((2.0 * n + 0.5) / 89.0, 0.5));
        vec3 a = first.xyz;
        vec3 b = stored(2.0 * n + 1.0);
        vec2 ab = b.xy - a.xy;
        vec2 ap = p - a.xy;
        float h = clamp(dot(ap, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0);
        // the string sounds: the waveform bends it between its fixed ends, its band of the spectrum drives it
        vec2 aside = vec2(-ab.y, ab.x) / max(length(ab), 1e-4);
        vec2 off = ap - ab * h;
        float across = dot(off, aside);
        if (abs(across) < first.w + 0.02)                  // farther off, the bend cannot be seen
            off -= aside * IMG_NORM_PIXEL(ear, vec2(0.1 + 0.8 * h, 0.5)).r * sin(3.14159 * h) * first.w;
        float d = length(off);
        float z = mix(a.z, b.z, h);
        float near = smoothstep(-1.0, 1.0, z);
        float depth = mix(0.05 + 0.30 * Energy, 0.85, near * near);
        float line = (1.0 - smoothstep(width - px, width + px, d)) * depth;
        float accent = step(mod(n, 4.0), 0.5);
        float soft = exp(-d * 180.0) * 0.045 * depth;
        float gain = accent > 0.5 ? 0.65 + 0.9 * Snare : 0.72;
        float amount = line * gain + soft * (accent > 0.5 ? Snare * 2.0 : 0.6);
        light.g += amount * accent;
        light.r += amount * (1.0 - accent);
        light.b += line * accent * Snare * 0.25 + line * Drop * 0.55;

        float gap = (h - climb) / 0.055;
        float bead = exp(-gap * gap) * Kick * (1.0 - smoothstep(width * 1.6 - px, width * 1.6 + px, d))
            * (0.35 + 0.65 * near);
        light.r += bead;
        light.b += bead * 0.8;

        float spark = Hat * step(0.62, hash(n + 57.0 * floor(Beat * 2.0)));
        float da = length(p - a.xy);
        float db = length(p - b.xy);
        float tip = max(1.0 - smoothstep(0.0025, 0.0025 + 2.0 * px, min(da, db)), exp(-min(da, db) * 130.0) * 0.4);
        light.b += tip * spark;

        // the two frames stay readable: a fine rim through the string ends
        {
            vec2 e = b.xy - last_top.xy;
            float t = clamp(dot(p - last_top.xy, e) / max(dot(e, e), 1e-6), 0.0, 1.0);
            float rim = 1.0 - smoothstep(width - px, width + px, length(p - last_top.xy - e * t));
            vec2 e2 = a.xy - last_low.xy;
            float t2 = clamp(dot(p - last_low.xy, e2) / max(dot(e2, e2), 1e-6), 0.0, 1.0);
            rim = max(rim, 1.0 - smoothstep(width - px, width + px, length(p - last_low.xy - e2 * t2)));
            if (i > 0) light.r = max(light.r, rim * (0.10 + 0.32 * near));
        }
        last_top = b;
        last_low = a;
    }

    light *= 1.0 - 0.8 * smoothstep(0.84, 1.0, Tension);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
