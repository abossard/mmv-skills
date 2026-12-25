/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field, melancholy: heavy forms that sink, rain and fog. Variant: 0 a great body that sinks into water, 1 a low cloud that hangs over water, 2 rain on a window, 3 washes of pigment that run down. ParamA size of the form, the drops or the runs, ParamB height of the water and the cloud, or fog on the glass. Beat: all things sink and fall. Kick: one ring on the water, or the wet edges. Snare: cold light on the rim. Hat: rain glints. Bass: depth of the ripples, the sag, the swell of far lights. Energy: rain and drops. Tension: the weight comes lower, the glass fogs. Drop: pale light breaks in from above.",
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

// the body of a cloud: round, turned octaves
float billow(vec2 p) {
    float sum = 0.0, weight = 0.52;
    for (int i = 0; i < 5; i++) {
        sum += weight * noise(p);
        p = mat2(1.6, 1.2, -1.2, 1.6) * p + 3.1;
        weight *= 0.50;
    }
    return sum;
}

// thin falling rain: slanted columns of short soft streaks
float rain(vec2 p, float scale, float speed, float aa) {
    vec2 q = vec2((p.x + p.y * 0.16) * scale, p.y * scale * 0.09 + Beat * speed);
    float column = floor(q.x);
    q.y += hash(vec2(column, 5.0)) * 7.0;
    float f = fract(q.y);
    float across = exp(-pow((fract(q.x) - 0.5) / max(0.10, aa * scale), 2.0));
    float along = smoothstep(0.0, 0.5, f) * smoothstep(0.75, 0.5, f);
    return across * along * step(0.55, hash(vec2(column, floor(q.y))));
}

// The world over the water; q.y is the height above the water line.
vec3 weather(vec2 q, float shape, float px) {
    float high = max(q.y, 0.0);
    float warp = fbm(q * 2.0 + vec2(0.0, Beat * 0.016));
    float fog = fbm(vec2(q.x * 1.2 + Beat * 0.008 + warp, high * 5.0 + warp * 2.0 + Beat * 0.012));
    vec3 light = vec3(0.04 + 0.28 * exp(-high * 3.0) + 0.22 * smoothstep(0.35, 0.85, fog), 0.0, 0.0);
    light.g += 0.55 * Drop * smoothstep(0.1, 1.0, high) * (0.5 + fog);
    float sag = 0.20 * Tension;

    if (shape < 0.5) {                                          // the great body
        float radius = mix(0.28, 0.52, ParamA);
        float sink = 0.5 - 0.5 * cos(Beat * TAU / 128.0);
        vec2 centre = vec2(0.10, radius * (0.62 - 0.55 * sink) - sag * 0.6);
        vec2 u = (q - centre) / radius;
        float r = length(u);
        float cover = smoothstep(px * 2.0, -px * 2.0, (r - 1.0) * radius);
        vec3 n = vec3(u, sqrt(max(1.0 - r * r, 0.0)));
        float lit = max(dot(n, vec3(-0.53, 0.66, 0.53)), 0.0);
        vec2 skin = n.xy / (0.55 + n.z) + vec2(Beat * 0.006, 0.0);
        float crust = fbm(skin * 3.0 + fbm(skin * 5.0));
        float pit = fbm(skin * 9.0 + 4.0);
        float rim = pow(1.0 - n.z, 4.0) * smoothstep(-0.5, 0.9, dot(u, vec2(-0.55, 0.83)));
        vec3 body = vec3(0.015 + 0.55 * lit * (0.45 + 0.9 * crust) * (0.75 + 0.5 * pit),
                         lit * lit * 0.20 * crust + rim * (0.55 + 0.45 * Snare), rim * lit * 0.3);
        light.g += exp(-max(r - 1.0, 0.0) * 4.0) * 0.22 * (0.4 + 0.6 * smoothstep(-0.6, 1.0, u.y)) * (1.0 - cover);
        light = mix(light, body, cover);
        float veil = smoothstep(0.45, 0.80, fbm(vec2(q.x * 1.6 - Beat * 0.022, q.y * 9.0 + warp * 2.5)));
        light = mix(light, vec3(0.34, 0.06, 0.0), veil * exp(-high * 4.5) * 0.85);
    } else {                                                    // the low cloud
        for (int i = 0; i < 3; i++) {
            float n = float(i);                                 // far to near, each hangs higher up
            float scale = 3.4 - 0.9 * n;
            vec2 x = vec2(q.x * scale * 0.75 + n * 11.3 + Beat * (0.004 + 0.004 * n) * (mod(n, 2.0) < 0.5 ? 1.0 : -1.0),
                          q.y * scale * 1.45 + n * 5.0 + Beat * (0.003 + 0.002 * n));
            x += (vec2(noise(x * 1.1 + Beat * 0.006), noise(x * 1.1 + 9.0 - Beat * 0.004)) - 0.5) * 1.1;
            float body = billow(x);
            float under = billow(x - vec2(0.02, 0.22));
            float base = 0.17 + 0.17 * n - (ParamB - 0.5) * 0.14 - sag - 0.05 * Bass * sin(q.x * 3.0 + n);
            float weight = body - 0.50 + (q.y - base) * (2.4 - 0.5 * ParamA);
            float cover = smoothstep(-0.02, 0.05 + 0.07 * (2.0 - n) / 2.0, weight);
            float lit = clamp((body - under) * 4.6 + 0.18, 0.0, 1.0);
            float edge = exp(-max(weight, 0.0) / 0.14);
            vec3 mass = vec3(0.015 + 0.035 * (2.0 - n) + lit * lit * (0.34 + 0.13 * n),
                             edge * lit * (0.48 + 0.45 * Snare) + 0.40 * Drop * edge, 0.0);
            light = mix(light, mass, cover);
        }
        float shaft = noise(vec2((q.x + q.y * 0.16) * 6.0 + Beat * 0.02, 1.0));
        shaft *= noise(vec2((q.x + q.y * 0.16) * 17.0 - Beat * 0.03, 8.0));
        light.r += shaft * smoothstep(0.34, 0.02, high) * 0.45 * (0.4 + Energy);
    }
    return light;
}

