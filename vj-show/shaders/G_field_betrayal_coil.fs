/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field: giant scaled coils slide over each other and close in. Variant: 0 a crossing weave, 1 level bodies that squeeze, 2 one great spiral around a watching eye, 3 two bodies seen very close. ParamA body thickness, ParamB scale size. Beat: the bodies slither. Kick: a swelling travels along them. Snare: the cold rim light flares. Hat: scales glint. Bass: the bodies breathe. Energy: relief. Tension: the coils wind tighter and squeeze. Drop: they loosen and light breaks through.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["field"],
  "INPUTS": [
    {"NAME": "Beat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 100000},
    {"NAME": "Kick", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Snare", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Hat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Bass", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Energy", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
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
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0)), f.x), f.y);
}

// overlapping scales on the skin. u along the body, v around it, in scale units.
// x: height of the scale under this point, y: its own number
vec2 scales(vec2 st) {
    float best = 0.0, id = 0.0;
    // the scale in front covers the one behind: rows are searched from the back
    for (int k = 1; k >= -1; k--) {
        float row = floor(st.y * 2.0) + float(k);
        float u = st.x + 0.5 * mod(row, 2.0);
        vec2 local = vec2(fract(u) - 0.5, st.y - (row + 0.5) * 0.5);
        float d = length(local * vec2(1.55, 1.25));
        if (d < 0.78) {
            best = (0.55 + 0.45 * sqrt(max(1.0 - d * d / 0.61, 0.0))) * (0.75 + 0.50 * (local.y + 0.6));
            best *= smoothstep(0.78, 0.66, d) * 0.75 + 0.25;
            id = hash(vec2(floor(u), row));
        }
    }
    return vec2(best, id);
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float variant = floor(Variant + 0.5);

    float sun_turn = 2.0 + 0.6 * sin(Beat * TAU / 32.0);
    vec3 sun = normalize(vec3(cos(sun_turn) * 0.75, sin(sun_turn) * 0.75, 0.62));

    // behind the bodies: a deep soft cloud
    float cloud = noise(p * 2.1 + vec2(Beat * 0.03, 0.0)) * noise(p * 4.3 - vec2(0.0, Beat * 0.04));
    vec2 light = vec2(0.035 + 0.10 * cloud, 0.03 + 0.20 * cloud);
    light += vec2(0.20, 0.55) * Drop * exp(-dot(p, p) / 0.20) * (0.35 + 3.0 * cloud + 0.5 * noise(p * 9.0));

    int count = variant > 2.5 ? 2 : variant > 1.5 ? 1 : 5;
    float thick = mix(0.09, 0.19, ParamA) * (1.0 + 0.10 * Bass + 0.22 * Tension - 0.20 * Drop);
    float scale_size = mix(0.045, 0.11, ParamB);
    float scale_scale = variant > 2.5 ? 1.6 : 1.0;
    float passing = -0.5 + 2.0 * fract(Beat);        // where the swelling is

    for (int i = 0; i < 5; i++) {
        if (i >= count) break;
        float n = float(i);
        float near = count == 1 ? 1.0 : n / float(count - 1);

        float s, d, radius;
        vec2 across;                                 // screen direction of +d
        if (variant > 1.5 && variant < 2.5) {
            // one body wound round a point
            vec2 v = p - vec2(0.20 + 0.06 * sin(Beat * TAU / 64.0), -0.02);
            float len = max(length(v), 1e-4);
            float turn = atan(v.y, v.x) / TAU;
            float pitch = thick * 2.35 * (1.0 - 0.18 * Tension + 0.45 * Drop);
            float warp = 0.028 * sin(turn * TAU * 3.0 + Beat * TAU / 16.0) * min(len * 3.0, 1.0);
            float u = (len + warp) / pitch - turn - Beat / 48.0;
            float k = floor(u + 0.5);
            d = (u - k) * pitch;
            float total = (len + warp - d) / pitch;  // turns from the middle
            s = TAU * pitch * total * total * 0.5;
            across = v / len;
            radius = pitch * 0.46;
        } else {
            float angle, offset, wave;
            if (variant < 0.5) {
                angle = n < 0.5 ? 1.15 : n < 1.5 ? -0.55 : n < 2.5 ? 2.55 : n < 3.5 ? 0.30 : -1.05;
                offset = n < 0.5 ? -0.42 : n < 1.5 ? 0.30 : n < 2.5 ? 0.22 : n < 3.5 ? -0.27 : 0.46;
                wave = 0.13;
            } else if (variant < 1.5) {
                angle = 0.07 * sin(n * 2.4) + (mod(n, 2.0) < 0.5 ? 0.0 : TAU * 0.5);
                offset = (mod(n * 2.0, 5.0) - 2.0) * 0.235 * (mod(n, 2.0) < 0.5 ? 1.0 : -1.0);
                wave = 0.085;
            } else {
                angle = n < 0.5 ? -0.42 : 0.62;
                offset = n < 0.5 ? 0.24 : -0.17;
                wave = 0.10;
            }
            angle += 0.07 * sin(Beat * TAU / 64.0 + n * 1.9);
            offset *= 1.0 - 0.45 * Tension + 0.35 * Drop;
            vec2 dir = vec2(cos(angle), sin(angle));
            across = vec2(-dir.y, dir.x);
            s = dot(p, dir);
            float t = dot(p, across) - offset;
            float w1 = 2.6 + 0.5 * n + 1.6 * Tension * 0.0, w2 = 5.3 - 0.4 * n;
            float ph1 = s * w1 + n * 2.1 + Beat * TAU / 24.0;
            float ph2 = s * w2 + n * 4.7 - Beat * TAU / 32.0;
            float amp = wave * (1.0 + 0.55 * Tension);
            float centre = amp * (sin(ph1) + 0.35 * sin(ph2));
            float slope = amp * (w1 * cos(ph1) + 0.35 * w2 * cos(ph2));
            d = (t - centre) / sqrt(1.0 + slope * slope);
            radius = thick * (0.60 + 0.55 * near) * (variant > 2.5 ? 1.9 : 1.0) * (1.0 + 0.10 * sin(s * 2.3 + n * 3.0));
            s -= Beat / 16.0 * (mod(n, 2.0) < 0.5 ? 1.0 : -1.0);
        }

        float raw = variant > 1.5 && variant < 2.5 ? dot(p, vec2(0.8, 0.6)) : dot(p, vec2(-across.y, across.x)) * -1.0;
        float swell = sqrt(Kick) * exp(-pow((raw - passing) / 0.22, 2.0));
        radius *= 1.0 + (variant > 1.5 && variant < 2.5 ? 0.07 : 0.24) * swell;

        float soft = px * (1.0 + 9.0 * (1.0 - near) * (1.0 - near));
        float cover = 1.0 - smoothstep(-soft, soft, abs(d) - radius);

        // the body shades what lies under it
        light *= 1.0 - 0.80 * exp(-max(abs(d) - radius, 0.0) / (0.025 + 0.050 * near)) * (1.0 - cover);
        if (cover <= 0.0) continue;

        float h = clamp(d / radius, -0.999, 0.999);
        float up = sqrt(1.0 - h * h);
        vec3 normal = vec3(across * h, up);

        // skin: the arc round the body keeps the scales true on the curve
        float unit = scale_size * scale_scale * (0.75 + 0.35 * near);
        vec2 st = vec2(s / (unit * 1.15) + asin(h) * 0.9, asin(h) * radius / unit);
        vec2 skin = scales(st);
        float fade = smoothstep(0.10, 0.45, up) * (1.0 - smoothstep(0.10, 0.28, px / unit)) * (0.45 + 0.55 * near);
        float belly = smoothstep(0.38, 0.62, h) * (variant > 1.5 && variant < 2.5 ? 0.0 : 1.0);
        float ridge = mix(0.80, skin.x, fade);
        if (belly > 0.0) {
            float plate = fract(s / (unit * 1.30) - h * h * 1.4);
            ridge = mix(ridge, 0.80 + 0.30 * sqrt(plate) * smoothstep(1.0, 0.90, plate) * fade, belly);
        }

        float diffuse = max(dot(normal, sun), 0.0);
        float shine = pow(max(dot(normal, normalize(sun + vec3(0.0, 0.0, 1.0))), 0.0), 22.0);
        // broad patterns that run with the body
        float patch_of = noise(vec2(s * 4.0 + n * 9.0, h * 2.2));
        float tone = (0.035 + 0.72 * diffuse * diffuse) * ridge * (0.62 + 0.75 * patch_of);
        tone *= (0.42 + 0.58 * near) * (0.72 + 0.40 * Energy);
        tone += shine * 0.20 * ridge * near;

        vec2 body = vec2(tone, 0.02 * tone) * (1.0 + 1.0 * swell);
        // the cold light from behind, on the far side of the body
        float rim = pow(1.0 - up, 1.6) * max(dot(-across * sign(h), sun.xy) * 0.8 + 0.45, 0.0);
        body.y += rim * (0.30 + 0.85 * Snare) * (0.55 + 0.45 * ridge) * (0.45 + 0.55 * near);
        body.x *= 1.0 - 0.6 * pow(1.0 - up, 1.5);
        // saddles of the second colour along the back
        float saddle = smoothstep(0.56, 0.68, noise(vec2(s * 3.1 - n * 5.0, h * 1.1 + 3.0))) * smoothstep(0.75, 0.35, abs(h));
        body = mix(body, vec2(0.10, 0.80) * tone * 1.5, saddle * 0.4);

        float glint = step(0.86, hash(vec2(skin.y * 91.0, floor(Beat * 2.0)))) * Hat * fade * smoothstep(0.55, 0.95, skin.x);
        body.y += glint * 0.45 * diffuse;

        light = mix(light, body, cover);
    }

    float white = 0.0;
    if (variant > 1.5 && variant < 2.5) {
        // the eye in the middle of the spiral: the slit narrows with the kick and the build
        vec2 v = p - vec2(0.20 + 0.06 * sin(Beat * TAU / 64.0), -0.02);
        float len = length(v);
        float open = 0.13 + 0.035 * Drop;
        float lid = len - open;
        light *= 1.0 - 0.85 * exp(-max(lid, 0.0) / 0.035) * step(0.0, lid);
        float inside = 1.0 - smoothstep(-px, px, lid);
        vec2 ray = v / max(len, 1e-4);
        float fibre = noise(ray * 17.0 + vec2(len * 14.0 - Beat * 0.25, 0.0)) * 0.6 + noise(ray * 41.0 + vec2(len * 30.0, 5.0)) * 0.4;
        float r = len / open;
        vec2 iris = vec2((0.12 + 0.95 * fibre * fibre) * (1.0 - 0.75 * r * r), 0.55 * smoothstep(0.55, 1.0, r) * fibre);
        iris.x += 0.35 * exp(-pow((r - 0.42) / 0.14, 2.0));
        float slit = open * (0.20 - 0.09 * Tension - 0.06 * Kick + 0.22 * Drop);
        float pupil = length(vec2(v.x * open * 0.82 / max(slit, 0.004), v.y)) - open * 0.82;
        iris *= smoothstep(-px * 2.0, px * 2.0, pupil);
        iris.y += 0.75 * exp(-abs(pupil) / 0.004);
        iris *= 1.0 - 0.7 * smoothstep(0.75, 1.0, r);
        light = mix(light, iris, inside);
        light.y += 0.70 * exp(-abs(lid) / 0.0035);
        white = inside * exp(-dot(v - vec2(-0.045, 0.048), v - vec2(-0.045, 0.048)) / 0.00016) * 0.8;
    }

    gl_FragColor = vec4(clamp(vec3(light, white), 0.0, 1.0), 1.0);
}
