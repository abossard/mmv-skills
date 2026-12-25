/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field, tenderness: a flower seen so close that its petals are larger than the screen. Variant: 0 bloom, 1 rose, 2 water lily, 3 three vast veils. ParamA petal fullness, ParamB nearness. Beat: the rings turn against each other and breathe from the heart outward. Kick: the heart glows and the inner petals lift. Snare: the petal edges catch light. Hat: stamen tips glint (the veils of variant 3 have none). Bass: ruffle depth. Energy: edge translucency. Tension: the flower closes. Drop: it opens wide.",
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
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

void main() {
    float variant = floor(Variant + 0.5);
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(RENDERSIZE.x / RENDERSIZE.y, 1.0);
    float zoom = mix(1.22, 0.78, ParamB);

    float petals = 5.0, broad = 0.46, notch = 0.09, twist = 0.0, size = 1.0;
    vec2 heart = vec2(0.30, -0.10);
    if (variant > 2.5) { petals = 3.0; broad = 0.50; notch = 0.0; heart = vec2(-0.45, -0.35); size = 1.25; }
    else if (variant > 1.5) { petals = 7.0; broad = 0.23; notch = -0.10; heart = vec2(0.0, -0.50); }
    else if (variant > 0.5) { petals = 4.0; broad = 0.62; notch = 0.03; heart = vec2(-0.18, 0.02); twist = 0.55; }

    vec2 from_heart = p * zoom - heart;
    float radius = length(from_heart);
    float aa = 1.2 * px * zoom;
    float open = (1.0 + 0.22 * Drop) * (1.0 - 0.22 * Tension);
    vec2 sun = vec2(cos(Beat * TAU / 64.0 + 2.2), sin(Beat * TAU / 64.0 + 2.2));

    // the deepest layer: the soft inside of a bloom behind this one
    float mist = noise(p * 1.7 + vec2(Beat * 0.011, -Beat * 0.007));
    vec3 light = vec3(0.10 + 0.14 * mist, 0.16 * (1.0 - mist), 0.0);

    for (int i = 0; i < 7; i++) {
        float ring = float(i);
        float reach = size * 1.95 * pow(0.70, ring) * open
            * (1.0 + 0.035 * sin(Beat * TAU / 16.0 - ring * 0.8) + 0.018 * Kick * smoothstep(2.0, 6.0, ring));
        float turn = ring * (2.3999 / petals + twist) + (mod(ring, 2.0) * 2.0 - 1.0) * Beat * TAU / 256.0
            + 0.05 * sin(Beat * TAU / 32.0 + ring) + Tension * ring * 0.12;
        for (int k = 0; k < 7; k++) {
            if (float(k) >= petals) break;
            float angle = turn + float(k) * TAU / petals;
            vec2 axis = vec2(cos(angle), sin(angle));
            vec2 local = vec2(dot(from_heart, axis), dot(from_heart, vec2(-axis.y, axis.x)));
            float t = local.x / reach;                                  // 0 at the heart, 1 at the tip
            if (t < -0.25 || t > 1.45) continue;
            float wide = reach * broad * mix(0.35, 1.12, smoothstep(0.0, 0.8, t)) * mix(0.82, 1.18, ParamA);
            vec2 q = vec2((local.x - reach * 0.53) / (reach * 0.53), local.y / wide);
            float rad = length(q);
            if (rad > 1.38) continue;
            float seed = ring * 7.0 + float(k) * 2.3;
            float ruffle = 0.0;
            if (rad > 0.7) {                                         // only the outline is ruffled
                float around = atan(q.y, q.x);
                ruffle = (0.022 + 0.045 * Bass) * sin(around * 7.0 + seed + sin(Beat * TAU / 16.0))
                    + 0.018 * sin(around * 13.0 - seed * 2.0)
                    - notch * exp(-around * around * 22.0);
            }
            float d = (rad - 1.0 - ruffle) * min(wide, reach * 0.53);
            float cover = 1.0 - smoothstep(-aa, aa, d);

            // the petal shades what lies under it
            light.rg *= 1.0 - 0.50 * exp(-max(d, 0.0) / (0.012 + 0.045 * reach)) * (1.0 - cover);
            if (cover <= 0.0) continue;

            float side = dot(vec2(-axis.y, axis.x), sun);               // which flank the light reaches
            float across = clamp(q.y, -1.0, 1.0);
            float level = mix(0.035, 0.30, smoothstep(0.05, 1.05, t));
            level *= 1.0 + 0.55 * across * side + 0.20 * dot(axis, sun);
            level *= 1.0 - 0.28 * exp(-across * across * 24.0) * (1.0 - smoothstep(0.3, 0.9, t));   // midrib

            // veins that fan out from the heart, gone before they get finer than a few pixels
            float fan = local.y / (wide + 0.02) * 31.0 + 3.0 * noise(vec2(t * 5.0, seed + local.y * 6.0)) + seed;
            float fine = 1.0 - smoothstep(0.8, 2.4, fwidth(fan));
            float hair = 1.0 - smoothstep(0.8, 2.4, fwidth(fan * 2.7));
            float vein = sin(fan) * 0.55 + sin(fan * 0.37 + t * 3.0) * 0.45;
            level *= 1.0 + (0.09 * vein * fine + 0.055 * sin(fan * 2.7 + t * 14.0) * hair)
                * smoothstep(0.2, 0.7, t) * (1.0 - 0.5 * smoothstep(0.7, 1.1, t));
            level *= 0.90 + 0.20 * noise(vec2(local.x * 9.0 + seed, local.y * 9.0));               // velvet

            float inside = max(-d, 0.0);
            float edge = exp(-inside / (0.006 + 0.022 * reach)) * smoothstep(0.25, 0.75, t);
            float line = exp(-inside / (0.0022 + 1.5 * px));
            float lit = 0.55 + 0.45 * clamp(side * sign(across) + 0.3, 0.0, 1.0);
            level += edge * lit * (0.12 + 0.12 * Energy + 0.22 * Snare * step(0.5, mod(ring + floor(Beat / 4.0), 2.0)));
            float hue = clamp(mix(0.92, 0.04, smoothstep(0.15, 0.85, t)) + 0.16 * mod(ring, 2.0), 0.0, 1.0);
            vec3 petal = vec3(level * (1.0 - hue), level * hue, line * lit * smoothstep(0.35, 0.9, t) * 0.14);

            light = mix(light, petal, cover);
        }
    }

    // the heart: a warm hollow with fine stamens
    float glow = exp(-radius * radius / 0.016);
    light.g += glow * (0.12 + 0.20 * Kick + 0.20 * Drop);
    light.r += exp(-radius * radius / 0.20) * (0.04 + 0.07 * Kick);
    if (variant < 2.5 && radius < 0.22) {
        for (int i = 0; i < 26; i++) {
            float n = float(i);
            float a = n * 2.3999 + 0.20 * sin(Beat * TAU / 16.0 + n) + Beat * TAU / 256.0;
            float len = (0.045 + 0.085 * hash(vec2(n, 3.0))) * open;
            vec2 tip = len * vec2(cos(a), sin(a));
            vec2 bend = vec2(-tip.y, tip.x) * 0.22 * (hash(vec2(n, 7.0)) - 0.5);
            float h = clamp(dot(from_heart, tip) / (len * len), 0.0, 1.0);
            float stalk = length(from_heart - tip * h - bend * sin(h * 3.14159));
            float thread = smoothstep(0.0012 + aa, 0.0012 - aa, stalk) * smoothstep(0.1, 0.5, h);
            light = mix(light, vec3(0.34, 0.14, 0.04), thread * 0.55);
            vec2 to = from_heart - tip;
            vec2 along = vec2(dot(to, normalize(tip)), dot(to, vec2(-tip.y, tip.x) / len));
            float d = (length(along / vec2(1.7, 1.0)) - 0.0045 - 0.002 * hash(vec2(n, 11.0)));
            float wink = Hat * step(0.66, hash(vec2(n, floor(Beat) + 5.0)));
            light = mix(light, vec3(0.40, 0.10, 0.08 + 0.55 * wink), smoothstep(aa, -aa, d));
            light.rb += vec2(0.035, 0.05 * wink) * exp(-dot(to, to) / 0.00018);
        }
    }

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