// Soft lights behind a wet window.
vec3 outside(vec2 p) {
    float fog = fbm(p * 1.7 + vec2(Beat * 0.01, Beat * 0.006));
    vec3 light = vec3(0.05 + 0.34 * smoothstep(0.6, -0.5, p.y) * (0.6 + 0.8 * fog), 0.0, 0.0);
    light.g += exp(-pow(p.y + 0.12, 2.0) * 18.0) * 0.16 * fog + 0.45 * Drop * smoothstep(-0.2, 0.6, p.y);
    for (int i = 0; i < 9; i++) {
        float n = float(i);
        vec2 at = vec2(sin(n * 2.4 + 1.0) * 0.82 + 0.03 * sin(Beat * TAU / 64.0 + n),
                       -0.12 + 0.24 * sin(n * 4.7) - fract(n * 0.37 + Beat / 256.0) * 0.10);
        float size = (0.045 + 0.075 * hash(vec2(n, 2.0))) * (1.0 + 0.20 * Bass);
        float d = length(p - at);
        float spot = smoothstep(size * 1.25, size * 0.55, d) * (0.6 + 0.4 * smoothstep(size * 0.4, size, d));
        light += mod(n, 3.0) < 0.5 ? vec3(0.0, 0.42 * spot, 0.0) : vec3(0.30 * spot, 0.05 * spot, 0.0);
    }
    return light;
}

