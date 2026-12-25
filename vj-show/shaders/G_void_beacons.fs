/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Void: a few lamps on a dark floor that throw thin shafts into haze; the light walks from lamp to lamp. Variant: 0 ring of lamps, 1 one row across the stage, 2 floor and ceiling rows that answer each other, 3 colonnade into depth. ParamA beam width, ParamB horizon height. Beat: the lit lamp steps on and the haze drifts. Kick: the lit shaft reaches higher. Snare: the lit shaft opens into a wedge. Hat: lamp glass glints. Bass: light pools on the floor. Energy: haze in the shafts. Tension: all shafts lean to one point above. Drop: every lamp is on.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["void"],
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

float sq(float x) { return x * x; }

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
               mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float shape = floor(Variant + 0.5);
    float horizon = mix(-0.06, 0.12, ParamB);
    float lean = smoothstep(0.0, 1.0, Tension);
    float fit = min(1.0, aspect / 1.6);      // the ring shrinks on narrow screens
    float all_on = smoothstep(0.0, 0.5, Drop);
    int count = shape < 0.5 ? 12 : shape < 1.5 ? 7 : shape < 2.5 ? 14 : 12;
    float walkers = shape < 0.5 ? 12.0 : shape < 2.5 ? 7.0 : 6.0;
    float haze = 0.75 + 0.55 * noise(vec2(p.x * 5.0 + Beat * 0.09, p.y * 3.0 - Beat * 0.16))
                 * (0.5 + Energy) - 0.2 * Energy;
    vec3 light = vec3(0.0);

    for (int i = 0; i < 14; i++) {
        if (i >= count) break;
        float n = float(i);
        float k = n;
        vec2 base;
        float scale = 1.0;
        float up = 1.0;
        vec2 apex = vec2(0.0, horizon + 0.44);
        if (shape < 0.5) {
            float a = TAU * n / 12.0 + Beat * TAU / 128.0;
            float z = 3.0 + cos(a);
            base = vec2(1.5 * fit * sin(a), -0.95) * (1.3 / z) + vec2(0.0, horizon + 0.10);
            scale = 2.6 / z;
        } else if (shape < 1.5) {
            base = vec2((n / 6.0 - 0.5) * aspect * 0.72, horizon - 0.24);
        } else if (shape < 2.5) {
            k = mod(n, 7.0);
            up = n < 7.0 ? 1.0 : -1.0;
            base = vec2((k / 6.0 - 0.5) * aspect * 0.70 + up * 0.018, horizon * 0.3 - up * 0.40);
            if (up < 0.0) k = mod(k + 3.0, 7.0);
            apex = vec2(0.0, horizon * 0.3);
            scale = 0.8;
        } else {
            k = floor(n / 2.0);
            float side = mod(n, 2.0) * 2.0 - 1.0;
            float z = 1.0 + 0.55 * k;
            base = vec2(side * 0.62, -0.42) / z + vec2(0.0, horizon);
            scale = 1.35 / z;
        }

        float behind = mod(floor(Beat) - k, walkers);
        float since = fract(Beat);
        float lit = behind < 0.5 ? 1.0 - 0.45 * smoothstep(0.3, 1.0, since)
                  : behind < 1.5 ? 0.55 * exp(-since * 3.0) + 0.12 : 0.12;
        float wedge = behind < 0.5 ? Snare : 0.0;
        float punch = behind < 0.5 ? Kick : 0.0;
        lit = max(lit, all_on * (0.55 + 0.45 * Drop));

        vec2 dir = normalize(mix(vec2(0.0, up), normalize(apex - base), lean));
        vec2 q = p - base;
        float h = dot(q, dir);
        float s = q.x * dir.y - q.y * dir.x;
        float height = (0.32 + 0.34 * punch + 0.20 * all_on) * scale * (1.0 + 0.5 * lean) + 0.12 * lit * scale;
        float spread = (0.006 + 0.018 * ParamA) * scale * (1.0 + 1.1 * punch);
        float hp = max(h, 0.0);
        float w = max(spread * (0.35 + hp / scale * (1.4 + 9.0 * wedge)), 0.7 * px);
        if (abs(s) > 3.2 * w && length(q) > 0.45 * scale) continue;   // nothing of this lamp here
        float fade = exp(-sq(hp / height)) * smoothstep(-px, px * 3.0, h);
        float inside = exp(-sq(s / w));
        float core = exp(-sq(s / max(0.0011 * scale, 0.6 * px)));
        float shaft = (inside * (0.95 - 0.45 * wedge) / (1.0 + hp * 2.0) + core * 0.60) * fade * haze * (0.82 + 0.45 * punch);
        float edge = wedge * exp(-sq((abs(s) - w) / max(0.0012, 0.8 * px))) * fade;

        vec2 lamp = vec2(q.x, q.y * 3.2);
        float r = length(lamp);
        float disc = 1.0 - smoothstep(0.016 * scale - px * 2.0, 0.016 * scale + px * 2.0, r);
        float pool = exp(-r / ((0.022 + 0.075 * Bass) * scale)) * (0.28 + 0.55 * Bass);
        float chosen = step(0.40, hash(vec2(n, floor(Beat * 2.0))));
        float glint = (exp(-abs(q.y) / 0.0022) * exp(-abs(q.x) / (0.070 * scale))
            + exp(-abs(q.x) / 0.0018) * exp(-abs(q.y) / (0.030 * scale))) * Hat * chosen;
        // the polished floor gives back a short broken copy of the shaft
        float below = -q.y * up;
        float mirror = step(0.0, below) * exp(-sq(q.x / (0.006 * scale))) * exp(-below / (0.09 * scale))
            * (0.6 + 0.4 * sin(below * 260.0 / scale)) * step(0.5, up);

        float accent = mod(k, 2.0) * 0.5 + (shape > 1.5 && shape < 2.5 && up < 0.0 ? 1.0 : 0.0);
        accent = min(accent, 1.0) * (1.0 - step(behind, 0.5));
        float main_part = lit * (shaft + edge * 0.8 + pool + mirror * 0.55) + disc * (0.55 + 0.45 * lit);
        light += vec3(main_part * (1.0 - accent), main_part * (accent + 0.08 * (1.0 - accent)),
                      disc * lit * (0.35 + 0.5 * punch) + core * fade * lit * 0.20 + glint + edge * lit * 0.2);
    }

    // the figure the lamps stand on, drawn on the floor
    float drop_below = horizon + 0.10 - p.y;
    float floor_z = 1.235 / max(drop_below, 0.05);
    float ring = length(vec2(p.x * floor_z / (1.95 * fit), floor_z - 3.0)) - 1.0;
    float ring_pixels = abs(ring) / max(fwidth(ring), 1e-5);
    if (shape < 0.5 && drop_below > 0.0) {
        light.g += (1.0 - smoothstep(0.4, 1.8, ring_pixels)) * (0.16 + 0.14 * Energy) * step(floor_z, 6.0);
    }
    if (shape > 2.5 && p.y < horizon - 0.04) {
        float lane = abs(abs(p.x) / (horizon - p.y) - 0.62 / 0.42);
        float d = lane * (horizon - p.y) * 0.56;
        light.g += (1.0 - smoothstep(px * 0.3, px * 1.8, d)) * 0.20 * smoothstep(0.04, 0.25, horizon - p.y);
    }

    // horizon hairline; the ring and the single row carry their own figure
    float along = exp(-pow(abs(p.x) / (aspect * 0.34), 4.0));
    float line = 1.0 - smoothstep(0.0, px * 1.6, abs(p.y - (shape < 2.5 ? horizon * 0.3 : horizon)));
    float hidden = shape < 1.5 ? 0.0 : 1.0;
    light.g += line * along * hidden * (0.10 + 0.20 * Energy);

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
