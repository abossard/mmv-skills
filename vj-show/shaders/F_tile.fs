/*{
  "ISFVSN": "2.0",
  "CREDIT": "mmv-skills",
  "DESCRIPTION": "Tile wall: many copies in one order. Variant: 0 one row of copies, the light walks along it, 1 wall of three rows with mirrored neighbours and dark gaps, 2 split: 2 by 2, then 4 by 4 and 8 by 8 during a build, 3 a pyramid of six whole copies, one, two and three. ParamA number of copies (0, 1), start split (2), copy size (3). ParamB light of the resting copies. Beat: the lit copy and the dark gaps move. Kick: the lit copy gets brighter. Snare: resting copies answer. Tension: the split gets finer (2), the lower rows of the pyramid go out (3). Drop: one picture, whole.",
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
  ]
}*/

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float aspect() { return RENDERSIZE.x / RENDERSIZE.y; }

vec3 picture(vec2 q) {
    vec2 uv = q / vec2(aspect(), 1.0) + 0.5;
    uv = 1.0 - abs(1.0 - mod(uv, 2.0));
    return IMG_NORM_PIXEL(inputImage, uv).rgb;
}

// 1 in the middle of a cell, fading to black before its border, so no cell ever shows as a box
float inside(vec2 local, vec2 size) {
    vec2 d = 0.5 * size - abs(local) - 0.003;
    float soft = 0.22 * min(size.x, size.y);
    return smoothstep(0.0, soft, d.x) * smoothstep(0.0, soft, d.y);
}

void main() {
    float asp = aspect();
    vec2 uv = isf_FragNormCoord;
    vec2 p = (uv - 0.5) * vec2(asp, 1.0);
    float variant = floor(Variant + 0.5);
    float rest = 0.22 + 0.62 * ParamB;
    vec3 light;

    if (variant < 0.5) {
        float count = 2.0 * floor(mix(1.0, 4.0, ParamA) + 0.5) + 1.0;
        float wide = asp / count;
        float column = floor(uv.x * count);
        float x = (fract(uv.x * count) - 0.5) * wide;
        float zoom = clamp(0.56 / wide, 1.0, 2.2);
        float side = 1.0 - 2.0 * mod(column, 2.0);
        float lit = 1.0 - min(abs(column - mod(floor(Beat), count)), 1.0);
        float level = mix(rest + 0.25 * Snare, 1.0 + 0.35 * Kick, lit);
        light = picture(vec2(x * side, p.y) * zoom) * level * inside(vec2(x, p.y), vec2(wide * 1.08, min(1.2, 1.15 / zoom)));
    } else if (variant < 1.5) {
        float rows = 3.0;
        float columns = 2.0 * floor(mix(1.0, 3.0, ParamA) + 0.5) + 1.0;
        vec2 size = vec2(asp / columns, 1.0 / rows);
        vec2 cell = floor(uv * vec2(columns, rows));
        vec2 local = (fract(uv * vec2(columns, rows)) - 0.5) * size;
        vec2 flip = 1.0 - 2.0 * mod(cell - vec2(0.5 * (columns - 1.0), 1.0), 2.0);
        float centre = 1.0 - min(length(cell - vec2(0.5 * (columns - 1.0), 1.0)), 1.0);
        float here = max(step(0.42 + 0.35 * Tension, hash(cell + floor(Beat / 4.0) * 5.0)), centre);
        float front = step(0.8, hash(cell + floor(Beat) * 3.0));
        float level = mix(rest + 0.3 * Snare * front, 1.0 + 0.3 * Kick, max(centre, front * 0.7));
        vec2 look = local * flip * clamp(0.62 / size.y, 1.0, 2.0);
        light = picture(look) * here * level * inside(local, size);
    } else if (variant < 2.5) {
        float start = floor(mix(0.0, 2.0, ParamA) + 0.5);     // 1, 2 or 4 copies across
        float finer = step(0.45, Tension) + step(0.80, Tension);
        float n = exp2(min(start + finer, 3.0));
        vec2 cell = floor(uv * n);
        vec2 local = fract(uv * n) - 0.5;
        vec2 flip = 1.0 - 2.0 * mod(cell, 2.0);
        float order = hash(cell + 3.0);
        float here = step(smoothstep(0.82, 1.0, Tension) * 0.9, order);
        float lit = 1.0 - step(0.30, abs(fract(order + floor(Beat) * 0.25) - 0.5) * 2.0);
        float level = n < 1.5 ? 1.0 : mix(rest + 0.3 * Snare, 1.0 + 0.3 * Kick, lit);
        light = picture(local * flip * vec2(asp, 1.0)) * here * level
            * (n < 1.5 ? 1.0 : inside(local * vec2(asp, 1.0) / n, vec2(asp, 1.0) / n));
    } else {
        float tall = mix(0.24, 0.32, ParamA);                 // height of one copy on screen
        vec2 size = vec2(min(tall * asp * 0.92, asp / 3.1), tall);
        float row = floor((0.5 * 3.0 * tall - p.y) / tall);   // 0 top, 2 bottom
        float x = p.x / size.x + 0.5 * row;
        float column = floor(x + 0.5);
        if (row >= 0.0 && row < 3.0 && column >= 0.0 && column <= row) {
            vec2 local = vec2((x - column) * size.x, p.y - (0.5 * 3.0 - row - 0.5) * tall);
            float number = 0.5 * row * (row + 1.0) + column;
            float lit = 1.0 - min(abs(number - mod(floor(Beat), 6.0)), 1.0);
            float level = mix(rest * 0.8 + 0.3 * Snare, 1.0 + 0.3 * Kick, max(lit, 1.0 - min(row, 1.0)));
            level *= 1.0 - 0.9 * smoothstep(0.0, 1.0, Tension * 2.4 - (2.0 - row));
            light = picture(local * 0.92 / tall) * level * inside(local, size);
        } else {
            light = vec3(0.0);
        }
    }

    float whole = smoothstep(0.25, 0.8, Drop);
    light = mix(light, picture(p), whole);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
