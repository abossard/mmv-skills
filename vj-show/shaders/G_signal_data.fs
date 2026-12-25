/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Signal: every quarter beat of sound becomes one row of code; rows step a whole row at a time away from a still reading line. Variant: 0 two columns, 1 one long barcode strip with time from left to right, 2 a page of code written left to right, one line for each bar, with a cursor, 3 floor and ceiling of code running into the distance. ParamA code grain, ParamB width. Beat: rows advance. Kick: full dense rows. Snare: accent rows. Hat: white bits flip in the newest rows. Bass: row length. Energy: how long old rows stay. Tension: finer and faster code, near dark before the drop. Drop: rows stretch to the screen edges, white head.",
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
// memory holds one texel per quarter beat: r kick, g snare, b bass, a the step it belongs to.

#define SLOTS 128.0
#define RATE 4.0

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

vec4 slot(float s) { return IMG_NORM_PIXEL(memory, vec2((mod(s, SLOTS) + 0.5) / SLOTS, 0.5)); }

// the sound k steps ago
vec3 heard(float k) {
    float s = floor(Beat * RATE) - k;
    vec4 h = slot(s);
    vec3 sound = h.rgb * step(abs(h.a - mod(s, 512.0)), 0.5);
    if (k < 0.5) sound = max(sound, vec3(Kick, Snare, Bass));
    return sound;
}

