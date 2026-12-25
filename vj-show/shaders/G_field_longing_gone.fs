/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field, loss: what was there goes away and leaves its place. Variant: 0 a great disc that comes apart on the wind, 1 torn sheets that drift apart, 2 huge petals that fall from a bare centre, 3 outlines that remain and drift off. ParamA size of the form, ParamB direction of the wind or the tear. Beat: all things drift, fall and turn. Kick: the breaking edge. Snare: the outline of what was there. Hat: glints on the pieces. Bass: gusts and sway. Energy: number of pieces, width of the torn lip. Tension: the pieces hold close. Drop: the break goes deep.",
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

mat2 turn(float a) { return mat2(cos(a), sin(a), -sin(a), cos(a)); }

// The empty air behind everything.
vec3 air(vec2 p) {
    float warp = fbm(p * 1.1 + vec2(Beat * 0.006, 0.0));
    float haze = fbm(vec2(p.x * 1.2 - Beat * 0.012, p.y * 3.2 + warp * 2.5));
    return vec3(0.03 + 0.22 * smoothstep(0.65, -0.55, p.y) + 0.17 * smoothstep(0.35, 0.80, haze),
                0.20 * exp(-length((p - vec2(0.55, -0.35)) * vec2(0.8, 1.7)) * 2.0), 0.0);
}

