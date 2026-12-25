/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field, longing: deep layers of haze that recede toward a far warm light, one layer in 16 beats. Variant: 0 cloud sea, 1 two shores, 2 veils that part, 3 arches. ParamA size of the far light, ParamB its height. Beat: layers recede and drift, the gap breathes. Kick: the reach of the warm light. Snare: the lit crests. Hat: small lights that rise far away. Bass: swell of the layers. Energy: high veils. Tension: the near layers close in. Drop: the light opens and the gap widens.",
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
#define LAYERS 8

float hash(vec2 p) {
    vec3 q = fract(p.xyx * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), f.x), f.y);
}

float fbm(vec2 p) {
    return noise(p) * 0.57 + noise(p * 2.13 + 7.1) * 0.29 + noise(p * 4.37 + 3.7) * 0.14;
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float shape = floor(Variant + 0.5);
    float reachOut = smoothstep(0.0, 1.0, 0.5 - 0.5 * cos(Beat * TAU / 32.0));

    // the far light
    float horizon = mix(-0.16, 0.14, ParamB);
    vec2 far = vec2(0.16 * aspect * sin(Beat * TAU / 256.0 + 0.9), horizon + 0.055);
    if (shape > 1.5) far = vec2(0.05 * sin(Beat * TAU / 128.0), horizon + 0.04);
    float radius = mix(0.055, 0.17, ParamA) * (1.0 + 0.5 * Drop);
    float away = length(p - far);

    // layers from the viewer to the light, until nothing shows behind; one passes from the viewer to the light in 8 x 16 beats
    float t = Beat / 16.0;
    float step0 = fract(t);
    float born = floor(t);
    vec3 front = vec3(0.0);
    float behind = 1.0;                                       // how much still shows through
    for (int j = LAYERS - 1; j >= 0; j--) {
        float depth = float(LAYERS - 1 - j) + step0;          // 0 at the viewer, LAYERS at the light
        float near = 1.0 - depth / float(LAYERS);             // 1 at the viewer
        float seed = mod(born - float(LAYERS - 1 - j), 97.0) * 13.7;
        float big = near * near;
        float swell = 1.0 + 0.55 * Bass;
        float open = 0.0;                                     // above 0: the light passes
        vec2 grain;
        if (shape < 0.5) {                                    // cloud sea
            float x = (p.x - far.x) / (0.30 + 1.5 * big) + seed + Beat * 0.006;
            float ridge = fbm(vec2(x * 1.6, seed)) - 0.5;
            ridge += 0.30 * abs(noise(vec2(x * 4.2, seed + 4.0)) * 2.0 - 1.0) - 0.12;
            float edge = horizon - 0.86 * big + ridge * (0.035 + 0.30 * near) * swell + 0.20 * Tension * big;
            open = p.y - edge;
            grain = vec2(x * 3.0, open * (16.0 + 30.0 * (1.0 - near)));
        } else if (shape < 1.5) {                             // two shores
            float dx = p.x - far.x;
            float x = sqrt(dx * dx + 0.004) - (0.04 + 0.22 * reachOut + 0.20 * Drop - 0.18 * Tension) * near;
            float u = dx / (0.35 + 1.3 * big);
            float ridge = fbm(vec2(u * 2.3 + seed, seed)) - 0.5;
            float wall = smoothstep(0.0, 1.25, x / (0.35 + 1.3 * big));
            float edge = horizon - 0.82 * big + wall * wall * (0.10 + 0.75 * near) + ridge * (0.03 + 0.24 * near) * swell;
            open = p.y - edge;
            grain = vec2(u * 4.0, open * (16.0 + 30.0 * (1.0 - near)));
        } else if (shape < 2.5) {                             // veils
            float sway = sin(p.y * 2.4 + seed + Beat * TAU / 32.0) * (0.015 + 0.09 * near) * swell;
            float dx = p.x - far.x - sway;
            float side = smoothstep(-0.03, 0.03, dx);
            float fold = mix(noise(vec2(p.y * 1.7 - Beat * 0.02 + seed, seed)),
                             noise(vec2(p.y * 1.7 - Beat * 0.02 + seed, seed + 41.0)), side) - 0.5;
            float gap = 0.8 * radius + (0.50 * aspect + 0.75) * big * (0.74 + 0.30 * reachOut + 0.20 * Drop - 0.22 * Tension);
            float belly = 1.0 + 1.1 * (p.y - far.y) * (p.y - far.y);
            open = gap * belly + fold * (0.03 + 0.22 * near) - abs(dx);
            grain = vec2(p.y * 1.3 + side * 17.0, open * (11.0 + 22.0 * (1.0 - near)) + sway * 6.0);
        } else {                                              // arches
            vec2 a = p - far;
            float size = 0.040 + 1.25 * big * (0.90 + 0.14 * reachOut + 0.25 * Drop - 0.30 * Tension);
            a.x *= 1.0 + 0.10 * sin(seed);
            float door = a.y > 0.0 ? length(a) : max(abs(a.x), -a.y * 0.50);
            float wobble = noise(vec2(atan(a.x, max(a.y, 0.0) + 0.25 * size) * 2.2 + seed, seed + Beat * 0.02)) - 0.5;
            open = size * (1.0 + wobble * 0.05 * swell) - door;
            grain = vec2(atan(a.x, max(a.y, 0.0) + 0.25 * size) * 3.0 + seed, open * (14.0 + 26.0 * (1.0 - near)));
        }

        float soft = px * 1.2 + 0.010 * (1.0 - near) * (1.0 - near);
        float cover = smoothstep(soft, -soft, open);
        float inside = max(-open, 0.0);
        if (cover <= 0.0) continue;
        float lit = exp(-away / (0.34 + 0.5 * near));          // this layer near the light

        // the layer: a lit crest, then mist that falls into shadow, with brushed grain
        float brush = fbm(grain);
        float body = exp(-inside / (0.030 + 0.13 * near));
        float mist = 1.0 - near;
        vec3 paint = vec3(0.01 + 0.10 * mist + body * (0.26 + 0.50 * near), 0.10 * mist * mist, 0.0);
        paint.r *= 0.55 + 0.90 * brush;
        paint = mix(paint, vec3(0.04, 0.46, 0.0), clamp(lit * (body * 0.60 + mist * 0.25), 0.0, 1.0));
        float crest = exp(-inside / (0.0025 + 0.006 * near)) * (0.25 + 1.1 * lit) * (0.65 + 0.55 * Snare + (shape > 2.5 ? 0.45 * Kick : 0.0));
        paint.g += crest * 0.62;
        paint.b += crest * lit * 0.22;
        float solid = cover * smoothstep(0.0, 0.12, near + 0.02);
        front += paint * (solid * behind);
        behind *= 1.0 - solid;
        if (behind < 0.004) break;
    }

    vec3 light = vec3(0.0);
    if (behind >= 0.004) {
        // sky: air around the light, and high veils that are pulled toward it
        float halo = exp(-away / (0.16 + 0.10 * Kick + 0.20 * Drop));
        vec2 q = p - far;
        float warp = fbm(q * vec2(0.9, 2.2) + vec2(Beat * 0.012, 0.0));
        float veil = fbm(vec2(q.x * 1.1 - Beat * 0.018, q.y * 6.5 + warp * 3.5 + abs(q.x) * 1.4));
        veil = smoothstep(0.42, 0.85, veil) * smoothstep(0.02, 0.3, p.y - horizon);
        light = vec3(0.02 + 0.20 * smoothstep(0.55, -0.05, p.y - horizon) + (0.17 + 0.16 * Energy) * veil,
                          0.0, 0.0);
        float warm = halo * 0.75 + exp(-abs(p.y - horizon) * 11.0) * 0.20 + veil * halo * 0.5;
        light = mix(light, vec3(0.02, 0.45, 0.0), clamp(warm, 0.0, 1.0));
        float disc = smoothstep(radius + px * 1.5, radius - px * 1.5, away);
        float face = 0.90 + 0.10 * fbm((p - far) * 24.0 + vec2(Beat * 0.03, 0.0));
        light = mix(light, vec3(0.04, 0.82 * face, 0.10 * smoothstep(radius, 0.0, away)), disc);
    }
    light = front + light * behind;

    // small warm lights rise from the far place
    vec2 cell = vec2((p.x - far.x) * 17.0, (p.y - horizon) * 17.0 - Beat * 0.20);
    vec2 id = floor(cell);
    vec2 offset = fract(cell) - 0.5 - (vec2(hash(id), hash(id + 9.0)) - 0.5) * 0.6;
    offset.x += 0.12 * sin(Beat * TAU / 8.0 + hash(id + 3.0) * TAU);
    float spark = step(0.90, hash(id + 5.0)) * exp(-dot(offset, offset) * 120.0)
        * exp(-length((p - far) * vec2(1.0, 1.6)) * 3.2) * (0.25 + 0.95 * Hat);
    light += vec3(0.0, spark, spark * 0.55);

    light /= 1.0 + 0.15 * Drop + 0.12 * Energy;               // the grade adds lift and glow
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
