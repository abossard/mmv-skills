/*{
  "ISFVSN": "2.0",
  "CREDIT": "mmv-skills",
  "DESCRIPTION": "Portal: the picture is behind a doorway. Variant: 0 arched door with a floor reflection, 1 a corridor of black door frames that hide the picture and move out one step every 8 beats, 2 triangle gate, 3 a tall tapered cleft between two thick slabs. ParamA portal size, ParamB frame light. Beat: frames move. Bass: halo round the cleft (3). Kick: the portal opens a little. Snare: frame light. Tension: the portal narrows. Drop: it grows past the screen.",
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

float fill(float d) { float aa = 0.8 / RENDERSIZE.y; return 1.0 - smoothstep(-aa, aa, d); }
float line(float d) { return 1.0 - smoothstep(0.0, max(0.0028, 1.9 / RENDERSIZE.y), abs(d)); }
float boxDistance(vec2 q, vec2 half_size) {
    vec2 d = abs(q) - half_size;
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

// a tapered opening from floor to lintel, `half` wide at mid height
float cleft(vec2 q, float half_wide, float low, float high) {
    float wide = half_wide * mix(1.45, 0.55, clamp((q.y - low) / (high - low), 0.0, 1.0));
    return max(abs(q.x) - wide, max(q.y - high, low - q.y));
}

// floor at y = 0, straight sides up to the spring of a round arch
float door(vec2 q, float half_wide, float spring) {
    float d = q.y > spring ? length(q - vec2(0.0, spring)) - half_wide : abs(q.x) - half_wide;
    return max(d, -q.y);
}

void main() {
    float asp = RENDERSIZE.x / RENDERSIZE.y;
    vec2 uv = isf_FragNormCoord;
    vec2 p = (uv - 0.5) * vec2(asp, 1.0);
    float variant = floor(Variant + 0.5);
    float drop = smoothstep(0.0, 0.8, Drop);
    float shut = smoothstep(0.0, 1.0, Tension);
    float size = mix(0.26, 0.50, ParamA) * (1.0 + 0.05 * Kick);
    float frame = (0.10 + 0.35 * ParamB + 0.55 * Snare) * (1.0 - drop);
    vec3 source = IMG_NORM_PIXEL(inputImage, uv).rgb;
    vec3 light;

    if (variant < 0.5) {
        float floor_y = -0.34;
        float half_wide = size * (1.0 - 0.75 * shut) + 2.0 * drop;
        float spring = size * 1.25 + 0.02 + drop;
        vec2 q = vec2(p.x, p.y - floor_y);
        float d = mix(door(q, half_wide, spring), -1.0, drop);
        light = source * fill(d);
        light.r += line(d) * frame * step(0.0, q.y);
        light.g += line(d - 0.045) * frame * 0.6 * step(0.0, q.y);
        float below = -q.y;
        if (below > 0.0) {
            vec2 m = vec2(p.x + 0.006 * sin(below * 90.0 + Beat * TAU / 4.0), floor_y + below * 1.6);
            float md = door(vec2(m.x, m.y - floor_y), half_wide, spring);
            vec3 image = IMG_NORM_PIXEL(inputImage, clamp(m / vec2(asp, 1.0) + 0.5, 0.0, 1.0)).rgb;
            light += image * fill(md) * 0.35 * exp(-below * 9.0) * (1.0 - drop);
        }
    } else if (variant < 1.5) {
        // door frames standing on a floor: the far end is above the middle, the floor side is close
        vec2 q = vec2(abs(p.x) * 1.15, p.y + 0.06);
        float tall = q.y > 0.0 ? q.y : -q.y * 1.5;
        float m = max(max(q.x, tall), 1.0e-4);
        float level = log(m / (size * 0.55)) / log(1.42);
        float phase = level - (floor(Beat / 8.0) - 1.0 + smoothstep(0.0, 1.0, min(fract(Beat / 8.0) * 4.0, 1.0)));
        float aa = 1.0 / (RENDERSIZE.y * m * log(1.42));
        float part = fract(phase);                             // 0..1 outward through one gap and one frame
        float frame_part = smoothstep(0.46 - aa, 0.46 + aa, part) * (1.0 - smoothstep(1.0 - 2.0 * aa, 1.0, part));
        float core = 1.0 - smoothstep(-aa, aa, level);
        float deep = 0.3 + 0.7 * exp(-max(level, 0.0) * 0.45);    // the gaps get darker toward the viewer
        float matte = max(core, (1.0 - frame_part) * deep * (1.0 - shut));
        light = source * mix(matte, 1.0, drop);
        // the frames are solid: only a soft lip of light on the side that faces the far end
        float lip = frame_part * exp(-max(part - 0.46, 0.0) * 14.0) * step(-q.x * 0.66, q.y) * (1.0 - core) * deep;
        light.r += lip * frame * 0.75;
        light.g += lip * frame * 0.18;
    } else if (variant < 2.5) {
        float r = size * (0.92 - 0.6 * shut) + 2.2 * drop;
        vec2 q = p - vec2(0.0, -0.06);
        float d = max(-q.y - r * 0.62, max(dot(q, vec2(0.866, 0.5)), dot(q, vec2(-0.866, 0.5))) - r * 0.62);
        light = source * fill(d);
        light.r += line(d) * frame;
        light.g += (line(d - 0.05) * 0.55 + line(d - 0.13) * 0.25) * frame;
    } else {
        float half_wide = size * 0.66 * (1.0 - 0.75 * shut) + 2.2 * drop;
        float low = -0.38 - drop, high = 0.38 + drop;
        vec2 far_end = vec2(0.0, -0.08);
        float outer = cleft(p, half_wide, low, high);
        float inner = cleft(far_end + (p - far_end) / 0.80, half_wide, low, high) * 0.80;
        float through = fill(inner);
        float jamb = fill(outer) * (1.0 - through);
        light = source * max(through, jamb * 0.16);
        // the thickness of the slabs: their inner faces catch light from the far side
        light.r += jamb * exp(-max(inner, 0.0) * 30.0) * frame * 0.55;
        light.g += jamb * exp(min(outer, 0.0) * 40.0) * frame * 0.35;
        light.r += line(inner) * frame * 0.8;
        light.g += exp(-max(outer, 0.0) * 18.0) * step(0.0, outer) * (0.04 + 0.14 * Bass) * frame;
    }

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
