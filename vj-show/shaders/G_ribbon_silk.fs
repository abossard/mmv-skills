/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Ribbon: silk of fine threads that twists in depth; front face main light, back face accent. Variant: 0 one broad sheet, 1 braid of two, 2 closed ring, 3 three hanging strips. ParamA ribbon width, ParamB twist rate. Beat: the twist and the wave travel. Kick: a light packet runs from the centre to both ends. Snare: the edge threads flare. Hat: beads on single threads. Bass: wave depth. Energy: far echo sheet. Tension: more twists, narrower, near dark before the drop. Drop: the sheet unfurls wide.",
  "CATEGORIES": ["ribbon"],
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
#define THREADS 22.0

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float stroke(float d, float width, float aa) { return 1.0 - smoothstep(width - aa, width + aa, abs(d)); }

// s runs along the ribbon; returns centre offset, signed half width (sign = the face we see) and twist angle
vec3 ribbon(float s, float k, float kind, float lag) {
    float t = Beat * TAU / 32.0 - lag;
    float wide = (0.085 + 0.15 * ParamA) * (1.0 + 0.75 * Drop) * (1.0 - 0.3 * Tension);
    float rate = 1.5 + 2.6 * ParamB + 4.0 * Tension;
    float swing = 0.05 + 0.13 * Bass;
    float centre = swing * (sin(s * 2.2 + t * 2.0) * 0.7 + 0.45 * sin(s * 4.1 - t * 3.0 + 1.3));
    float twist = s * rate - t * 2.0;
    if (kind > 0.5 && kind < 1.5) {
        centre = (0.11 + 0.12 * Bass) * sin(s * 2.7 + t * 2.0 + k * TAU * 0.5) + 0.03 * sin(s * 5.0 - t);
        twist = s * rate * 1.2 - t * 2.0 + k * 1.9;
        wide *= 0.62;
    } else if (kind > 1.5 && kind < 2.5) {
        centre = swing * 0.55 * sin(3.0 * s + t * 2.0) + 0.25 * swing * sin(5.0 * s - t * 3.0);
        twist = 3.0 * s - t * 2.0;
        wide *= 0.80;
    } else if (kind > 2.5) {
        centre = swing * 0.8 * sin(s * 3.1 + t * 2.0 + k * 2.1) + 0.035 * sin(s * 7.0 - t * 3.0 + k);
        twist = s * rate * 1.3 + t * 2.0 + k * 2.4;
        wide *= 0.55;
    }
    // whole cycles on the ring, so it closes without a seam
    wide *= 0.78 + 0.22 * sin(s * (kind > 1.5 && kind < 2.5 ? 2.0 : 1.9) + t + k);
    return vec3(centre, wide * cos(twist), twist);
}

// s position along, y position across, ds one pixel step in s, px one pixel
vec3 sheet(float s, float y, float ds, float k, float kind, float px, float lag, float detail) {
    vec3 here = ribbon(s, k, kind, lag);
    float extent = max(abs(here.y), 1.4 * px);
    float u = (y - here.x) / (here.y < 0.0 ? -extent : extent);
    if (abs(u) > 1.12) return vec3(0.0);
    vec3 next = ribbon(s + ds, k, kind, lag);
    float slope = (next.x - here.x + u * (next.y - here.y)) / px;
    float shrink = inversesqrt(1.0 + slope * slope);

    float v = (u + 1.0) * 0.5 * THREADS;
    float id = clamp(floor(v), 0.0, THREADS - 1.0);
    float spacing = 2.0 * extent * shrink / THREADS;
    float width = max(0.0008, 0.6 * px);
    float thread = stroke((v - id - 0.5) * spacing, width, px);
    thread = mix(min(1.0, 1.7 * width / spacing), thread, smoothstep(1.8 * px, 3.5 * px, spacing));
    thread *= 1.0 - smoothstep(1.0, 1.0 + 2.0 * px / extent, abs(u));

    float face = cos(here.z);
    float tone = 0.45 + 0.55 * hash(vec2(id, 4.0 + k));
    float lum = thread * tone * (0.22 + 0.62 * face * face);

    float front = step(0.0, face);
    vec3 light = vec3(lum * front, lum * (1.0 - front) * 0.85, 0.0);
    if (detail > 0.5) {
        float sheen = pow(max(cos(here.z - 0.55), 0.0), 24.0);
        light.b += thread * sheen * 0.35;
        float from_centre = kind > 1.5 && kind < 2.5 ? abs(s) / 3.14159 : abs(s);
        float packet = (from_centre - 0.05 - fract(Beat) * 0.95) / 0.11;
        float beat_light = Kick * exp(-packet * packet) * thread;
        light.r += beat_light * 0.75;
        light.b += beat_light * 0.20;
        float edge = smoothstep(0.78, 0.90, abs(u)) * thread * Snare;
        light.r += edge * 0.6;
        light.b += edge * 0.25;
        float cell = s * 28.0 - Beat * 3.0;
        float bead = step(0.93, hash(vec2(floor(cell) , id + 17.0 * k))) * exp(-pow((fract(cell) - 0.5) * 3.5, 2.0));
        light.b += bead * thread * Hat * 0.9;
    }
    return light;
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float kind = floor(Variant + 0.5);
    vec3 light = vec3(0.0);

    if (kind < 0.5 || (kind > 0.5 && kind < 1.5)) {
        float fade = exp(-pow(abs(p.x) / (0.47 * aspect), 8.0));
        light += sheet(p.x, p.y, px, 0.0, kind, px, 0.0, 1.0);
        if (kind > 0.5) light += sheet(p.x, p.y, px, 1.0, kind, px, 0.0, 1.0);
        light += sheet(p.x * 1.25 + 0.4, p.y - 0.02, px * 1.25, 0.0, kind, px, 1.4, 0.0) * 0.30 * Energy;
        light *= fade;
    } else if (kind < 2.5) {
        float r = max(length(p), 0.02);
        float s = atan(p.x, p.y);
        float radius = 0.29 - 0.07 * Tension + 0.05 * Drop;
        light += sheet(s, r - radius, px / r, 0.0, kind, px, 0.0, 1.0);
        light += sheet(s, (r - radius * 1.32) * 1.0, px / r, 1.0, kind, px, 2.2, 0.0) * 0.28 * Energy;
        light.r += stroke(r - 0.075, 0.0012, px) * 0.45;
    } else {
        float fade = exp(-pow(abs(p.y) / 0.45, 8.0));
        for (int i = 0; i < 3; i++) {
            float k = float(i);
            float off = (k - 1.0) * aspect * 0.27;
            float lift = k == 1.0 ? 1.0 : 0.72;
            light += sheet(p.y + k * 0.7, p.x - off, px, k, kind, px, 0.0, 1.0) * lift;
        }
        light *= fade;
        light.r += stroke(p.y - 0.45, 0.0009, px) * step(abs(p.x), aspect * 0.38) * 0.3;
    }

    light *= 1.0 - 0.8 * smoothstep(0.84, 1.0, Tension);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
