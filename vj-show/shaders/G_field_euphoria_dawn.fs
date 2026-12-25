/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field: a colossal sun comes up behind ranges of billowing cloud that fill the screen. Variant: 0 cloud sea, 1 canyon of towers, 2 open sky with high banks, 3 long low swells. ParamA sun size, ParamB cloud size. Beat: the ranges drift past each other, the rays turn. Kick: every cloud lifts and settles. Snare: the lit rims turn white. Hat: motes of light in the rays. Bass: the clouds swell. Energy: ray reach. Tension: the clouds close over the sun. Drop: they fall away and the sun stands free.",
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

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
               mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

// One row of round heads along x. Returns the height of the top over q.x and the slope there.
vec2 heads(float x, float seed) {
    float i = floor(x);
    vec2 top = vec2(0.0, 0.0);
    for (int j = -1; j <= 1; j++) {
        float c = i + float(j);
        float size = 0.55 + 0.55 * hash(vec2(c, seed));
        float centre = c + 0.2 + 0.6 * hash(vec2(c, seed + 7.0));
        float d = x - centre;
        float inside = size * size - d * d;
        if (inside > 0.0) {
            float round_ = sqrt(inside);
            float h = round_ - 0.35 * size + 0.3 * hash(vec2(c, seed + 3.0)) * round_ / size;
            if (h > top.x) top = vec2(h, -d / max(sqrt(inside), 0.12));
        }
    }
    return top;
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    float variant = floor(Variant + 0.5);
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y);
    float close = smoothstep(0.0, 1.0, Tension);
    float open = smoothstep(0.0, 1.0, Drop);
    float lift = sqrt(sqrt(Kick)) * sin(TAU * 0.5 * sqrt(fract(Beat)));

    vec2 sun = vec2(0.22 * sin(Beat * TAU / 128.0), 0.56 + 0.06 * sin(Beat * TAU / 64.0) - 0.18 * close + 0.06 * open);
    float radius = mix(0.14, 0.40, ParamA);
    vec2 s = p - sun;
    float far = length(s);
    float angle = atan(s.y, s.x);

    // sky: the sun, its halos, two fans of rays that turn against each other
    float rays = noise(vec2(angle * 7.0 + Beat * 0.06, 2.0)) * noise(vec2(angle * 17.0 - Beat * 0.09, 5.0));
    rays += 0.5 * noise(vec2(angle * 31.0 + Beat * 0.05, 9.0)) * noise(vec2(angle * 11.0, 1.0));
    float reach = exp(-far / (0.55 + 0.6 * Energy));
    float disc = 1.0 - smoothstep(radius - 0.02, radius + 0.02, far);
    float halo = exp(-max(far - radius, 0.0) * 7.0);
    float ring = exp(-pow((far - radius * 1.75) / 0.05, 2.0)) * 0.5 + exp(-pow((far - radius * 2.7) / 0.09, 2.0)) * 0.3;
    vec3 light = vec3(0.0);
    light.r = halo * 0.36 + rays * reach * 0.55 + ring * 0.08 + 0.03;
    light.g = 0.06 + 0.32 * smoothstep(0.1, 1.1, far) * (0.6 + 0.4 * rays) + ring * 0.14;
    float face = clamp(far / radius, 0.0, 1.0);
    light = mix(light, vec3(0.66 - 0.14 * face, 0.06 + 0.22 * face * face, 0.32 * (1.0 - face * face)), disc);
    light.r += exp(-abs(far - radius) / 0.006) * 0.16;

    // motes that ride up inside the rays
    vec2 cell = vec2(p.x, p.y - Beat * 0.02) * 26.0;
    float seed = hash(floor(cell));
    vec2 spot = fract(cell) - 0.5 - 0.6 * (vec2(seed, fract(seed * 17.0)) - 0.5);
    float mote = exp(-dot(spot, spot) / (0.004 + 0.02 * fract(seed * 29.0)));
    light.b += step(0.93, fract(seed * 7.0 + floor(Beat * 2.0 + 0.5) * 0.31)) * mote * Hat * reach;

    // cloud ranges, far to near
    float big = mix(0.7, 1.5, ParamB);
    for (int i = 0; i < 6; i++) {
        float n = float(i);
        float near = n / 5.0;                                        // 0 far, 1 near
        float size = (0.10 + 0.22 * near) * big;
        float way = mod(n, 2.0) * 2.0 - 1.0;
        float drift = way * Beat * (0.004 + 0.012 * near) + n * 3.7;
        float base = 0.52 - 0.108 * n + 0.04 * sin(n * 2.3 + Beat * TAU / 48.0);
        float tall = 1.0;
        float side = smoothstep(0.0, 0.9, abs(p.x - sun.x));
        if (variant < 0.5) {
            base += 0.14 * side * (1.0 - near);                      // a valley under the sun
        } else if (variant < 1.5) {
            base += 0.55 * side * side * (1.0 - 0.45 * near) - 0.06;
            tall = 1.5;
        } else if (variant < 2.5) {
            base = i < 3 ? 0.30 - 0.08 * n : 0.40 - 0.085 * n;
            base += 0.20 * side * side - 0.08;
            size *= 1.25;
        } else {
            tall = 0.45;
            size *= 1.7;
            base += 0.05;
        }
        base += 0.19 * close * (0.4 + side * 0.2) - 0.16 * open * (1.0 - near * 0.5) + 0.012 * lift * (0.3 + near)
              + 0.012 * (Bass - 0.5) * near;

        if (p.y > base + size * (tall * 0.9 + 0.1) + 0.02) continue;  // above the highest head of this range
        float wobble = noise(vec2(p.x * 9.0 + drift * 20.0, p.y * 9.0 - Beat * 0.03)) - 0.5;
        float x = (p.x + drift) / size + wobble * 0.22;
        vec2 large = heads(x, n * 13.0);
        vec2 small = heads(x * 2.9 + 0.3 * sin(Beat * TAU / 32.0 + n), n * 13.0 + 5.0);
        float top = base + size * tall * (large.x * 0.62 + small.x * 0.22) + wobble * size * 0.16;
        float depth = top - p.y;
        float soft = mix(0.016, 0.003, near);
        float cover = smoothstep(-soft - px, soft + px, depth);
        if (cover <= 0.0) continue;

        float towards = exp(-abs(p.x - sun.x) * 1.5);
        float slope = clamp(large.y * 0.7 + small.y * 0.4, -1.5, 1.5);
        float facing = 0.75 + 0.35 * clamp(slope * sign(p.x - sun.x + 1e-4) * -1.0, -1.0, 1.0);
        float rim = exp(-max(depth, 0.0) / (0.008 + 0.010 * near)) * (0.35 + 0.65 * towards) * facing;
        // the body: a soft glow under each crest, volume from a second row of heads deeper inside
        vec2 inner = heads(x * 1.6 + 4.0, n * 13.0 + 9.0);
        float belly = p.y - (top - size * (0.55 + 0.1 * n / 5.0) + size * inner.x * 0.4);
        float second = exp(-abs(belly) / (size * 0.16)) * step(belly, 0.0);
        // below the crest the body forgets the outline, so no notch runs down as a streak
        float body = mix(depth, base + size * tall * 0.3 - p.y, smoothstep(0.0, size * 0.45, depth));
        float under = exp(-max(body, 0.0) / (size * 0.55));
        float haze = 1.0 - near;

        vec3 cloud = vec3(0.0);
        cloud.r = rim * 0.58 + under * under * (0.05 + 0.24 * towards) + haze * haze * towards * 0.20
                + second * 0.11 * towards;
        cloud.g = 0.01 + under * 0.11 * (1.3 - towards) + second * 0.15 + haze * 0.09
                + 0.07 * smoothstep(0.0, size * 2.0, depth) * near;
        cloud.b = rim * (0.05 + 0.45 * Snare) * towards;
        light = mix(light, cloud, cover);
    }

    // the sun spills over the edges of everything
    light.r += exp(-far / (radius * 1.1)) * (0.10 + 0.08 * open);
    // the grade lifts the exposure at a drop: give back part of it, so the sky keeps its colour
    gl_FragColor = vec4(clamp(light * (0.90 - 0.22 * Drop), 0.0, 1.0), 1.0);
}
