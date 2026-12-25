/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Fractal: a standing block sculpture that splits into ever smaller blocks, each block its own depth with side faces seen from above, lit like projection mapping over its own dim reflection. Variant: 0 wide monument, 1 skyline of slabs, 2 mirrored temple, 3 two portrait monoliths. ParamA depth of splitting, ParamB how uneven the splits are. Beat: splits slide to new places every four beats, the lit faces walk each beat. Kick: the chosen faces flash. Snare: all block edges light. Hat: corner points spark. Bass: the joints between blocks open. Energy: faint light inside the dark faces. Tension: one more level of splitting at a time. Drop: the blocks push apart and burn white at the edges.",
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
#define LEVELS 8

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

// One sculpture: centre at (0,0), outer half size `half_size`. `aa` is the pixel size.
vec3 sculpture(vec2 p, vec2 half_size, float aa, float family, vec2 eye) {
    float lift = smoothstep(0.0, 1.0, Tension);
    float depth = mix(3.0, 5.0, ParamA) + 3.0 * lift;
    float chapter = floor(Beat / 4.0);
    float slide = smoothstep(0.0, 1.0, clamp(mod(Beat, 4.0), 0.0, 1.0));
    float unevenness = mix(0.14, 0.60, ParamB);
    float skyline = step(0.5, family) * step(family, 1.5);

    vec2 low = -half_size, high = half_size;
    float id = 1.0, cut = 0.0;
    float opened = 1.0;                                             // 0..1 while the newest joint opens
    for (int i = 0; i < LEVELS; i++) {
        float level = float(i);
        if (level >= depth) break;
        vec2 size = high - low;
        if (i > 2 && hash(vec2(id, 7.0 + family)) < 0.22) break;            // some blocks stay large
        float ratio = mix(hash(vec2(id, mod(chapter - 1.0, 289.0))), hash(vec2(id, mod(chapter, 289.0))), slide);
        ratio = 0.5 + (ratio - 0.5) * unevenness;
        bool across = mod(level + step(2.5, family), 2.0) < 0.5;   // fixed, so sliding splits never jump
        if (skyline > 0.5) across = i < 3;
        opened = clamp(depth - level, 0.0, 1.0);
        cut = level;
        if (across) {
            float at = mix(low.x, high.x, ratio);
            if (p.x < at) { high.x = at; id = id * 2.0; } else { low.x = at; id = id * 2.0 + 1.0; }
        } else {
            float at = mix(low.y, high.y, ratio);
            if (p.y < at) { high.y = at; id = id * 2.0; } else { low.y = at; id = id * 2.0 + 1.0; }
        }
    }

    // carve the outline: blocks on the sides and the top may be missing
    float outer = step(half_size.y - 0.001, high.y) + step(low.x, -half_size.x + 0.001) + step(half_size.x - 0.001, high.x);
    float missing = step(0.5, outer) * step(hash(vec2(floor(id), 3.0 + family)), family > 2.5 ? 0.12 : 0.34)
        * step(-half_size.y + 0.05, low.y);

    float joint = (0.0022 + 0.0075 * Bass + 0.012 * Drop) * (cut < 3.0 ? 1.6 : 1.0) * opened + 0.0012;
    vec2 centre = 0.5 * (low + high);
    vec2 reach = max(0.5 * (high - low) - joint, vec2(0.001));

    // each block stands out by its own amount: the front face moves away from the eye and shows two sides
    float height = hash(vec2(id, 29.0));
    vec2 o = (centre - eye) * (0.03 + 0.20 * height * height) * (1.0 + 0.3 * lift + 0.4 * Drop);
    o = clamp(o, -min(reach * 0.8, vec2(0.065)), min(reach * 0.8, vec2(0.065)));
    o = mix(vec2(0.0008), vec2(-0.0008), step(o, vec2(0.0))) + o;
    vec2 turn = sign(o), lean = abs(o);
    vec2 front = reach - 0.5 * lean;                                // half size of the front face
    vec2 q = p - centre - 0.5 * o;
    vec2 d2 = abs(q) - front;
    float d = max(d2.x, d2.y);
    float inside = clamp(0.5 - d / aa, 0.0, 1.0);
    vec2 uv = q / front;                                            // -1..1 across the face

    // the outline of the whole box is a hexagon: the cell rectangle without two corners
    vec2 past = -turn * q - front;                                  // beyond the front face, toward the eye
    vec2 whole = abs(p - centre) - reach;
    float cut_a = (past.x * lean.y - past.y * lean.x - 2.0 * front.y * lean.x) / length(o);
    float cut_b = (past.y * lean.x - past.x * lean.y - 2.0 * front.x * lean.y) / length(o);
    float box = clamp(0.5 - max(max(whole.x, whole.y), max(cut_a, cut_b)) / aa, 0.0, 1.0);
    vec2 back = past / lean;                                        // 0 at the front, 1 at the wall
    float flank = step(back.y, back.x);                             // 1 left or right face, 0 top or bottom
    float side = max(box - inside, 0.0) * (1.0 - 0.65 * clamp(max(back.x, back.y), 0.0, 1.0));

    float seed = hash(vec2(id, 11.0));
    float walk = hash(vec2(id, mod(floor(Beat), 289.0) + 23.0));
    float chosen = step(0.88, walk);
    float steady = step(0.84, seed);

    // bevel: the edge facing the light (up and left) is bright, the far edge is dim
    float line = inside * clamp((d + max(1.6 * aa, 0.0022)) / aa + 0.5, 0.0, 1.0);
    float facing = d2.x > d2.y ? (q.x < 0.0 ? 0.8 : 0.3) : (q.y > 0.0 ? 1.0 : 0.22);

    float shade = 0.5 + 0.5 * (uv.y * 0.8 - uv.x * 0.35);
    float face = inside * (0.20 + 0.80 * shade * shade);

    vec3 light = vec3(0.0);
    light.r += line * facing * (0.26 + 0.85 * Snare + 0.45 * Drop);
    light.r += face * (steady * 0.26 + chosen * (0.08 + 0.80 * Kick));
    light.r += face * (0.012 + 0.04 * Energy) * seed;
    light.g += face * step(0.93, hash(vec2(id, mod(floor(Beat / 2.0), 289.0)))) * 0.40;
    light.g += line * step(0.7, hash(vec2(id, 5.0))) * facing * (0.12 + 0.55 * Snare);
    light.b += face * chosen * Kick * 0.18 + line * facing * (Drop * 0.65 + Snare * 0.12);

    // the sides: a lit top ledge in the main colour, the flanks in the accent
    float ledge = turn.y < 0.0 ? 1.0 : 0.35;
    float lamp = 1.0 + 0.9 * steady + 0.8 * chosen * Kick;
    light.r += side * (1.0 - flank) * ledge * (0.17 + 0.08 * Energy) * lamp;
    light.g += side * flank * (turn.x > 0.0 ? 0.30 : 0.17) * lamp;

    // hatched faces: a few blocks carry fine slats
    float slats = smoothstep(0.55, 0.75, sin(q.y * TAU / 0.018));
    light.r += inside * step(0.86, hash(vec2(id, 17.0))) * slats * 0.16 * shade;

    float corner = length(abs(q) - front);
    float spark = step(0.70, hash(vec2(id, mod(floor(Beat * 2.0 + 0.5), 289.0) + 41.0))) * Hat;
    light.b += exp(-pow(corner / 0.0062, 2.0)) * spark * 1.1;
    light.g += exp(-corner / 0.012) * spark * 0.35;

    float bounds = step(abs(p.x), half_size.x) * step(abs(p.y), half_size.y);
    return light * bounds * (1.0 - missing);
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    float variant = floor(Variant + 0.5);
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float push = 1.0 + 0.05 * Drop + 0.012 * sin(Beat * TAU / 16.0);
    float ground = -0.30;

    vec2 half_size = vec2(0.50, 0.33);
    float centre_x = 0.0;
    if (variant > 0.5 && variant < 1.5) half_size = vec2(min(0.76, aspect * 0.44), 0.27);
    else if (variant > 1.5 && variant < 2.5) half_size = vec2(0.34, 0.34);
    else if (variant > 2.5) { half_size = vec2(0.17, 0.36); centre_x = min(0.36, aspect * 0.21); }

    bool below = p.y < ground;
    vec2 q = p;
    if (below) q = vec2(p.x + 0.003 * sin(p.y * 190.0 + Beat * TAU / 4.0), 2.0 * ground - p.y);
    float aa = below ? px * 4.0 : px;

    vec2 local = (q - vec2(0.0, ground + half_size.y * push)) / push;
    float family = variant;
    if (variant > 1.5 && variant < 2.5) {
        // the temple: a mirrored pair of halves that step down to both sides
        local.x = abs(local.x) - half_size.x;
        float stair = floor((local.x + half_size.x) / (half_size.x * 0.5));
        if (local.y > half_size.y - 0.14 * max(stair - 1.0, 0.0)) local.y += 10.0;
    } else if (variant > 2.5) {
        family += step(0.0, local.x) * 0.25;
        local.x = abs(local.x) - centre_x;
    }
    float middle = variant > 2.5 ? -centre_x : variant > 1.5 ? -half_size.x : 0.0;   // the screen centre, in local x
    vec3 light = sculpture(local, half_size, aa / push, family, vec2(middle, half_size.y + 0.20));

    if (below) {
        float fade = exp((p.y - ground) * 11.0) * 0.55;
        float amount = (light.r + light.g + light.b) * fade;
        light = vec3(amount * 0.25, amount * 0.75, 0.0);
    }
    light.g += (1.0 - smoothstep(0.0, 1.6 * px, abs(p.y - ground))) * exp(-p.x * p.x * 2.2) * 0.45;

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