// One layer of drops. xy: the bend of the view through a drop, z: the drop, w: the cleared trail.
vec4 drops(vec2 p, float scale, float seed, float px) {
    vec2 q = p * scale * vec2(1.0, 0.42);
    q.y += hash(vec2(floor(q.x) + seed, 1.0)) * 5.0;
    vec2 id = floor(q) + seed;
    vec2 f = fract(q) - 0.5;
    float chance = hash(id);
    float time = fract(Beat / (12.0 + 12.0 * hash(id + 3.0)) + chance);
    float fall = 0.36 - 0.72 * (time + 0.06 * sin(time * TAU * 2.0));          // it sticks, then it runs
    float wander = (hash(id + 7.0) - 0.5) * 0.45;
    float line = wander + 0.05 * sin(f.y * 9.0 + chance * TAU);
    vec2 d = vec2(f.x - line, (f.y - fall) / 0.42);
    float radius = 0.17 + 0.13 * hash(id + 11.0);
    d.y *= d.y > 0.0 ? 0.82 : 1.12;
    float len = length(d);
    float soft = px * scale * 1.5;
    float here = smoothstep(-0.04, 0.04, hash(id + 17.0) - 0.55 + 0.45 * Energy) * smoothstep(0.0, 0.06, time) * smoothstep(1.0, 0.90, time);
    float drop = smoothstep(radius + soft, radius - soft, len) * here;
    float above = smoothstep(fall, fall + 0.04, f.y) * smoothstep(0.5, fall + 0.04, f.y);
    float wet = smoothstep(radius * 0.75, radius * 0.25, abs(f.x - line)) * above * here;
    float bead = smoothstep(0.34, 0.18, length(vec2((f.x - line) * 2.4, fract(f.y * 7.0 + chance) - 0.5))) * wet;
    float any = max(drop, bead * 0.8);
    vec2 bend = mix(vec2((f.x - line) * 2.4, fract(f.y * 7.0 + chance) - 0.5) * 0.08, d / radius * 0.16, drop);
    return vec4(bend * any, any, wet);
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float shape = floor(Variant + 0.5);
    vec3 light;

    if (shape < 1.5) {                                          // over water
        float level = mix(-0.34, -0.10, ParamB);
        float d = level - p.y;
        if (d < 0.0) {
            light = weather(vec2(p.x, -d), shape, px);
        } else {
            float z = 0.20 / (d + 0.01);
            vec2 w = vec2(p.x * z, z);
            float ripple = noise(vec2(w.x * 7.0, w.y * 22.0 + Beat * 0.16)) - 0.5;
            ripple *= 1.0 / (1.0 + pow(z * z * 110.0 * px, 2.0));
            float age = fract(Beat);
            float phase = floor(Beat);
            vec2 from = w - vec2((hash(vec2(phase, 1.0)) - 0.5) * 1.4, 0.35 + 0.8 * hash(vec2(phase, 2.0)));
            float r = length(from * vec2(1.0, 1.3));
            float ring = exp(-pow((r - 0.04 - age * 0.55) / (0.014 + 0.030 * age), 2.0)) * (1.0 - age) * smoothstep(0.0, 0.25, age);
            vec2 q = vec2(p.x + ripple * (0.02 + 0.07 * d) * (0.6 + 1.1 * Bass) + ring * 0.015,
                          d * 0.85 + ripple * 0.035 * (0.6 + Bass) + ring * 0.03);
            light = weather(q, shape, px * (1.0 + 8.0 * d));
            light *= 0.78 - 0.34 * smoothstep(0.0, 0.5, d);
            light.r += max(ripple, 0.0) * 0.14 * smoothstep(0.0, 0.1, d);
            light.g += ring * 0.28;
        }
        light.g += (exp(-abs(d) / 0.0025) * (0.10 + 0.20 * Snare) + exp(-abs(d) / 0.020) * 0.80 * Kick * step(shape, 0.5)) * exp(-p.x * p.x * 0.8);
        float fall = rain(p, 46.0, 1.7, px) + 0.6 * rain(p + 3.0, 84.0, 1.3, px);
        light.g += fall * (0.05 + 0.13 * Energy + 0.22 * Hat) * (1.0 - 0.8 * Drop);
    } else if (shape < 2.5) {                                   // the window
        float scale = mix(9.0, 4.5, ParamA);
        vec4 near = drops(p, scale, 0.0, px);
        vec4 small = drops(p + vec2(1.37, 2.9), scale * 2.1, 40.0, px);
        vec2 bend = near.xy + small.xy * 0.6 * (1.0 - near.z);
        float drop = max(near.z, small.z * 0.9);
        float clear = clamp(near.w + small.w * 0.7, 0.0, 1.0);
        vec3 behind = outside(p);
        float mist = fbm(p * 3.0 + vec2(0.0, Beat * 0.012));
        light = behind * 0.78 + vec3(0.02 + 0.10 * ParamB + 0.10 * Tension + 0.07 * mist, 0.015, 0.0);   // fogged glass
        light = mix(light, behind * 1.12, clear * 0.8);
        if (drop > 0.0) {
            vec3 lens = outside(p * 0.6 - bend * 2.6) * 1.25;
            float edge = smoothstep(0.03, 0.16, length(bend));
            lens *= 1.0 - 0.75 * edge * smoothstep(-0.02, 0.10, bend.y);        // the dark upper rim
            float glint = exp(-dot(bend - vec2(-0.05, -0.07), bend - vec2(-0.05, -0.07)) * 900.0);
            lens += vec3(0.0, 0.22, 0.0) * smoothstep(0.02, -0.12, bend.y) + glint * vec3(0.1, 0.5, 0.3) * (0.5 + Hat);
            lens.g += edge * smoothstep(0.02, -0.10, bend.y) * (0.20 + 0.35 * Snare + 0.20 * Kick);
            light = mix(light, lens, drop);
        }
        vec2 grid = p * 62.0;
        vec2 cell = floor(grid);
        float bead = step(0.72, hash(cell)) * smoothstep(0.24, 0.10, length(fract(grid) - 0.5 - 0.7 * (vec2(hash(cell + 3.0), hash(cell + 9.0)) - 0.5))) * (1.0 - clear);
        light.r += bead * (fract(grid.y) - 0.35) * 0.20;
        light.g += bead * smoothstep(0.55, 0.30, fract(grid.y)) * (0.07 + 0.20 * Hat);
    } else {                                                    // washes that run down
        float fallen = Beat / 24.0;
        float bleed = fbm(vec2(p.x * 38.0, p.y * 4.0 + Beat * 0.06));
        vec3 front = vec3(0.0);
        float behind = 1.0;                                     // how much still shows through
        for (int i = 0; i < 6; i++) {
            float slide = float(i) + fract(fallen);             // the newest and highest first
            float id = mod(floor(fallen) - float(i), 97.0);
            float wobble = fbm(vec2(p.x * 1.3 + id * 7.0, Beat * 0.008)) - 0.5;
            float edge = 0.72 - slide * (0.24 + 0.02 * ParamB) + wobble * (0.34 + 0.14 * Bass)
                         - 0.05 * Tension * sin(p.x * 3.0 + id);
            float tongue = smoothstep(0.55, 0.98, noise(vec2(p.x * 3.6 + id * 3.0, id)));
            edge -= tongue * (0.06 + 0.30 * ParamA) * (0.75 + 0.25 * sin(Beat * TAU / 64.0 + id));
            float inside = p.y - edge + (bleed - 0.5) * 0.016;   // above 0: in this wash
            if (inside < -0.45) continue;
            float cover = smoothstep(-px * 3.0, px * 3.0, inside);
            // runs below the edge: broad where they leave the wash, thin and wandering lower down
            float column = floor(p.x * 11.0 + id * 0.37);
            float chance = hash(vec2(column, id));
            float middle = (column - id * 0.37 + 0.3 + 0.4 * hash(vec2(column, id + 5.0))) / 11.0;
            float longest = step(0.56, chance) * chance * chance * (0.10 + 0.30 * ParamA) * smoothstep(0.0, 4.0, slide);
            float below = max(-inside, 0.0);
            float along = clamp(below / (longest + 0.001), 0.0, 1.0);
            float thick = (0.0025 + 0.0035 * hash(vec2(id, column))) * (1.0 - 0.45 * along + 2.6 * exp(-below * 60.0)
                          + 0.5 * smoothstep(0.80, 0.93, along));
            float across = abs(p.x - middle - 0.006 * (noise(vec2(p.y * 26.0, column + id)) - 0.5));
            float run = smoothstep(thick + px * 1.5, thick - px * 1.5, across) * smoothstep(1.0, 0.93, along);
            run *= step(inside, 0.0) * step(0.02, longest);
            cover = max(cover, run * (0.75 - 0.25 * along));
            float shade = exp(-max(-inside, 0.0) / 0.030) * (1.0 - cover);   // the sheet throws a shadow
            float solid = cover * 0.90 * smoothstep(6.0, 5.0, slide);
            float veil = 1.0 - 0.45 * shade * smoothstep(5.0, 4.0, slide);
            if (solid <= 0.0) { behind *= veil; continue; }
            float tide = exp(-max(inside, 0.0) / 0.012);          // pigment that collects at the wet edge
            float depth = exp(-max(inside, 0.0) / 0.17);
            float grain = fbm(vec2(p.x * 7.0 + id, inside * 3.0) + fbm(p * 5.0 + id) * 1.5);
            float kind = mod(id, 3.0);
            float amount = (0.04 + 0.50 * depth) * (0.25 + 1.5 * grain);
            vec3 wash = kind < 0.5 ? vec3(amount * 0.25, amount * 0.75, 0.0) : vec3(amount, 0.0, 0.0);
            wash.g += tide * (0.08 + 0.22 * Kick + 0.30 * Snare);
            wash.r += tide * 0.14;
            front += wash * (solid * behind);
            behind *= (1.0 - solid) * veil;
            if (behind < 0.02) break;
        }
        light = front + vec3(0.05 + 0.10 * fbm(p * 2.0), 0.0, 0.0) * behind;
        light.g += 0.45 * Drop * smoothstep(-0.2, 0.5, p.y) * (0.4 + bleed);
        light *= 0.88 + 0.24 * noise(p * 230.0);                   // granulation
        light.b += rain(p, 52.0, 1.1, px) * Hat * 0.20;
    }

    light /= 1.0 + 0.30 * Drop + 0.12 * Energy;                 // the grade adds lift and glow
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
