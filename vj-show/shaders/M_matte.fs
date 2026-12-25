/*{
  "ISFVSN": "2.0",
  "CREDIT": "mmv-skills",
  "DESCRIPTION": "Soft matte: depth in front of the picture. Variant: 0 drifting soft spot, 1 horizontal slit of light that thins to a hairline, 2 a black crowd of unlike figures in front of the light, some with arms up, 3 large soft smoke that covers and uncovers. ParamA open area, ParamB height (0, 1), figure spread (2), smoke scale (3). Beat: slow drift of spot, figures and smoke. Kick: the open area grows a little; in variant 2 the crowd jumps and the raised arms stretch up. Snare: edge light. Bass: smoke swirl. Tension: the open area closes. Drop: the matte lifts.",
  "CATEGORIES": ["mask"],
  "INPUTS": [
    {"NAME": "inputImage", "TYPE": "image"},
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

#define TAU 6.2831853

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}
float bell(float x) { return exp(-x * x); }
float fill(float d, float soft) { float aa = 0.8 / RENDERSIZE.y + soft; return 1.0 - smoothstep(-aa, aa, d); }

float blend(float a, float b, float k) {
    float t = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, t) - k * t * (1.0 - t);
}
// distance to a limb from a to b whose radius goes from ra to rb
float limb(vec2 q, vec2 a, vec2 b, float ra, float rb) {
    float t = clamp(dot(q - a, b - a) / max(dot(b - a, b - a), 1e-6), 0.0, 1.0);
    return length(q - a - (b - a) * t) - mix(ra, rb, t);
}

// one person of the crowd, feet at (0,0), h tall. The number n picks the build, the lean and the arms.
float figure(vec2 q, float h, float n) {
    float build = mix(0.75, 1.35, hash(vec2(n, 11.0)));
    float lean = (hash(vec2(n, 12.0)) - 0.5) * 0.22;
    q.x -= lean * q.y;
    float tilt = (hash(vec2(n, 13.0)) - 0.5) * 0.11 * h;
    float head = length((q - vec2(tilt, 0.90 * h)) * vec2(1.2, 0.92)) - mix(0.085, 0.115, hash(vec2(n, 14.0))) * h;
    float neck = limb(q, vec2(0.0, 0.68 * h), vec2(tilt, 0.84 * h), 0.055 * h, 0.042 * h);
    float shoulder = 0.14 * h * build;
    float slope = (hash(vec2(n, 15.0)) - 0.5) * 0.09 * h;
    float torso = limb(q, vec2(0.0, 0.0), vec2(0.0, 0.52 * h), 0.12 * h * build, 0.11 * h * build);
    torso = blend(torso, limb(q, vec2(-shoulder, 0.62 * h - slope), vec2(shoulder, 0.62 * h + slope),
                              0.085 * h, 0.085 * h), 0.14 * h);
    float d = blend(head, blend(neck, torso, 0.06 * h), 0.02 * h);
    for (int i = 0; i < 2; i++) {
        float side = float(i) * 2.0 - 1.0;
        float raised = step(0.62, hash(vec2(n, 16.0 + float(i))));
        vec2 from = vec2(side * shoulder, 0.62 * h + side * slope);
        float out_angle = mix(2.85, 0.95 - 0.55 * Kick, raised);      // from straight up
        float fore_angle = mix(3.0, 0.20 + 0.35 * hash(vec2(n, 18.0 + float(i))) - 0.25 * Kick, raised);
        vec2 elbow = from + 0.23 * h * vec2(side * sin(out_angle), cos(out_angle));
        vec2 hand = elbow + 0.23 * h * vec2(side * sin(fore_angle), cos(fore_angle));
        d = blend(d, min(limb(q, from, elbow, 0.052 * h, 0.034 * h), limb(q, elbow, hand, 0.034 * h, 0.026 * h)),
                  0.025 * h);
    }
    return d;
}

void main() {
    float asp = RENDERSIZE.x / RENDERSIZE.y;
    vec2 uv = isf_FragNormCoord;
    vec2 p = (uv - 0.5) * vec2(asp, 1.0);
    float variant = floor(Variant + 0.5);
    float drop = smoothstep(0.0, 0.8, Drop);
    float shut = smoothstep(0.0, 1.0, Tension);
    vec3 source = IMG_NORM_PIXEL(inputImage, uv).rgb;
    float matte;
    float rim = 0.0;
    vec3 wrap_light = vec3(0.0);                               // the picture's own channels, bent round an edge

    if (variant < 0.5) {
        vec2 centre = vec2(0.28 * sin(Beat / 32.0 * TAU), (ParamB - 0.5) * 0.6 + 0.07 * sin(Beat / 16.0 * TAU));
        float radius = mix(0.20, 0.62, ParamA) * (1.0 + 0.10 * Kick) * (1.0 - 0.7 * shut);
        float r = length((p - centre) * vec2(0.8, 1.0)) / radius;
        matte = 1.0 - smoothstep(0.35, 1.25, r);
        rim = bell((r - 1.05) * 24.0) * 0.12 * Snare;
    } else if (variant < 1.5) {
        float at = (ParamB - 0.5) * 0.7;
        float half_high = mix(mix(0.07, 0.32, ParamA), 0.004, shut) * (1.0 + 0.16 * Kick);
        float d = abs(p.y - at) - half_high;
        matte = fill(d, 0.015 * (1.0 - shut));
        rim = fill(abs(d) - 0.0015, 0.001) * exp(-p.x * p.x * 1.5) * (0.20 + 0.60 * Snare);
    } else if (variant < 2.5) {
        float spread = mix(0.6, 1.3, ParamB);
        float scale = mix(1.25, 0.75, ParamA);
        float d = 1.0e3;
        for (int i = 0; i < 7; i++) {
            float n = float(i) - 3.0;
            float x = n * 0.235 * spread + 0.04 * sin(Beat / 32.0 * TAU + n * 2.3) + 0.15 * (hash(vec2(n, 8.0)) - 0.5);
            float h = (0.27 + 0.30 * hash(vec2(n, 5.0))) * scale * (abs(n) < 0.5 ? 0.66 : 1.0) * (1.0 + 0.5 * shut);
            float jump = 0.035 * Kick * h * (0.3 + 1.4 * hash(vec2(n, 9.0)));
            vec2 q = p - vec2(x, -0.54 - 0.05 * hash(vec2(n, 6.0)) + jump);
            if (abs(q.x) < 0.75 * h) d = min(d, figure(q, h, n + 4.0));
        }
        matte = 1.0 - fill(d, 0.001);
        // back light catches the silhouettes: the picture's own light, pulled from just above the figure
        vec3 behind = IMG_NORM_PIXEL(inputImage, clamp(uv + vec2(0.0, 0.05), 0.0, 1.0)).rgb;
        float skin = exp(-max(d, 0.0) * 260.0) * step(0.0, d) * exp(-p.x * p.x * 4.0);
        rim = skin * (0.05 + 0.25 * Snare);
        wrap_light = behind * skin * 0.8;
        matte *= 1.0 - 0.75 * shut * smoothstep(0.1, 0.6, abs(p.x));
    } else {
        float scale = mix(0.8, 2.6, ParamB);
        vec2 q = p * scale + vec2(3.1, -Beat * 0.028);
        vec2 swirl = vec2(noise(q * 1.3 + Beat * 0.02), noise(q * 1.3 + 7.0 - Beat * 0.02)) - 0.5;
        q += swirl * (0.6 + 1.2 * Bass);
        float cloud = 0.72 * noise(q) + 0.22 * noise(q * 2.1 + 3.0) + 0.06 * noise(q * 4.3 + 9.0);
        float level = mix(0.68, 0.32, ParamA) + 0.22 * shut - 0.04 * Kick + 0.14 * smoothstep(0.25, 0.9, length(p * vec2(0.7, 1.0)));
        matte = smoothstep(level - 0.24, level + 0.24, cloud);
        rim = bell((cloud - level) * 7.0) * 0.10 * Snare * exp(-dot(p, p) * 2.0);
    }

    vec3 light = source * mix(matte, 1.0, drop);
    light += wrap_light * (1.0 - drop);
    light.g += rim * (1.0 - drop);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
