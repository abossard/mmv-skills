/*{
  "ISFVSN": "2.0",
  "CREDIT": "mmv-skills",
  "DESCRIPTION": "Slice: cuts the picture into strips and moves them in time or space. Variant: 0 rows that shear sideways, 1 slit-scan wings that carry the past of two columns outward, 2 two columns that trail short fading streaks outward, 3 vertical slices stepped up and down. ParamA strip size (live width in 1, stretch start in 2), ParamB how far strips move (wing speed in 1). Beat: the pattern steps, the wings travel. Hat: rows shear. Snare: a wide band jumps, the slices jump. Kick: chosen bands light up (0), wing light (1), the live middle widens (2), chosen slices light up (3). Tension: the live part gets narrow. Drop: the picture is whole again.",
  "CATEGORIES": ["modify"],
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
  ],
  "PASSES": [
    {"TARGET": "past", "PERSISTENT": true, "FLOAT": true},
    {"TARGET": "clock", "PERSISTENT": true, "WIDTH": "1", "HEIGHT": "1"},
    {}
  ]
}*/

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

vec3 picture(vec2 uv) {
    uv = 1.0 - abs(1.0 - mod(uv, 2.0));
    return IMG_NORM_PIXEL(inputImage, uv).rgb;
}

float passed() {
    vec2 stored = IMG_NORM_PIXEL(clock, vec2(0.5)).rg;
    float step_beats = fract(fract(Beat) - stored.r - stored.g / 255.0);
    if (step_beats > 0.5) step_beats = 0.0;
    return max(step_beats, TIMEDELTA * 0.5);
}

void main() {
    float asp = RENDERSIZE.x / RENDERSIZE.y;
    vec2 uv = isf_FragNormCoord;
    vec2 p = (uv - 0.5) * vec2(asp, 1.0);
    float variant = floor(Variant + 0.5);
    float shut = smoothstep(0.0, 1.0, Tension);
    float live = mix(0.06, 0.45, ParamA) * (1.0 - 0.75 * shut);       // half width of the live middle in variant 1
    live = mix(live, asp, smoothstep(0.0, 0.5, Drop));

    if (PASSINDEX == 1) {
        float scaled = fract(Beat) * 255.0;
        gl_FragColor = vec4(floor(scaled) / 255.0, fract(scaled), 0.0, 1.0);
        return;
    }
    if (PASSINDEX == 0) {
        // the past runs in every variant, so a change to variant 1 starts with full wings
        vec3 c = picture(uv);
        if (abs(p.x) > live) {
            float move = passed() * mix(0.15, 0.60, ParamB);
            float from = p.x - sign(p.x) * min(move, abs(p.x) - live);
            c = IMG_NORM_PIXEL(past, vec2(from / asp + 0.5, uv.y)).rgb;
            if (FRAMEINDEX < 1) c = vec3(0.0);
        }
        gl_FragColor = vec4(c, 1.0);
        return;
    }

    float whole = smoothstep(0.0, 0.8, Drop);
    vec3 light;

    if (variant < 0.5) {
        float pitch = mix(0.11, 0.022, ParamA);
        float row = floor(p.y / pitch);
        float pick = hash(vec2(row, floor(Beat)));
        float fine = step(0.62, pick) * (hash(vec2(row, floor(Beat * 2.0))) - 0.5) * (0.10 + 0.30 * Hat);
        float band = floor(p.y / 0.19 + 0.3);
        float wide = step(0.6, hash(vec2(band, floor(Beat) + 3.0))) * (hash(vec2(band, 9.0)) - 0.5) * 0.45 * Snare;
        float shift = (fine * 2.0 * ParamB + wide) * (1.0 - whole);
        light = picture(uv + vec2(shift / asp, 0.0));
        float struck = step(0.55, hash(vec2(band, floor(Beat) + 11.0)));
        light *= 1.0 + Kick * (1.3 * struck - 0.35) * (1.0 - whole);
    } else if (variant < 1.5) {
        float outside = max(abs(p.x) - live, 0.0);
        light = IMG_NORM_PIXEL(past, uv).rgb;
        if (outside > 0.0) light *= (0.50 + 0.80 * Kick) * exp(-outside * 3.2);     // the past fades out before the edge
        float edge = 1.0 - smoothstep(0.0, max(0.002, 1.4 / RENDERSIZE.y), abs(abs(p.x) - live));
        light.g += edge * 0.14 * exp(-p.y * p.y * 9.0) * (1.0 - whole);
    } else if (variant < 2.5) {
        float from = mix(0.55, 0.12, ParamA) * (1.0 - 0.65 * shut) + 0.04 * Snare + 0.16 * Kick + 0.02 * sin(Beat * 0.785398);
        from = mix(from, asp, whole);
        float outside = max(abs(p.x) - from, 0.0);
        float x = sign(p.x) * min(abs(p.x), from);
        light = picture(vec2(x / asp + 0.5, uv.y));
        if (outside > 0.0) {
            light *= 0.7 * exp(-outside / mix(0.05, 0.22, ParamB));
        }
    } else {
        float pitch = mix(0.07, 0.26, ParamA);
        float column = floor(p.x / pitch + 0.5);
        float local = fract(p.x / pitch + 0.5);
        float bar = Beat / 2.0;
        float ease = smoothstep(0.0, 1.0, min(fract(bar) * 4.0, 1.0));
        float offset = mix(hash(vec2(column, floor(bar) - 1.0)), hash(vec2(column, floor(bar))), ease) - 0.5;
        offset *= (0.05 + 0.20 * ParamB + 0.22 * Snare + 0.2 * shut) * (1.0 - whole);
        float aa = 1.2 / (RENDERSIZE.y * pitch);
        float gutter = smoothstep(0.035 - aa, 0.035 + aa, min(local, 1.0 - local));
        light = picture(uv + vec2(0.0, offset)) * mix(gutter, 1.0, whole);
        float struck = step(0.6, hash(vec2(column, floor(Beat) + 7.0)));
        light *= 1.0 + Kick * (1.3 * struck - 0.35) * (1.0 - whole);
    }

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
