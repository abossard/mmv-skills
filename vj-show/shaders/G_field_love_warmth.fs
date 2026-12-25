/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field, warmth: satin that fills the screen in huge warm folds. Variant: 0 drapery from a corner, 1 slow waves, 2 pleats gathered below, 3 hanging curtains. ParamA number of folds, ParamB depth of the folds. Beat: the folds travel and the lamp circles. Kick: one swell runs down the cloth. Snare: the sheen widens. Hat: threads glint. Bass: the cloth heaves. Energy: sheen strength. Tension: the cloth is pulled tight. Drop: it billows.",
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
    {"NAME": "Variant", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 3}
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.

#define TAU 6.2831853

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(vec2 x) {
    vec2 i = floor(x), f = fract(x);
    f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

// a cloth fold: broad rounded back, narrower crease
float fold(float u) { return mix(sin(u + 0.55 * sin(u)), 1.0 - 2.0 * sqrt(pow(sin(0.5 * u + 0.8), 2.0) + 0.012), 0.45); }

// the coordinate that runs across the folds (x) and along them (y)
vec2 weft(vec2 p, float variant) {
    float t = Beat / 32.0;
    p += 0.20 * vec2(noise(p * 1.1 + vec2(t * 0.55, 3.0)), noise(p * 1.1 + vec2(7.0, -t * 0.45))) - 0.10;
    if (variant < 0.5) {
        vec2 rel = p - vec2(-1.15, 0.78);
        float r = length(rel);
        return vec2(atan(rel.y, rel.x) * 3.2 + 0.20 * sin(r * 2.2 - t * 1.6), r);
    }
    if (variant < 1.5)
        return vec2(dot(p, vec2(0.28, 0.96)) * 2.0 + 0.30 * sin(p.x * 2.1 - t * 1.9), dot(p, vec2(0.96, -0.28)));
    if (variant < 2.5) {
        vec2 rel = p - vec2(0.18, -0.98);
        float r = length(rel);
        return vec2(atan(rel.x, rel.y) * 2.6 + 0.16 * sin(r * 2.6 - t * 1.7), r * 0.8);
    }
    float sway = 0.16 * (0.5 - p.y) * (0.5 - p.y) * sin(t * 2.0 + p.x * 1.4);
    return vec2((p.x + sway) * 2.5 + 0.35 * sin(p.x * 3.1 + t * 0.8), p.y * 0.7);
}

float cloth(vec2 p, float variant, float count) {
    vec2 w = weft(p, variant);
    float t = Beat / 32.0;
    float u = w.x * count;
    float wander = 2.2 * noise(vec2(w.x * 1.3, w.y * 1.1 - t * 0.5));
    float h = 0.62 * fold(u + wander + 0.9 * sin(Beat * TAU / 32.0))
        + 0.26 * fold(u * 1.83 - w.y * 1.7 + 2.0 * wander + Beat * TAU / 64.0)
        + 0.10 * fold(u * 3.7 + w.y * 2.6 - wander) * smoothstep(0.35, 0.7, noise(vec2(w.x * 2.0, w.y * 2.0 + 9.0)))
        + 0.40 * noise(vec2(w.x * 0.9 + 4.0, w.y * 1.6 + t * 0.4)) - 0.20;
    // the swell starts at the top left and takes one beat to cross
    float run = dot(p, vec2(0.75, -0.66)) + 1.1 - 2.2 * (1.0 - Kick);
    h += 0.40 * Kick * (1.0 - Kick) * exp(-run * run * 14.0);       // grows after the hit, so no jump
    h += (0.32 * Drop + 0.09 * Bass) * sin(dot(p, vec2(2.1, 1.3)) - Beat * TAU / 8.0);
    return h;
}

void main() {
    float variant = floor(Variant + 0.5);
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(RENDERSIZE.x / RENDERSIZE.y, 1.0);

    float count = mix(2.2, 3.6, ParamA) * (1.0 + 0.45 * Tension);
    float depth = mix(0.15, 0.30, ParamB) * (1.0 - 0.45 * Tension);
    float e = 0.0025;
    float h = cloth(p, variant, count);
    vec2 slope = vec2(cloth(p + vec2(e, 0.0), variant, count), cloth(p + vec2(0.0, e), variant, count)) - h;
    vec3 n = normalize(vec3(-slope / e * depth, 1.0));

    float a = 2.3 + 0.7 * sin(Beat * TAU / 64.0);
    vec3 lamp = normalize(vec3(cos(a), sin(a), 0.75));
    vec3 other = normalize(vec3(-cos(a) * 0.9, -sin(a), 0.35));
    float wrap = clamp(0.5 + 0.5 * dot(n, lamp), 0.0, 1.0);
    float valley = 0.45 + 0.55 * smoothstep(-0.9, 0.55, h);
    float wide = mix(15.0, 13.5, Snare);
    float shine = max(dot(n, normalize(lamp + vec3(0.0, 0.0, 1.0))), 0.0);
    float sheen = pow(shine, wide) * (0.7 + 0.6 * Energy);
    float bounce = pow(clamp(dot(n, other), 0.0, 1.0), 1.6);
    float graze = pow(1.0 - n.z, 1.5);

    // threads run along the folds
    vec2 w = weft(p, variant);
    float across = w.x * 330.0 / max(count, 1.0);
    float fine = 1.0 - smoothstep(0.35, 0.9, fwidth(across));
    float thread = noise(vec2(across, w.y * 7.0)) - 0.5;
    thread *= 0.45 * fine * (1.0 - step(5.0, fwidth(across)));

    float body = (0.012 + 0.42 * pow(wrap, 3.8)) * valley * (1.0 + 0.22 * thread);
    float warm = (0.30 * bounce + 0.16 * graze) * valley;
    float gloss = 0.20 * sheen * (1.0 + 0.7 * thread);
    float tint = noise(p * 1.4 + vec2(Beat / 64.0, 2.0));

    vec3 light = vec3(body * (1.0 - 0.55 * smoothstep(0.35, 0.75, tint)) + gloss,
                      warm + body * 0.55 * smoothstep(0.35, 0.75, tint) + gloss * 0.45,
                      0.22 * pow(shine, 90.0));
    float glint = step(0.80, noise(vec2(across * 0.5, w.y * 60.0 + floor(Beat * 4.0) * 3.7)));
    light.b += glint * Hat * sheen * 0.35 * fine;

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
