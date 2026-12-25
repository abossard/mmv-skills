/*{
  "ISFVSN": "2.0",
  "CREDIT": "mmv-skills",
  "DESCRIPTION": "Iris: one opening onto the picture. Variant: 0 soft round lens with a thin ring, 1 six-blade camera diaphragm that turns, 2 eye slit with two lids, 3 cone of light from one point above that swings over 32 beats. ParamA opening size, ParamB height of the centre (0 to 2), sideways place of the light point (3). Beat: blades turn, cone swings. Kick: the opening widens. Snare: ring and lid light. Bass: edge softness (0). Tension: the iris closes. Drop: it opens past the screen.",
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

float fill(float d, float soft) { float aa = 0.8 / RENDERSIZE.y + soft; return 1.0 - smoothstep(-aa, aa, d); }
float line(float d) { return 1.0 - smoothstep(0.0, max(0.0024, 1.7 / RENDERSIZE.y), abs(d)); }

void main() {
    float asp = RENDERSIZE.x / RENDERSIZE.y;
    vec2 uv = isf_FragNormCoord;
    vec2 p = (uv - 0.5) * vec2(asp, 1.0);
    float variant = floor(Variant + 0.5);
    float drop = smoothstep(0.0, 0.8, Drop);
    float shut = smoothstep(0.0, 1.0, Tension);
    float radius = mix(0.22, 0.56, ParamA) * (1.0 + 0.09 * Kick) * (1.0 - 0.82 * shut);
    radius = mix(radius, 1.35, drop);
    vec2 q = p - vec2(0.0, (ParamB - 0.5) * 0.6);
    float matte;
    float ring;

    if (variant < 0.5) {
        float d = length(q) - radius;
        matte = fill(d, (0.012 + 0.07 * Bass) * radius * 2.0);
        ring = line(d - 0.035) * (0.12 + 0.60 * Snare);
    } else if (variant < 1.5) {
        float turn = Beat / 64.0 * TAU + 0.5 * shut;
        float d = -1.0e3;
        float seam = 1.0e3;
        for (int i = 0; i < 6; i++) {
            float a = turn + float(i) * TAU / 6.0;
            vec2 n = vec2(cos(a), sin(a));
            d = max(d, dot(q, n) - radius);
            // each blade edge runs on past its corner, as on a real diaphragm
            vec2 t = vec2(-n.y, n.x);
            float along = dot(q, t);
            if (along > 0.0) seam = min(seam, abs(dot(q, n) - radius) + 0.5 * step(radius * 1.9, along));
        }
        matte = fill(d, 0.0);
        ring = line(d) * (0.14 + 0.60 * Snare) + line(seam) * step(0.0, d) * 0.28 * exp(-max(d, 0.0) * 5.0);
    } else if (variant < 2.5) {
        float half_wide = mix(0.45, 0.85, ParamA) * (1.0 + 0.04 * Kick);
        float lid = mix(radius * 0.72 * (1.0 - 0.45 * shut), 0.9, drop);
        float x = q.x / mix(half_wide, 3.0, drop);
        float shape = lid * max(1.0 - x * x, 0.0);
        float d = max(abs(q.y) - shape, (abs(x) - 1.0) * 0.5);
        matte = fill(d, 0.004);
        ring = line(d) * (0.16 + 0.60 * Snare);
    } else {
        vec2 source = vec2((ParamB - 0.5) * 1.5, 0.68);
        vec2 v = p - source;
        float swing = 0.34 * sin(Beat / 32.0 * TAU) * (1.0 - shut) - atan(source.x, source.y + 0.1);
        float a = atan(v.x, -v.y) - swing;
        float wide = mix(0.18, 0.55, ParamA) * (1.0 + 0.12 * Kick) * (1.0 - 0.8 * shut);
        wide = mix(wide, 2.5, drop);
        float d = (abs(a) - wide) * length(v);
        matte = fill(d, 0.012 + 0.05 * length(v)) * mix(1.15 - 0.3 * smoothstep(0.3, 1.5, length(v)), 1.0, drop);
        ring = fill(d, 0.03) * exp(-length(v) * 3.0) * (0.20 + 0.5 * Snare);
    }

    vec3 light = IMG_NORM_PIXEL(inputImage, uv).rgb * matte;
    light.g += ring * (1.0 - drop);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
