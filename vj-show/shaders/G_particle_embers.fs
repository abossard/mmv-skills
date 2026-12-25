/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Particle: columns of embers in three depths over a dark floor that mirrors them. Variant: 0 organ arch, 1 falling curtain, 2 two walls and a dark gate, 3 crown of rays round an empty centre. ParamA column spacing, ParamB column height. Beat: the embers travel. Kick: the lamps at the feet flare and send light up the columns. Snare: every third column tops out white. Hat: single embers flash. Bass: the columns stretch. Tension: the embers speed up and the columns thin out. Drop: every column jumps to full height.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["particle"],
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

// One row of columns. q.x runs along the row, q.y = height over the feet, `reach` = half width of the row.
vec3 row(vec2 q, float spacing, float near, float reach, float soften) {
    float px = 1.0 / RENDERSIZE.y;
    float shape = floor(Variant + 0.5);
    float tension = smoothstep(0.0, 1.0, Tension);
    float i = floor(q.x / spacing);
    vec3 light = vec3(0.0);
    float seed = near * 31.0;
    float h1 = hash(vec2(i, seed)), h2 = hash(vec2(i, seed + 3.0));
    float centre = (i + 0.5) * spacing;
    float x = clamp(centre / reach, -1.0, 1.0);

    float profile = 0.0;
    if (shape < 0.5) profile = 0.16 + 0.84 * pow(max(1.0 - x * x, 0.0), 1.4);
    else if (shape < 1.5) profile = 0.45 + 0.55 * sin(i * 0.9 + near * 4.0) * sin(i * 0.37 + 1.0);
    else if (shape < 2.5) profile = smoothstep(0.16, 0.95, abs(x));
    else profile = 0.55 + 0.45 * sin(i * TAU * 3.0 / floor(TAU * 0.24 / spacing + 0.5) + near * 2.0);

    float full = (shape > 2.5 ? 0.46 : shape > 0.5 && shape < 1.5 ? 1.05 : 0.80) * mix(0.55, 1.35, ParamB) * (0.70 + 0.30 * near);
    float swell = 0.5 + 0.5 * sin(Beat * TAU / 8.0 + i * 0.8 + near * 2.1);
    float height = full * profile * (0.25 + 0.65 * h1 * h1 + 0.15 * swell + 0.45 * Bass);
    height = mix(height, full * (0.45 + 0.55 * max(profile, 0.25)) * 1.25, Drop);
    if (q.y < -0.012 || q.y > height + 0.12 || profile < 0.02) return light;

    float sway = 0.011 * sin(q.y * 17.0 - Beat * 0.9 + h2 * TAU) * min(q.y * 5.0, 1.0);
    float across = q.x - centre - (h2 - 0.5) * spacing * 0.3 - sway;
    float thin = max(px * (0.7 + soften * 0.8), mix(0.0010, 0.0028, near) * (1.0 - 0.45 * tension));
    float up = q.y / max(height, 0.02);
    float body = 1.0 - smoothstep(0.55, 1.05, up);

    // the embers: beads with a short tail below them
    float step_y = mix(0.040, 0.085, near);
    float travel = Beat * (0.30 + 0.35 * h1) + tension * tension * 9.0;
    float u = q.y / step_y - travel;
    for (int k = 0; k < 2; k++) {                                // this cell and the bead above it
        float cell = floor(u) + float(k);
        vec2 key = vec2(cell, i + seed * 7.0);
        float a = hash(key), b = hash(key + 5.1);
        float dy = (u - cell - 0.15 - 0.55 * a) * step_y;        // > 0 above the bead
        float tail = step_y * (0.15 + 0.60 * b);
        float along = dy > 0.0 ? dy : max(-dy - tail, 0.0);
        float fade = dy < 0.0 ? 1.0 - 0.8 * clamp(-dy / tail, 0.0, 1.0) : 1.0;
        float side = across - (b - 0.5) * thin * 2.4;
        float d = length(vec2(side, along));
        float size = thin * (0.7 + 1.0 * a);
        float bead = (1.0 - smoothstep(size - px, size + px * (1.0 + soften * 2.0), d)) * fade * step(a, 0.72);
        float flash = step(0.90, hash(key + floor(Beat * 2.0) * 1.7)) * Hat;
        float amount = bead * body * (0.45 + 0.85 * b);
        float cool = step(0.45 + 0.6 * b, up + 0.12);
        light.r += amount * (1.0 - cool);
        light.g += amount * cool;
        light.b += bead * flash * body * 1.5 + amount * flash;
    }

    // a hairline holds each column; the kick light climbs it
    float hair = 1.0 - smoothstep(0.0, max(px * 1.2, thin * 0.6), abs(across));
    float climb = height * (1.0 - Kick);
    float wave = exp(-(q.y - climb) * (q.y - climb) / 0.0016) * Kick;
    light.r += hair * body * step(0.0, q.y) * (0.30 * (1.0 - 0.6 * up) + 0.85 * wave);
    light.g += exp(-abs(across) / (thin * 4.0)) * body * step(0.0, q.y) * (0.035 + 0.20 * wave);

    float chosen = abs(mod(i - floor(Beat), 3.0)) < 0.5 ? Snare : 0.0;
    float top = exp(-(q.y - height * 0.80) * (q.y - height * 0.80) / 0.0007 - across * across / (thin * thin * 5.0));
    light.b += top * chosen;
    light.r += top * chosen * 0.6;

    float lamp = exp(-(across * across + q.y * q.y) / (thin * thin * 7.0));
    float halo = exp(-(across * across * 6.0 + q.y * q.y) / 0.0018);
    light.r += (lamp * (0.45 + 0.55 * Kick) + halo * (0.04 + 0.22 * Kick)) * min(profile * 3.0, 1.0);
    light.b += lamp * Kick * 0.6 * min(profile * 3.0, 1.0);
    return light;
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float shape = floor(Variant + 0.5);
    float pitch = mix(0.6, 1.7, ParamA);
    float drift = 0.02 * sin(Beat * TAU / 64.0);
    vec3 light = vec3(0.0);

    for (int layer = 0; layer < 3; layer++) {
        float near = float(layer) * 0.5;                          // 0 back, 1 front
        float spacing = (0.078 + 0.052 * near) * pitch;
        float dim = 0.28 + 0.72 * near * near;
        float soften = (1.0 - near) * 1.2;
        float feet = -0.20 - 0.14 * near;
        vec2 q;
        float mirrored = 0.0;
        float reach = aspect * (0.33 + 0.12 * near);
        if (shape > 2.5) {
            // rays from a ring: the row is bent round a circle
            float radius = 0.19 - 0.040 * float(layer) + 0.008 * sin(Beat * TAU / 16.0);
            float count = floor(TAU * 0.24 / spacing + 0.5);
            float turn = atan(p.x, p.y) / TAU + Beat / 256.0 * (near - 0.5) + float(layer) * 0.013;
            q = vec2(fract(turn) * count * spacing, length(p) - radius);
            reach = 1.0;
        } else if (shape > 0.5 && shape < 1.5) {
            q = vec2(p.x + drift * near * 2.0 + float(layer) * 0.017, 0.52 - p.y);
            reach = aspect * 0.5;
        } else {
            q = vec2(p.x + drift * (near - 0.5) * 2.0, p.y - feet);
            if (q.y < 0.0) {
                // the floor: the same columns upside down, broken by slow water
                mirrored = 1.0;
                q.x += 0.0025 * sin(q.y * 150.0 + Beat * TAU / 4.0 + float(layer)) * min(-q.y * 12.0, 1.0);
                q.y = -q.y;
            }
            if (abs(q.x) > reach + spacing) continue;
        }
        float fade = mirrored > 0.5 ? 0.30 * exp(-q.y * 6.0) : 1.0;
        if (shape < 0.5 || (shape > 1.5 && shape < 2.5)) q.x /= 1.0 + 0.55 * max(q.y, 0.0);     // the columns fan open as they rise
        light += row(q, spacing, near, reach, soften + mirrored * 2.0) * dim * fade;
    }

    if (shape > 2.5) {
        float ring = abs(length(p) - 0.095);
        light.r += (1.0 - smoothstep(0.0, 0.0025, ring)) * (0.35 + 0.5 * Kick);
    }

    light *= (1.0 - 0.25 * smoothstep(0.0, 1.0, Tension)) * (1.0 + 0.3 * Drop);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