// 1 inside a bar that is centred on 0.5 of a cell of size pitch, f 0..1
float bar(float f, float fill, float pitch, float px) {
    return 1.0 - smoothstep(fill * 0.5 * pitch - px * 0.7, fill * 0.5 * pitch + px * 0.7, abs(f - 0.5) * pitch);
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
    float now = floor(Beat * RATE);
    float finer = 1.0 + 0.9 * Tension;
    float wide = mix(0.75, 1.2, ParamB);
    float bit = mix(0.020, 0.0075, ParamA) / (1.0 + 0.5 * Tension);
    float stay = mix(0.55, 1.0, Energy);

    vec3 light = vec3(0.0);
    float k = -1.0;         // age of the row under this pixel, in steps
    float f = 0.0;          // position inside the row
    float pitch = 0.015;    // row height on screen
    float along = 0.0;      // position along the row, from its root
    float limit = 0.4;      // longest row
    float column = 0.0;
    float far = 1.0;
    // the page of variant 2: cell size, and where the writing step stands
    vec2 cell = vec2(min(0.092 * wide, aspect * 0.054), 0.084);
    float at = mod(now, SLOTS);
    float at_column = mod(at, 16.0);
    float cursor_x = (at_column + floor(at_column / 4.0) * 0.6 + 0.5 - 8.9) * cell.x;
    float cursor_y = 0.34 - (floor(at / 16.0) + 0.92) * cell.y;

    if (kind < 0.5) {
        pitch = 0.025 / finer;
        float r = (p.y + 0.405) / pitch;
        if (p.y > -0.405 && p.y < 0.43) {
            k = floor(r);
            f = fract(r);
        }
        column = step(0.0, p.x);
        along = abs(p.x) - 0.075 * (1.0 - 0.8 * Tension);
        limit = 0.46 * wide * (1.0 + 0.65 * Drop);
        far = 1.0 - smoothstep(0.1, 0.43, p.y) * (1.0 - stay * 0.6);
    } else if (kind < 1.5) {
        pitch = 0.027 / finer;
        float head = 0.40 * aspect * wide;
        float r = (head - p.x) / pitch;
        if (p.x < head && p.x > -0.47 * aspect) {
            k = floor(r);
            f = fract(r);
        }
        column = step(0.0, p.y);
        along = abs(p.y) - 0.006;
        limit = 0.23 * (1.0 + 0.65 * Drop);
        far = 1.0 - smoothstep(0.0, 1.0, (head - p.x) / (head * 2.0)) * (1.0 - stay * 0.55);
    } else if (kind < 2.5) {
        // a page of 8 lines, 16 steps each; the four beats of a line stand apart
        float u = p.x / cell.x + 8.9;
        float beat = floor(u / 4.6);
        float inside = u - beat * 4.6;
        float v = (0.34 - p.y) / cell.y;
        if (beat >= 0.0 && beat < 4.0 && inside < 4.0 && v >= 0.0 && v < 8.0) {
            column = beat * 4.0 + floor(inside);
            k = mod(now - (floor(v) * 16.0 + column), SLOTS);
            f = fract(v);
            along = fract(inside);
        }
    } else {
        float rise = abs(p.y);
        float depth = 0.46 / max(rise, 0.012);
        float travel = (depth - 0.92) * 4.6 * finer;
        float r = travel;
        if (travel > 0.0 && rise > 0.035) {
            k = floor(r);
            f = fract(r);
        }
        pitch = rise * rise / (0.46 * 4.6 * finer);
        column = step(0.0, p.y);
        float x = p.x * depth * 0.5;
        along = abs(x) - 0.06;
        limit = 0.52 * wide * (1.0 + 0.6 * Drop);
        far = smoothstep(0.035, 0.26, rise) * smoothstep(0.0028, 0.0060, pitch) * mix(0.8, 1.0, stay);
    }

    if (k >= 0.0 && k < SLOTS - 1.0) {
        vec3 sound = heard(k);
        float id = mod(now - k, 512.0);
        float kick = sound.r;
        float accent = step(0.3, sound.g);
        float level = max(max(kick, sound.g * 0.8), sound.b * 0.75);
        float young = exp(-k * 0.09);
        float body = 0.0;
        float white = 0.0;

        if (kind > 1.5 && kind < 2.5) {
            // one word: thin strokes, more and taller ones for a louder step
            float strokes = floor(6.0 * finer);
            float n = floor(along * strokes);
            float on = step(hash(vec2(n + 31.0 * column, id)), 0.24 + 0.62 * level);
            float tall = (0.18 + 0.55 * level * (0.45 + 0.55 * hash(vec2(n, id + 5.0))) + 0.04 * Bass) * (1.0 + 0.3 * Drop);
            float solid = bar(fract(along * strokes), 0.55, cell.x / strokes, px)
                        * (1.0 - smoothstep(-px * 0.7, px * 0.7, abs(f - 0.5) * cell.y - 0.5 * tall * cell.y));
            body = on * solid * mix(0.20, 1.0, exp(-k * mix(0.09, 0.025, Energy)));
            white = solid * on * step(k, 0.5) * 0.8
                  + solid * step(0.80, hash(vec2(n + 13.0 * column, floor(Beat * 6.0) + k))) * step(k, 7.0) * Hat;
        } else {
            float len = limit * (0.24 + 0.76 * level) * (0.82 + 0.5 * Bass);
            if (along > 0.0 && along < len) {
                // two word sizes: short bits near the root, long runs further out
                float size = bit * (1.0 + 2.0 * step(0.55, hash(vec2(floor(along / (bit * 9.0)), id + column * 7.0))));
                float n = floor(along / size);
                float density = 0.36 + 0.40 * kick * kick + 0.14 * sound.b;
                float on = step(hash(vec2(n + 61.0 * column, id)), density);
                float solid = bar(f, kind > 0.5 && kind < 1.5 ? 0.42 + 0.30 * kick : 0.30 + 0.24 * kick, pitch, px);
                body = on * solid * (1.0 - 0.6 * smoothstep(0.82, 1.0, along / len));
                body *= bar(fract(along / size), kind > 0.5 && kind < 1.5 ? 1.0 : 0.82, size, px);
                float flip = step(0.82, hash(vec2(n + 13.0 * column, floor(Beat * 6.0) + k))) * step(k, 15.0);
                white = solid * flip * Hat * 1.3;
            }
            // row marker at the root
            body = max(body, bar(clamp((along + 0.022) / 0.012, -1.0, 2.0), 1.0, 0.012, px)
                       * bar(f, 0.4, pitch, px) * step(0.5, kick) * 0.8);
        }

        if (kind > 2.5) {
            // the nearest rows are the largest, so they stay lower to keep big areas from flashing
            far *= 1.0 - 0.45 * smoothstep(0.22, 0.48, abs(p.y));
            white *= 0.4;
        }
        float amount = body * (0.46 + 0.32 * level + 0.34 * young + 0.3 * accent) * far;
        light.r = amount * (1.0 - accent);
        light.g = amount * accent;
        light.b = white * far + body * far * Drop * exp(-k * 0.2) * 0.8;
    }

    // the still reading line
    float anchor = 0.0;
    float thin = max(0.0009, 0.6 * px);
    if (kind < 0.5) {
        anchor = (1.0 - smoothstep(thin - px, thin + px, abs(p.y + 0.418))) * step(abs(p.x), 0.62 * wide);
        anchor += (1.0 - smoothstep(thin - px, thin + px, abs(p.x))) * step(abs(p.y), 0.43) * 0.4;
    } else if (kind < 1.5) {
        anchor = (1.0 - smoothstep(thin - px, thin + px, abs(p.x - 0.40 * aspect * wide - 0.008))) * step(abs(p.y), 0.32);
        anchor += (1.0 - smoothstep(thin - px, thin + px, abs(p.y))) * step(abs(p.x), 0.47 * aspect) * 0.4;
    } else if (kind < 2.5) {
        float line = 1.0 - smoothstep(thin - px, thin + px, abs(p.y - cursor_y));
        anchor = line * (step(abs(p.x), 9.0 * cell.x) * 0.25 + step(abs(p.x - cursor_x), 0.5 * cell.x) * 1.5);
    } else {
        anchor = (1.0 - smoothstep(thin - px, thin + px, abs(p.y))) * exp(-p.x * p.x * 2.0) * 1.4;
    }
    light.r += anchor * (0.45 + 0.4 * Drop) * (1.0 - Snare);
    light.g += anchor * Snare;
    // the reading line swells into a wide accent band edge on a snare
    float off = kind < 0.5 ? abs(p.y + 0.418) : kind < 1.5 ? abs(p.x - 0.40 * aspect * wide - 0.008)
              : kind < 2.5 ? abs(p.y - cursor_y) : abs(p.y);
    float length_of = kind < 0.5 ? step(abs(p.x), 0.62 * wide) : kind < 1.5 ? step(abs(p.y), 0.32)
                    : kind < 2.5 ? step(abs(p.x), 9.0 * cell.x) : exp(-p.x * p.x * 2.0);
    light.g += (1.0 - smoothstep(0.006 - px, 0.006 + px, off)) * length_of * Snare * 0.8;

    light *= 1.0 - 0.8 * smoothstep(0.84, 1.0, Tension);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