// One sheet of flakes on the wind. p is in wind space: x along the wind.
// Returns cover, shade of the flake, and a number of its own.
vec3 flakes(vec2 p, float cells, float speed, float amount, float soft, float seed) {
    vec2 q = p * cells - vec2(Beat * speed, 0.0);
    q.y += 0.35 * sin(q.x * 0.9 + seed) + 0.20 * sin(q.x * 2.1 - Beat * 0.15);
    vec2 id = floor(q) + seed;
    float chance = hash(id);
    if (chance > amount) return vec3(0.0);
    vec2 f = fract(q) - 0.5 - (vec2(hash(id + 3.0), hash(id + 5.0)) - 0.5) * 0.34;
    f = turn(hash(id + 7.0) * TAU + Beat * (hash(id + 9.0) - 0.5) * 0.9) * f;
    float flip = 0.30 + 0.70 * abs(cos(Beat * (0.25 + 0.4 * hash(id + 11.0)) + chance * 20.0));
    float size = 0.10 + 0.22 * hash(id + 13.0) * hash(id + 17.0);
    float d = abs(f.x) * 0.8 + abs(f.y) / flip * 0.9 + 0.25 * max(abs(f.x), abs(f.y) / flip) - size;
    return vec3(smoothstep(soft, -soft, d), 0.5 + f.y / size * 0.5, hash(id + 19.0));
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float shape = floor(Variant + 0.5);
    float hold = 1.0 - 0.55 * Tension;
    vec3 light = air(p);

    if (shape < 0.5) {                                          // the disc on the wind
        float radius = mix(0.28, 0.46, ParamA);
        vec2 centre = vec2(-0.19 * aspect, -0.02 + 0.015 * sin(Beat * TAU / 32.0));
        float angle = mix(-0.20, 0.45, ParamB);
        vec2 q = turn(-angle) * (p - centre);                   // x along the wind
        float r = length(p - centre);
        float along = q.x / radius;
        float crumble = fbm(q * 4.5 - vec2(Beat * 0.07, 0.0)) * 0.72 + fbm(q * 19.0 - vec2(Beat * 0.25, 0.0)) * 0.28;
        float eaten = crumble + along * (0.44 * hold + 0.20 * Drop) - 0.54 - 0.04 * Bass;    // above 0: gone
        vec2 grit = q * 85.0 - vec2(Beat * 0.55, 0.0);                                // the edge falls to grains
        grit += (vec2(noise(grit * 0.45), noise(grit * 0.45 + 7.0)) - 0.5) * 2.6;
        vec2 cell = floor(grit);
        vec2 f = fract(grit) - 0.5 - (vec2(hash(cell + 3.0), hash(cell + 5.0)) - 0.5) * 0.4;
        float whole = smoothstep(0.004, -0.004, eaten);
        float shard = step(eaten * 5.5, hash(cell)) * smoothstep(0.08, -0.08, length(f) - 0.62 + eaten * 1.8);
        float body = smoothstep(px * 1.5, -px * 1.5, r - radius) * max(whole, shard * step(eaten, 0.18));
        vec3 n = vec3((p - centre) / radius, sqrt(max(1.0 - r * r / (radius * radius), 0.0)));
        float lit = max(dot(n, vec3(-0.55, 0.60, 0.58)), 0.0);
        float crust = fbm(n.xy / (0.6 + n.z) * 3.5 + fbm(n.xy * 4.0) * 1.5);
        vec3 face = vec3(0.07 + 0.62 * lit * (0.55 + 0.9 * crust), lit * lit * 0.20 + pow(1.0 - n.z, 3.0) * 0.30, 0.0);
        float burn = exp(-max(-eaten, 0.0) / 0.035) * smoothstep(-0.5, 0.5, along);
        face = mix(face, vec3(0.10, 0.75, 0.10), burn * (0.55 + 0.45 * Kick));
        light.r += exp(-abs(r - radius) / 0.10) * 0.10;
        light = mix(light, face, body);
        float ghost = exp(-abs(r - radius) / (0.0020 + 0.002 * Snare)) * (1.0 - body) * smoothstep(-0.2, 0.6, along);
        light.g += ghost * (0.16 + 0.45 * Snare) * (0.5 + 0.8 * noise(vec2(atan(q.y, q.x + 0.001) * 6.0, 2.0)));

        // the pieces: they leave the eaten side and spread
        float downwind = smoothstep(-0.25, 0.35, along) * exp(-max(along - 1.0, 0.0) * 0.30);
        float wide = radius * (0.60 + 0.22 * max(along, 0.0)) * (0.8 + 0.5 * Bass);
        float plume = downwind * exp(-pow((q.y - 0.05 * max(along, 0.0)) / wide, 2.0)) * (1.0 - body * 0.8);
        float amount = plume * (0.60 + 0.55 * Energy + 0.3 * Drop) * hold;
        for (int i = 0; i < 4; i++) {
            float k = float(i);
            float cells = 34.0 - 9.0 * k;
            if (i == 3) cells = 5.0;                            // a few near ones, out of focus
            vec3 f = flakes(q, cells, 0.30 + 0.07 * k, amount * (i == 3 ? 0.45 : 1.0 - 0.10 * k),
                            i == 3 ? 0.10 : px * cells * 1.2, 31.0 * k + 2.0);
            vec3 tint = f.z < 0.35 ? vec3(0.08, 0.62 + 0.3 * f.y, 0.0) : vec3(0.34 + 0.40 * f.y, 0.04, 0.0);
            tint.gb += step(0.92, f.z) * Hat * 0.6;
            light = mix(light, tint, f.x * (i == 3 ? 0.55 : 0.95));
        }
    } else if (shape < 1.5) {                                   // torn sheets
        float apart = (0.5 - 0.5 * cos(Beat * TAU / 64.0)) * hold;
        float lean = mix(-0.45, 0.45, ParamB);
        float x = p.x - p.y * lean;
        float memory = abs(length(p) - mix(0.20, 0.36, ParamA));        // the form that the sheets held
        light.g += exp(-memory / (0.003 + 0.002 * Snare)) * (0.14 + 0.45 * Snare);
        for (int i = 0; i < 6; i++) {
            float n = float(i);                                 // far to near, left and right in turn
            float side = mod(n, 2.0) < 0.5 ? -1.0 : 1.0;
            float rank = floor(n * 0.5);                        // 0 far, 2 near
            float y = p.y + rank * 3.7 + side * 9.0;
            float gap = 0.02 + (0.50 - 0.20 * rank) * (0.25 + 0.75 * apart) * (0.75 + 0.5 * ParamA)
                        + 0.20 * Drop + 0.02 * Bass * sin(y * 3.0 + Beat);
            if (side * x - gap < -0.45) continue;
            float tear = (fbm(vec2(y * 2.6, n)) - 0.5) * 0.34 + (fbm(vec2(y * 17.0, n + 4.0)) - 0.5) * 0.055;
            float from = side * x - gap - tear + 0.03 * sin(Beat * TAU / 32.0 + n * 2.0);     // above 0: on the sheet
            float fibre = noise(vec2(y * 130.0, n));
            float lip = (0.008 + 0.030 * fbm(vec2(y * 9.0, n + 8.0))) * (0.7 + 1.0 * Energy);
            float cover = smoothstep(-px * 1.5, px * 1.5, from + (fibre - 0.5) * 0.010);
            float shadow = exp(-max(-from, 0.0) / (0.025 + 0.02 * rank)) * (1.0 - cover);
            light *= 1.0 - 0.60 * shadow;
            if (cover <= 0.0) continue;
            float grain = fbm(vec2(x * 3.0 + n, y * 3.0)) * 0.7 + noise(vec2(x * 90.0, y * 90.0)) * 0.3;
            float fall = smoothstep(0.0, 0.55, from);
            vec3 sheet = vec3(0.09 + 0.09 * rank + 0.36 * (1.0 - fall), 0.05 * (1.0 - fall), 0.0);
            if (rank > 0.5 && rank < 1.5) sheet = vec3(0.07, 0.11 + 0.34 * (1.0 - fall), 0.0);
            sheet *= 0.72 + 0.56 * grain;
            float raw = smoothstep(lip, lip * 0.3, from) * (0.7 + 0.6 * fibre);
            sheet = mix(sheet, vec3(0.42, 0.30, 0.22 + 0.20 * Kick + 0.5 * Hat * step(0.72, fibre)), clamp(raw, 0.0, 1.0));
            light = mix(light, sheet, cover);
        }
    } else if (shape < 2.5) {                                   // petals that fall
        vec2 centre = vec2(0.0, 0.14);
        vec2 q = p - centre;
        float r = length(q);
        float sector = TAU / 7.0;
        float a = mod(atan(q.x, q.y + 0.0001) + Beat * TAU / 512.0, sector) - sector * 0.5;
        float length_half = mix(0.11, 0.24, ParamA);
        vec2 place = vec2(sin(a), cos(a)) * r;                                        // one of seven empty places
        vec2 u = (place - vec2(0.0, length_half * 1.12)) / length_half;
        float shell = (length(u * vec2(1.75 - 0.35 * u.y, 1.0)) - 1.0) * length_half * 0.7;
        light.g += exp(-abs(shell) / (0.0018 + 0.002 * Snare)) * (0.20 + 0.50 * Snare) + exp(-r / 0.07) * 0.22;
        light.r += exp(-abs(shell) / 0.030) * 0.14;
        float wind = mix(-0.55, 0.55, ParamB);
        for (int i = 0; i < 4; i++) {
            float k = float(i);                                 // far and small to near and large
            float cells = i == 0 ? 8.0 : i == 1 ? 4.8 : i == 2 ? 2.8 : 1.5;
            vec2 g = (p + vec2(-wind * p.y, 0.0)) * cells + vec2(17.0 * k, Beat * (0.085 + 0.012 * k));
            g.x += 0.30 * sin(g.y * 1.3 + k + Beat * TAU / 32.0) * (0.6 + Bass);
            vec2 id = floor(g);
            float chance = hash(id + 41.0 * k);
            if (chance > (0.18 + 0.15 * Energy) * hold + 0.20 * Drop) continue;
            vec2 f = fract(g) - 0.5 - (vec2(hash(id + 3.0), hash(id + 5.0)) - 0.5) * 0.18;
            f = turn(hash(id + 7.0) * TAU + Beat * (hash(id + 9.0) - 0.5) * 0.45) * f;
            float flip = 0.45 + 0.55 * abs(cos(Beat * (0.12 + 0.14 * hash(id + 11.0)) + chance * 20.0));
            float size = 0.25 + 0.08 * hash(id + 13.0);
            vec2 u = vec2(f.x / flip, f.y) / size;
            float half_width = 0.84 * sqrt(max(1.0 - u.y * u.y, 0.0)) * (0.70 + 0.30 * u.y);
            float notch = 0.14 * exp(-u.x * u.x * 30.0) * smoothstep(0.5, 1.0, u.y);
            float d = max(max(abs(u.x) - half_width, u.y + notch - 0.97), -u.y - 0.99) * size;
            float soft = i == 3 ? 0.075 : max(px * cells * 1.3, i == 2 ? 0.008 : 0.0);
            float cover = smoothstep(soft, -soft, d);
            if (cover <= 0.0) continue;
            float cup = smoothstep(0.0, 1.0, abs(u.x) / (half_width + 0.05));
            float vein = noise(vec2(atan(u.x, u.y + 1.6) * 16.0, chance * 90.0));
            float length_light = 0.5 + 0.5 * u.y;
            vec3 petal = chance < 0.20 ? vec3(0.06, 0.20 + 0.55 * length_light, 0.0)
                                       : vec3(0.14 + 0.52 * length_light, 0.14 * (1.0 - length_light), 0.0);
            petal *= (0.62 + 0.50 * cup) * (0.88 + 0.24 * vein) * (0.80 + 0.35 * smoothstep(-0.6, 0.6, u.x + 0.4 * sin(u.y * 2.0)));
            petal.g += smoothstep(0.75, 1.0, cup) * (0.10 + 0.30 * Kick);
            petal.b += Hat * smoothstep(0.85, 1.0, cup) * step(0.7, hash(id + 23.0)) * 0.5;
            light = mix(light, petal, cover * (i == 3 ? 0.72 : i == 0 ? 0.60 : 0.95));
        }
    } else {                                                    // outlines that remain
        float radius = mix(0.20, 0.38, ParamA) * (1.0 + 0.30 * Drop);
        float wind = mix(-1.0, 1.0, ParamB);
        vec2 home = vec2(-0.20 * aspect, -0.06);
        vec2 way = vec2(0.34 * aspect + 0.25, 0.20 * wind) * hold;
        float d = length(p - home) - radius;
        for (int i = 0; i < 11; i++) {
            if (d < -px * 2.0) break;
            float k = float(10 - i) / 11.0 + fract(Beat / 16.0) / 11.0;    // the oldest first
            float id = mod(floor(Beat / 16.0) - float(10 - i), 53.0);
            vec2 q = p - home - way * k * k * 1.9 - way * k * 0.5;
            float fade = (1.0 - k) * smoothstep(0.0, 0.085, k);
            float size = radius * (1.0 + 0.85 * k);
            float spread = 0.5 * (0.10 + 0.80 * k + 0.20 * Bass);      // the most that the wobble moves it
            float width = 0.0020 + 0.030 * k * k + px;
            float out_by = length(q);
            if (out_by > size * (1.0 + spread) + 3.0 * width) continue;
            if (out_by < size * (1.0 - spread) - 0.30) { light = mix(light, vec3(0.03, 0.02, 0.0), 0.22 * fade); continue; }
            float a = atan(q.y, q.x + 0.0001);
            vec2 around = vec2(cos(a), sin(a));
            float wobble = fbm(around * 1.6 + id * 5.0 + Beat * 0.008) - 0.5;
            float line = out_by - size * (1.0 + wobble * (0.10 + 0.80 * k + 0.20 * Bass));
            float brush = fbm(around * 3.0 + id * 11.0 + Beat * 0.012);
            float worn = smoothstep(0.10 + 0.55 * k - 0.25 * Energy, 0.55 + 0.40 * k, brush);
            float stroke = exp(-pow(line / width, 2.0)) * fade * worn;
            float wash = exp(-max(-line, 0.0) / 0.070) * step(line, 0.0) * fade * fade * (0.35 + 0.65 * worn);
            light = mix(light, vec3(0.03, 0.02, 0.0), smoothstep(px * 2.0, -px * 2.0, line) * 0.22 * fade);
            light.r += wash * 0.36 + stroke * 0.60;
            light.g += stroke * (mod(id, 3.0) < 0.5 ? 0.65 : 0.06) * (0.7 + 0.8 * Kick);
        }
        light = mix(light, vec3(0.0), smoothstep(px * 1.5, -px * 1.5, d));
        light.g += exp(-abs(d) / (0.0014 + 0.0012 * Snare)) * (0.40 + 0.45 * Snare);
        vec3 dust = flakes(turn(-0.25 * wind) * p, 22.0, 0.14, 0.16 + 0.20 * Energy, px * 30.0, 5.0);
        light = mix(light, vec3(0.20, 0.50 + 0.5 * Hat, 0.0), dust.x * 0.8 * smoothstep(0.0, 0.3, d));
    }

    light /= 1.0 + 0.30 * Drop + 0.12 * Energy;                 // the grade adds lift and glow
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
