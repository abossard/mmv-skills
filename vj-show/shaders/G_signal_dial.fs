/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Signal: sound written around a dial by a turning read head, old samples fade behind it. Variant: 0 one thick dial tilted into depth, 1 three dials for kick, snare and bass stacked as tiers in depth, 2 tilted crown of standing samples, 3 half dial rising from a horizon. ParamA sample length, ParamB dial size. Beat: the head turns. Kick: long samples and the core pulses. Snare: accent samples. Hat: outer ticks glint. Bass: the dial widens. Energy: how long old samples stay. Tension: the dial tightens and samples fray, near dark before the drop. Drop: an echo ring of samples leaves the dial.",
  "CATEGORIES": ["signal"],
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
    {"NAME": "Variant", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 3}
  ],
  "PASSES": [
    {"TARGET": "memory", "WIDTH": "128", "HEIGHT": "1", "PERSISTENT": true, "FLOAT": true},
    {}
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.
// memory holds one texel per eighth beat: r kick, g snare, b bass, a the step it belongs to.

#define SLOTS 128.0
#define RATE 8.0
#define TAU 6.2831853
#define CROWN 64

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

vec4 slot(float s) { return IMG_NORM_PIXEL(memory, vec2((mod(s, SLOTS) + 0.5) / SLOTS, 0.5)); }

float stroke(float d, float width, float aa) { return 1.0 - smoothstep(width - aa, width + aa, abs(d)); }

// sample number n of a dial with `count` samples per turn: xyz sound, w age in turns (0 = under the head)
vec4 sampled(float n, float count) {
    float per = SLOTS / count;
    float head = Beat * RATE;
    float now = floor(head / per);
    float age = mod(now - n, count);
    float s = (now - age) * per;
    vec3 sound = vec3(0.0);
    for (int j = 0; j < 4; j++) {
        if (float(j) >= per) break;
        float t = s + float(j);
        vec4 h = slot(t);
        sound = max(sound, h.rgb * step(abs(h.a - mod(t, 512.0)), 0.5));
    }
    if (age < 0.5) sound = max(sound, vec3(Kick, Snare, Bass));
    return vec4(sound, (age + fract(head / per)) / count);
}

// one band of radial samples around radius R
vec3 band(float a, float r, float R, float count, float len, float px, float which, float keep) {
    float v = a * count;
    float n = floor(v);
    if (r < R - len * 1.4 || r > R + len * 2.6) return vec3(0.0);
    vec4 h = sampled(n, count);
    float level;
    float accent = 0.0;
    if (which < -0.5) {
        level = max(max(h.r, h.g * 0.75), h.b * 0.55);
        accent = step(0.3, h.g);
    } else if (which < 0.5) {
        level = h.r;
    } else if (which < 1.5) {
        level = h.g;
        accent = 1.0;
    } else {
        level = h.b;
    }
    float fray = Tension * (hash(vec2(n, floor(Beat * 4.0))) - 0.5) * 1.1;
    float l = len * max(0.18, level + fray * step(0.01, level));
    float across = abs(fract(v) - 0.5) * TAU * r / count;
    float half_width = TAU * r / count * 0.31;
    float tick = 1.0 - smoothstep(half_width - px, half_width + px, across);
    float out_part = smoothstep(-px, px, r - R) * (1.0 - smoothstep(l - px, l + px, r - R));
    float in_part = smoothstep(-px, px, R - r - 0.006) * (1.0 - smoothstep(l * 0.35 - px, l * 0.35 + px, R - r - 0.006));
    float fade = max(1.0 - h.a * keep, 0.0) * (1.0 - smoothstep(0.90, 0.99, h.a));
    float amount = tick * (out_part + in_part * 0.45) * fade * (0.52 + 0.40 * level + 0.3 * exp(-h.a * 30.0));
    float cap = tick * stroke(r - R - l - 0.008, 0.0022, px) * step(0.4, level) * fade;
    return vec3(amount * (1.0 - accent) + cap * 0.3, amount * accent, cap * 0.55 + amount * exp(-h.a * 45.0) * 0.5);
}

// a pixel -> the point of a disc that leans 60 degrees away from the viewer
vec2 tilted(vec2 s) {
    float y = s.y * 1.8 / (1.8 * 0.5 - s.y * 0.866);
    return vec2(s.x * (1.8 + y * 0.866) / 1.8, y);
}

// read head and outer ticks of a dial (still ring, glinting on the hats); `half_dial` is 1 for the upper half only
vec3 marks(vec2 q, float outer, float aa, float thin, float half_dial, float shown) {
    float r = length(q);
    float turn = fract(Beat * RATE / SLOTS);
    float round_turn = atan(q.x, q.y) / TAU;
    float a = half_dial > 0.5 ? fract(atan(q.x, q.y) / 3.14159 + 0.5) : fract(round_turn);
    float head_turn = fract(a - turn);
    float head_off = min(head_turn, 1.0 - head_turn) * r * TAU * (half_dial > 0.5 ? 0.5 : 1.0);
    float head = (1.0 - smoothstep(thin - aa, thin + aa, head_off)) * step(0.02, r) * step(r, outer) * shown;
    float tv = fract(round_turn * 48.0) - 0.5;
    float spot = length(vec2(tv * TAU * r / 48.0, r - outer - 0.035));
    float tick = (1.0 - smoothstep(0.0028 + 0.0028 * Hat - aa, 0.0028 + 0.0028 * Hat + aa, spot)) * shown;
    float chosen = step(0.50, hash(vec2(floor(round_turn * 48.0), floor(Beat * 2.0))));
    return vec3(head * 0.35 + tick * 0.22, 0.0,
        head * (0.08 + 0.3 * Kick) + tick * chosen * Hat * 1.6 + exp(-spot * 190.0) * chosen * Hat * 0.3 * shown);
}

void main() {
    if (PASSINDEX == 0) {
        float now = floor(Beat * RATE);
        float i = floor(gl_FragCoord.x);
        vec4 old = slot(i);
        if (abs(i - mod(now, SLOTS)) < 0.5) {
            float id = mod(now, 512.0);
            vec4 fresh = vec4(Kick, Snare, Bass, id);
            if (abs(old.a - id) < 0.5) fresh.rgb = max(old.rgb, fresh.rgb);
            gl_FragColor = fresh;
        } else {
            gl_FragColor = old;
        }
        return;
    }

    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float kind = floor(Variant + 0.5);
    float size = mix(0.82, 1.14, ParamB) * (1.0 - 0.16 * Tension);
    float len = mix(0.075, 0.175, ParamA);
    float keep = mix(1.0, 0.35, Energy);
    float thin = max(0.0009, 0.6 * px);
    vec3 light = vec3(0.0);

    if (kind > 1.5 && kind < 2.5) {
        // tilted ring with samples standing on it
        float R = (0.63 + 0.06 * Bass) * size;
        float flat_ratio = 0.34;
        vec2 centre = vec2(0.0, -0.11);
        vec2 q = p - centre;
        float spin = Beat * TAU / 128.0;
        float low = -R * flat_ratio * 1.25 - len * 1.4;
        float high = R * flat_ratio + len * 3.2;
        bool in_reach = abs(q.x) < R * 1.25 && q.y > low && q.y < high;
        for (int i = 0; i < CROWN; i++) {
            if (!in_reach) break;
            float n = float(i);
            float a = n / float(CROWN) * TAU + spin;
            float near = -cos(a);                            // 1 at the front
            float zoom = 1.0 + 0.22 * near;
            vec2 foot = vec2(sin(a) * R * zoom, cos(a) * R * flat_ratio * zoom);
            float dx = abs(q.x - foot.x);
            float w = max(0.0036 * zoom, 0.8 * px);
            if (dx > w + 0.02) continue;
            vec4 h = sampled(mod(n, float(CROWN)), float(CROWN));
            float level = max(max(h.r, h.g * 0.75), h.b * 0.55);
            float l = len * 2.1 * zoom * max(0.20, level + Tension * (hash(vec2(n, floor(Beat * 4.0))) - 0.5));
            float side = 1.0 - smoothstep(w - px, w + px, dx);
            float up = q.y - foot.y;
            float post = side * smoothstep(-px, px, up) * (1.0 - smoothstep(l - px, l + px, up));
            float mirror = side * smoothstep(-px, px, -up) * (1.0 - smoothstep(l * 0.5 - px, l * 0.5 + px, -up));
            float fade = max(1.0 - h.a * keep, 0.0) * (0.35 + 0.65 * smoothstep(-1.0, 1.0, near));
            float amount = post * (0.55 + 0.40 * level + 0.3 * exp(-h.a * 30.0)) * fade + mirror * 0.13 * fade;
            float accent = step(0.3, h.g);
            float tip = 1.0 - smoothstep(w * (1.5 + Hat) - px, w * (1.5 + Hat) + px, length(vec2(dx, up - l - 0.01)));
            light.r += amount * (1.0 - accent);
            light.g += amount * accent;
            light.b += tip * (step(0.4, level) * fade * 0.9 + Hat * step(0.5, hash(vec2(n, floor(Beat * 2.0)))) );
        }
        float oval = length(vec2(q.x, q.y / flat_ratio));
        float rim = 1.0 - smoothstep(thin - px, thin + px, abs(oval - R * 0.72) * flat_ratio);
        light.r += rim * 0.30;
        float inner = 1.0 - smoothstep(thin * 1.5 + 0.006 * Kick - px, thin * 1.5 + 0.006 * Kick + px, abs(oval - R * 0.30) * flat_ratio);
        light.r += inner * (0.20 + 0.80 * Kick);
        float halo = stroke((oval - R * (1.2 + 0.9 * (1.0 - Drop))) * flat_ratio, 0.002, px) * Drop;
        light += vec3(halo * 0.8, 0.0, halo * 0.5);
    } else if (kind < 0.5) {
        vec2 q = tilted(p + vec2(0.0, 0.01));
        float aa = 0.5 * (fwidth(q.x) + fwidth(q.y));
        float r = length(q);
        float a = fract(atan(q.x, q.y) / TAU);
        float R = (0.41 + 0.05 * Bass) * size;
        light += band(a, r, R, SLOTS, len * 1.35, aa, -1.0, keep);
        light.r += stroke(r - R + len * 0.75, max(thin, 0.7 * aa) * 1.4, aa) * 0.45;
        light.r += stroke(r - (R - len * 1.3), thin * 1.6 + 0.009 * Kick, aa) * (0.12 + 0.85 * Kick);
        float echo = band(a, r, R + len * 2.0 + 0.2 * (1.0 - Drop), 64.0, len * 0.8, aa, -1.0, keep).r;
        light += vec3(0.7, 0.0, 0.55) * echo * Drop;
        light += marks(q, R + len * 1.05, aa, thin, 0.0, 1.0);
        // the same dial again, lower and dim: the disc has a thickness
        vec2 under = tilted(p + vec2(0.0, 0.085));
        float under_aa = 0.5 * (fwidth(under.x) + fwidth(under.y));
        vec3 shadow = band(fract(atan(under.x, under.y) / TAU), length(under), R, SLOTS, len * 1.35, under_aa, -1.0, keep);
        light.r += (shadow.r + shadow.g) * 0.16 + stroke(length(under) - R, thin, under_aa) * 0.22;
    } else if (kind < 1.5) {
        float R = (0.47 + 0.03 * Bass) * size;
        for (int i = 0; i < 3; i++) {
            float tier = float(i);
            vec2 q = tilted(p - vec2(0.0, -0.06 + 0.12 * tier));
            float aa = 0.5 * (fwidth(q.x) + fwidth(q.y));
            float r = length(q);
            float a = fract(atan(q.x, q.y) / TAU - 0.25 * tier);
            float radius = R * (1.0 - 0.32 * tier);
            vec3 one = band(a, r, radius, tier < 0.5 ? 128.0 : tier < 1.5 ? 64.0 : 32.0, len * (1.1 - 0.15 * tier),
                            aa, tier, keep);
            light += tier > 1.5 ? one * vec3(0.8, 1.0, 0.6) : one;
            light.r += stroke(r - radius, max(thin, 0.6 * aa), aa) * (0.22 - 0.03 * tier);
            if (i == 0) {
                light += marks(q, radius + len * 0.8, aa, thin, 0.0, 1.0);
                float echo = stroke(r - R * (1.3 + 0.7 * (1.0 - Drop)), 0.004, aa) * Drop;
                light += vec3(echo * 0.8, 0.0, echo * 0.5);
            }
            if (i == 2)
                light.r += (1.0 - smoothstep(0.02 + 0.04 * Kick - aa, 0.02 + 0.04 * Kick + aa, r)) * (0.25 + 0.75 * Kick);
        }
        // the still axis that holds the tiers
        light.r += stroke(p.x, thin, px) * step(-0.02, p.y) * step(p.y, 0.11) * 0.35;
    } else {
        vec2 q = p - vec2(0.0, -0.27);
        float below = step(q.y, 0.0);
        q.y = mix(q.y, -q.y * 1.6, below);
        float r = length(q);
        float a = fract(atan(q.x, q.y) / 3.14159 + 0.5);    // one turn of samples over the upper half
        float R = (0.50 + 0.04 * Bass) * size;
        float mirror = mix(1.0, 0.22 * exp(q.y * -1.2), below);
        light += band(a, r * 0.5, R * 0.5, SLOTS, len * 0.62, px * 0.5, -1.0, keep) * mirror * step(0.0, q.y);
        light.r += stroke(r - R + len * 0.7, thin, px) * 0.30 * mirror;
        light.r += stroke(r - R * 0.34, thin * 1.6 + 0.006 * Kick, px) * (0.12 + 0.85 * Kick) * mirror;
        float echo = stroke(r - R * (1.25 + 0.6 * (1.0 - Drop)), 0.0025, px) * Drop * mirror;
        light += vec3(echo * 0.8, 0.0, echo * 0.5);
        light.r += stroke(p.y + 0.27, thin, px) * 0.55 * exp(-p.x * p.x * 1.1);
        light += marks(q, 0.50 * size + len * 0.7, px, thin, 1.0, 1.0 - below);
    }

    // one accent ring answers the snare at once
    vec2 hub = kind < 0.5 ? tilted(p + vec2(0.0, 0.01)) : kind < 1.5 ? tilted(p + vec2(0.0, 0.06))
             : kind < 2.5 ? vec2(p.x, (p.y + 0.11) / 0.34) : p - vec2(0.0, -0.27);
    float ring_at = (kind < 0.5 ? 0.18 : kind < 1.5 ? 0.62 : kind < 2.5 ? 0.30 : 0.25) * size;
    float ring = stroke((length(hub) - ring_at) * (kind < 1.5 ? 0.6 : kind < 2.5 ? 0.34 : 1.0), 0.0032, px);
    light.g += ring * Snare * (kind > 2.5 ? step(-0.27, p.y) : 1.0);

    light *= 1.0 - 0.8 * smoothstep(0.84, 1.0, Tension);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
