/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field, closeness: two soft bodies, each larger than life, that lean into one another and share their light. Variant: 0 and 2 side by side, 1 and 3 so near that only the seam is left. ParamA how near, ParamB body size. Beat: they circle and breathe together, their auras travel out. Kick: a heartbeat of light where they touch. Snare: the outlines catch light. Hat: motes. Bass: the skin swells. Energy: aura reach and seam light. Tension: they are pulled apart and strain to hold. Drop: they merge.",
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

float noise(vec2 x) {
    vec2 i = floor(x), f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

float cloud(vec2 x) { return 0.62 * noise(x) + 0.38 * noise(x * 2.17 + 5.0); }

void main() {
    float variant = floor(Variant + 0.5);
    if (variant > 0.5 && variant < 2.5) variant = variant < 1.5 ? 3.0 : 0.0;    // 1 and 2 read as cells
    float px = 1.0 / RENDERSIZE.y;
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float t = Beat;

    float size = mix(0.82, 1.22, ParamB);
    vec2 ra = vec2(0.47, 0.43), axis = vec2(1.0, -0.10), mid = vec2(0.0);
    if (variant > 2.5) { ra = vec2(1.30, 1.22); axis = vec2(0.92, -0.39); mid = vec2(0.10, -0.04); }
    else if (variant > 1.5) { ra = vec2(0.68, 0.23); axis = vec2(0.76, 0.65); mid = vec2(-0.06, -0.14); }
    else if (variant > 0.5) { ra = vec2(0.66, 0.55); axis = vec2(0.14, 0.99); mid = vec2(0.0, -0.02); }
    ra *= size * (1.0 + 0.030 * vec2(sin(t * TAU / 16.0), sin(t * TAU / 16.0 - 0.9)));
    float circle = 0.16 * sin(t * TAU / 64.0);
    axis = normalize(mat2(cos(circle), sin(circle), -sin(circle), cos(circle)) * axis);

    // gap between the two skins: negative is overlap
    float gap = mix(0.07, -0.20, ParamA) + 0.025 * sin(t * TAU / 32.0) + 0.24 * Tension - 0.22 * Drop;
    float spread = ra.x + ra.y + gap;
    vec2 ca = mid - axis * spread * ra.y / (ra.x + ra.y);
    vec2 cb = mid + axis * spread * ra.x / (ra.x + ra.y);
    // skin that is not quite a circle
    vec2 skin = vec2(cloud(p * 1.9 + vec2(t * 0.03, 0.0)), cloud(p * 1.9 + vec2(9.0, -t * 0.03))) - 0.5;
    vec2 pa = p - ca + skin * (0.075 + 0.05 * Bass);
    vec2 pb = p - cb - skin.yx * (0.075 + 0.05 * Bass);
    float la = max(length(pa), 1e-4), lb = max(length(pb), 1e-4);
    float da = la - ra.x, db = lb - ra.y;
    float melt = (0.14 + 0.16 * Drop) * size;
    float w = clamp(0.5 + 0.5 * (db - da) / melt, 0.0, 1.0);       // 1: nearer the first body
    float d = mix(db, da, w) - melt * w * (1.0 - w);

    // where the two meet
    float meet = exp(-pow((da - db) / 0.16, 2.0)) * exp(-max(d, 0.0) / 0.09) * exp(-pow(max(da, db) / 0.22, 2.0));
    vec2 sun = vec2(-0.55, 0.62);
    float aa = 1.3 * px;
    float cover = 1.0 - smoothstep(-aa, aa, d);

    // around them: a soft field and two sets of slow rings that cross
    float haze = cloud(p * 1.3 + vec2(-t * 0.012, t * 0.008));
    float reach = 1.3 + 1.6 * (1.0 - Energy);
    float fall = exp(-max(d, 0.0) * reach);
    float wave_a = 0.5 + 0.5 * cos(TAU * (max(da, 0.0) * 4.2 - t / 8.0));
    float wave_b = 0.5 + 0.5 * cos(TAU * (max(db, 0.0) * 4.2 - t / 8.0 + 0.5));
    float ring_a = wave_a * wave_a * exp(-max(da, 0.0) * 2.0);
    float ring_b = wave_b * wave_b * exp(-max(db, 0.0) * 2.0);
    vec3 light = vec3(0.035 + 0.13 * fall * w + 0.07 * ring_a + 0.05 * haze,
                      0.020 + 0.13 * fall * (1.0 - w) + 0.07 * ring_b + 0.10 * (1.0 - haze) * (1.0 - fall), 0.0);
    light.rg *= 0.88 + 0.24 * haze;
    light.rg *= 1.0 - 0.28 * exp(-max(d, 0.0) / 0.05);

    if (cover > 0.0) {
        // rounded like two spheres that melted together
        vec2 out_dir = normalize(mix(pb / lb, pa / la, w) + 1e-5);
        float radius = mix(ra.y, ra.x, w);
        float flat_part = clamp(1.0 + d / radius, 0.0, 1.0);
        vec3 n = vec3(out_dir * flat_part, sqrt(max(1.0 - flat_part * flat_part, 0.0)));
        float lamp = clamp(dot(n, normalize(vec3(sun, 0.55))), 0.0, 1.0);
        float rim = pow(1.0 - n.z, 2.2);

        // growth lines in the skin, bent by noise, drifting outward; low contrast, gone when finer than pixels
        float inner_a = -da + 0.30 * (cloud(pa * 2.6) - 0.5);
        float inner_b = -db + 0.30 * (cloud(pb * 2.6 + 7.0) - 0.5);
        float grow = mix(inner_b, inner_a, w) * 30.0 + t / 8.0;
        float fine = 1.0 - smoothstep(0.18, 0.45, fwidth(grow));
        float lines = pow(0.5 + 0.5 * cos(TAU * grow), 3.0) - 0.31;
        float pores = cloud(mix(pb, pa, w) * 6.0) - 0.5;

        float tone = 0.04 + 0.27 * pow(lamp, 1.6);
        tone *= 1.0 + 0.20 * lines * fine * smoothstep(0.02, 0.2, -d) + 0.42 * pores;
        float edge = rim * (0.22 + 0.08 * Snare) * (0.5 + 0.5 * dot(out_dir, -sun) + 0.35);
        float blush = exp(-pow(max(da, db) / 0.20, 2.0));                  // each takes the colour of the other

        float own = mix(w, 1.0 - w, 0.75 * blush);
        vec3 body = vec3(tone * own + edge * (1.0 - w), tone * (1.0 - own) + edge * w, 0.0);
        body.b += pow(clamp(dot(n, normalize(vec3(sun, 1.3))), 0.0, 1.0), 24.0) * 0.10;
        light = mix(light, body, cover);
    }

    // thin bright outline of each body, also inside the other
    float outline_a = exp(-abs(da) / (0.0022 + px)) + 0.35 * exp(-abs(da) / 0.022);
    float outline_b = exp(-abs(db) / (0.0022 + px)) + 0.35 * exp(-abs(db) / 0.022);
    float near_other_a = exp(-pow(max(db, 0.0) / 0.22, 2.0)), near_other_b = exp(-pow(max(da, 0.0) / 0.22, 2.0));
    float catch_light = 0.10 + 0.06 * Snare;
    light.r += outline_a * catch_light * (0.25 + near_other_a);
    light.g += outline_b * catch_light * (0.25 + near_other_b);
    light.b += (outline_a * near_other_a + outline_b * near_other_b) * 0.05;

    float beat_light = meet * (0.06 + 0.14 * Energy + 0.22 * Kick + 0.10 * Drop);
    light += vec3(beat_light * 0.75, beat_light * 0.55, beat_light * 0.20);

    // motes that drift up between them
    vec2 cell = (p + vec2(0.04 * sin(p.y * 5.0 + t * TAU / 32.0), -t * 0.012)) * 11.0;
    vec2 id = floor(cell);
    vec2 f = fract(cell) - 0.5 - 0.55 * (vec2(hash(id + 3.0), hash(id + 9.0)) - 0.5);
    float mote = step(0.82, hash(id)) * smoothstep(0.075, 0.0, length(f)) * exp(-max(d, 0.0) * 3.0);
    light.b += mote * (0.05 + 0.45 * Hat);
    light.r += mote * 0.10;

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
