/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Fractal: a branching tree of light, each limb splitting in two at its own angle and length, that sways and pulses like a living vein system. Variant: 0 tree over its reflection, 1 six-arm crystal, 2 two trees reaching in from the sides, 3 a grove of three trees. ParamA branch spread, ParamB twig length. Beat: slow sway and breathing. Kick: a pulse of light runs from the trunk to the tips. Snare: the forks light in accent. Hat: single tips spark. Bass: the branches curl. Energy: soft aura around the limbs. Tension: the limbs close and stretch upward. Drop: the whole tree burns white.",
  "CATEGORIES": ["fractal"],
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
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.

#define TAU 6.2831853
#define LEVELS 9

float hash(float n) { return fract(sin(n * 78.233) * 43758.5453); }

vec2 turn(vec2 v, float angle) { return vec2(cos(angle) * v.x - sin(angle) * v.y, sin(angle) * v.x + cos(angle) * v.y); }

// The tree stands on (0,0) and grows along +y. `trunk` is the length of the first limb, `kind` picks its shape.
// The first two forks are walked as four own crowns, each with its own angles and lengths; inside a crown the
// forks fold with a lean and a skew. All of it is continuous and joined by max, so there are no seams.
vec3 tree(vec2 origin, float trunk, float aa, float kind) {
    float lift = smoothstep(0.0, 1.0, Tension);
    float spread = mix(0.34, 0.70, ParamA) * (1.0 - 0.55 * lift) + 0.03 * sin(Beat * TAU / 32.0);
    float ratio = mix(0.70, 0.79, ParamB);
    float pulse_at = (1.0 - clamp(Kick, 0.0, 1.0)) * float(LEVELS);
    float reach = 1.0 / (1.0 - ratio);                             // how far a limb and all its children can get
    if (length(origin - vec2(0.0, 2.2 * trunk)) > 1.25 * reach * trunk + 0.11) return vec3(0.0);
    float limb = 0.0, aura = 0.0, pulse = 0.0, fork = 1e3, core = 0.0, leaf = 0.0, spark = 0.0, halo = 0.0;

    for (int k = 0; k < 4; k++) {
        float crown = float(k);
        vec2 p = origin;
        float len = trunk * (1.0 + 0.03 * lift);
        float id = 1.0, own = kind;
        bool near = true;
        for (int i = 0; i < LEVELS; i++) {
            float level = float(i);
            // what is left of a crown that is far from the pixel adds nothing
            if (i >= 2 && length(p) > len * reach + 0.06) { near = false; break; }
            float along = clamp(p.y / len, 0.0, 1.0);
            float d = length(p - vec2(0.0, along * len));
            float width = max(aa * 0.55, 0.0072 * pow(0.70, level));
            float line = 1.0 - smoothstep(width - aa, width + aa, d);
            float dim = 1.0 - 0.055 * level;
            limb = max(limb, line * dim);
            aura = max(aura, exp(-d / (0.004 + 0.022 * pow(0.78, level))) * dim);
            float wave = exp(-pow((level + along - pulse_at) / 0.8, 2.0));
            pulse = max(pulse, (line + exp(-d / 0.008) * 0.45) * wave);
            core = max(core, line * step(level, 1.5));
            fork = min(fork, length(p - vec2(0.0, len)) + level * 0.0006);

            p.y -= len;
            float right, angle;
            float sway = 0.075 * sin(Beat * TAU / 16.0 + level * 1.1) * (level / float(LEVELS)) + Bass * 0.040 * level;
            if (i < 2) {
                right = i == 0 ? floor(crown / 2.0) : mod(crown, 2.0);
                id = id * 2.0 + right;
                own = own * 1.7 + id;
                angle = spread * (0.45 + 1.15 * hash(own + 0.11)) + sway * (right * 2.0 - 1.0);
                p = turn(p, right > 0.5 ? angle : -angle);
                len *= ratio * (0.78 + 0.42 * hash(own + 0.53));
            } else {
                p = turn(p, spread * 0.9 * (hash(own + level * 0.37) - 0.5));
                p /= 1.0 + 0.45 * (hash(own + level * 0.71) - 0.5) * clamp(p.x / len, -1.0, 1.0);
                right = step(0.0, p.x);
                id = id * 2.0 + right;
                p.x = abs(p.x);
                p = turn(p, spread * (0.80 + 0.45 * hash(own + level * 0.91)) + sway);
                len *= ratio * (0.88 + 0.24 * hash(own + level * 0.19));
            }
        }
        if (!near) continue;
        // leaves at the ends of the last limbs
        float tip = length(p);
        float here = exp(-pow(tip / max(0.0030, 1.1 * aa), 2.0));
        float flicker = step(0.86, hash(id + own + mod(floor(Beat * 2.0 + 0.5), 289.0) * 3.7)) * Hat;
        leaf = max(leaf, here);
        spark = max(spark, here * flicker);
        halo = max(halo, exp(-tip / 0.010) * flicker);
    }

    float node = exp(-pow(fork / max(0.0055, 1.4 * aa), 2.0));

    vec3 light;
    light.r = limb * (0.34 + 0.30 * core + 0.55 * Drop) + aura * (0.11 + 0.14 * Energy + 0.12 * Drop) + pulse * 0.95 + leaf * 0.28;
    light.g = node * (0.10 + 0.90 * Snare) + leaf * 0.22 + spark * 0.70 + halo * 0.45;
    light.b = pulse * 0.30 * Kick + spark * 0.9 + limb * Drop * 0.55 + node * Snare * 0.25;
    return light;
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    float variant = floor(Variant + 0.5);
    float breathe = 1.0 + 0.025 * sin(Beat * TAU / 16.0);
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    vec3 light;

    if (variant < 0.5) {
        float ground = -0.27;
        vec2 q = p - vec2(0.0, ground);
        if (q.y >= 0.0) {
            light = tree(q, 0.185 * breathe, px, 4.0);
        } else {
            vec2 mirrored = vec2(q.x + 0.004 * sin(q.y * 160.0 + Beat * TAU / 4.0) * (1.0 + Bass), -q.y * 1.7);
            vec3 image = tree(mirrored, 0.185 * breathe, px * 2.5, 4.0) * exp(q.y * 9.0) * 0.45;
            light = vec3((image.r + image.g) * 0.2, (image.r + image.g) * 0.85, image.b * 0.3);
        }
        light.g += (1.0 - smoothstep(0.0, 1.6 * px, abs(q.y))) * exp(-q.x * q.x * 7.0) * 0.45;
    } else if (variant < 1.5) {
        // six arms from the centre, each a mirrored tree
        float sector = TAU / 6.0;
        float a = atan(p.x, p.y) + Beat * TAU / 256.0;
        a = abs(mod(a + sector * 0.5, sector) - sector * 0.5);
        vec2 q = vec2(sin(a), cos(a)) * length(p);
        light = tree(q - vec2(0.0, 0.035), 0.115 * breathe, px, 2.0);
        float hub = abs(length(p) - 0.030);
        light.g += 1.0 - smoothstep(0.0012, 0.0012 + 1.5 * px, hub);
    } else if (variant < 2.5) {
        float half_width = aspect * 0.5;
        vec2 q = vec2(p.y + 0.02 * sin(Beat * TAU / 32.0) * sign(p.x), half_width - abs(p.x));
        light = tree(q, 0.180 * breathe * min(aspect / 1.778, 1.0), px, p.x < 0.0 ? 7.0 : 11.0);
    } else {
        // a grove: one large tree between two smaller ones that stand farther back
        float ground = -0.34;
        light = tree(p - vec2(0.0, ground), 0.175 * breathe, px, 4.0);
        vec2 side = vec2(p.x - sign(p.x) * min(0.62, aspect * 0.36), p.y - ground - 0.07);
        vec3 far = tree(side, 0.085 * breathe, px, p.x < 0.0 ? 9.0 : 13.0);
        light += vec3(far.r * 0.45, far.g * 0.4 + far.r * 0.16, far.b * 0.4) * (1.0 - clamp(light.r * 3.0, 0.0, 1.0));
        light.g += (1.0 - smoothstep(0.0, 1.6 * px, abs(p.y - ground))) * exp(-p.x * p.x * 2.0) * 0.45;
    }

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
