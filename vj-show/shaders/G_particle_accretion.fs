/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Particle: orbiting dust in perspective around a dark body; inner grains move faster and leave tails. Variant: 0 accretion ring, 1 spiral galaxy from above, 2 wide rings with gaps around a planet, 3 two crossed rings. ParamA viewing angle, ParamB grain size. Beat: the orbits, the view rocks over 64 beats. Kick: a wave of light runs outward. Snare: one sector of grains lights. Hat: single grains flash. Bass: the disc puffs up. Tension: the orbits contract. Drop: the dust is thrown outward and falls back.",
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

// Output is three light amounts: r main, g accent, b white. Screen lengths are in screen heights.

#define TAU 6.2831853
#define FAR 5.0

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(vec2 x) {
    vec2 i = floor(x), f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

// one fifth of the circle, with soft sides
float sector_light(float turn, float which) {
    float away = abs(mod(turn * 5.0 - which - 0.5 + 2.5, 5.0) - 2.5);
    return 1.0 - smoothstep(0.30, 0.70, away);
}

// One disc of grains seen by a camera at distance FAR, `tilt` radians above its plane.
// s: screen point; inner/outer: disc radii; core: radius of the dark body; which: 0 or the number of a second ring.
vec3 disc(vec2 s, float tilt, float lens, float inner, float outer, float core, float which) {
    float px = 1.0 / RENDERSIZE.y;
    float shape = floor(Variant + 0.5);
    float tension = smoothstep(0.0, 1.0, Tension);
    float squeeze = (1.0 - 0.38 * tension) * (1.0 + 0.75 * Drop);
    vec3 fwd = vec3(0.0, -sin(tilt), cos(tilt));
    vec3 up = vec3(0.0, cos(tilt), sin(tilt));
    vec3 eye = -fwd * FAR;
    vec3 ray = normalize(fwd * lens + vec3(s.x, 0.0, 0.0) + up * s.y);
    float along = dot(ray, fwd);

    // where the ray meets the dark body, as a depth along the view
    float mid = dot(eye, ray);
    float inside = mid * mid - FAR * FAR + core * core;
    float wall = inside > 0.0 ? (-mid - sqrt(inside)) * along : 1000.0;

    vec3 light = vec3(0.0);
    float spacing = 0.085;
    float band = (outer - inner) / 14.0;
    float wave_at = mix(outer, inner, Kick);
    float sector_now = mod(floor(Beat), 5.0);

    for (int layer = 0; layer < 2; layer++) {
        float height = (float(layer) - 0.5) * (0.035 + 0.30 * Bass + 0.25 * Drop);
        float t = (height - eye.y) / ray.y;
        if (t <= 0.0) continue;
        vec3 hit = eye + ray * t;
        float radius = length(hit.xz) / squeeze;
        if (radius < inner - band * 1.5 || radius > outer + band * 1.5) continue;
        float angle = atan(hit.x, hit.z) / TAU;
        float home = floor((radius - inner) / band);
        float side = fract((radius - inner) / band) < 0.5 ? -1.0 : 1.0;

        for (int a = 0; a < 2; a++) {                                  // this band and the nearer neighbour
            float i = home + float(a) * side;
            if (i < 0.0 || i > 13.0) continue;
            float mid_r = inner + (i + 0.5) * band;
            float count = floor(TAU * mid_r / spacing);
            float speed = 0.020 * pow(inner / mid_r, 1.5);
            float turned = fract(Beat * speed + hash(vec2(i, which + float(layer) * 7.0)));
            float u = fract(angle + turned) * count;
            for (int b = -1; b <= 1; b++) {
                if (b == 1 && fract(u) < 0.7) continue;               // the next grain cannot reach back this far
                float j = mod(floor(u) + float(b), count);
                vec2 key = vec2(i + 31.0 * float(layer) + 97.0 * which, j);
                float h1 = hash(key), h2 = hash(key + 5.2), h3 = hash(key + 11.7);
                float theta = ((j + 0.5 + (h1 - 0.5) * 0.8) / count - turned) * TAU;
                float rp = mid_r + (h2 - 0.5) * band * 0.9;

                float keep = 0.52;
                if (shape > 0.5 && shape < 1.5) {
                    // two arms wound as a logarithmic spiral
                    float arm = cos(2.0 * (theta + Beat * 0.012) - 6.5 * log(rp));
                    keep = 0.08 + 0.85 * smoothstep(-0.2, 0.9, arm);
                } else if (shape > 1.5 && shape < 2.5) {
                    keep = (i > 3.5 && i < 5.5) || (i > 9.5 && i < 10.5) ? 0.03 : 0.85;
                }
                if (h3 > keep) continue;

                float rs = rp * squeeze;
                float lift = height + (h3 - 0.5) * 0.02;
                vec3 head = vec3(sin(theta) * rs, lift, cos(theta) * rs) - eye;
                float depth = dot(head, fwd);
                if (depth > wall) continue;
                float tail_theta = theta + (0.25 + 0.75 * h2) * spacing * 0.95 / rp;     // behind the grain
                vec3 tail = vec3(sin(tail_theta) * rs, lift, cos(tail_theta) * rs) - eye;
                vec2 A = lens * vec2(head.x, dot(head, up)) / depth;
                vec2 B = lens * vec2(tail.x, dot(tail, up)) / dot(tail, fwd);
                vec2 pa = s - A, ba = B - A;
                float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-7), 0.0, 1.0);
                float d = length(pa - ba * h);

                float big = step(0.965, h1);                              // a few close, soft grains
                float size = lens / depth * mix(0.0018, 0.0062, ParamB) * (0.45 + h2 * 0.9 + 2.2 * big);
                float soft = max(px * 1.2, size * (0.35 + 0.5 * big));
                float dotv = 1.0 - smoothstep(size - soft, size + soft, d);
                dotv *= min(1.0, size / px) * (1.0 - 0.85 * h) * (1.0 - 0.5 * big);
                float near = clamp((FAR + 1.0 - depth) / 2.0, 0.25, 1.0);
                float heat = exp(-(rp - inner) / (outer - inner) * 1.6);
                float bright = dotv * near * (0.40 + 0.85 * heat) * (0.55 + 0.75 * h1);

                float wave = exp(-(rp - wave_at) * (rp - wave_at) / 0.012) * Kick;
                float lit = Snare * sector_light(theta / TAU, sector_now);
                float flash = step(0.90, hash(key + floor(Beat * 2.0))) * Hat;

                float accent = step(0.55, h3 / keep + (heat - 0.5) * -0.6);
                light.r += bright * (1.0 - accent) * (1.0 + 1.6 * wave);
                light.g += bright * accent * (1.0 + 1.6 * wave) + bright * wave * 0.5;
                light.b += bright * (lit * 2.2 + flash * 1.4 + 0.25 * wave) + dotv * (flash * 0.5 + lit * 0.35);
            }
        }
    }

    // thin gas in the plane of the disc
    float t = -eye.y / ray.y;
    if (t > 0.0 && t * along < wall) {
        vec3 hit = eye + ray * t;
        float radius = length(hit.xz) / squeeze;
        float spread = smoothstep(inner * 0.92, inner * 1.12, radius) * (1.0 - smoothstep(outer * 0.6, outer, radius));
        if (spread > 0.0) {
            float swirl = atan(hit.x, hit.z) + Beat * 0.05 - 2.4 * log(radius);
            vec2 ring = vec2(cos(swirl), sin(swirl)) * 2.2;
            float gas = noise(ring + radius * 9.0) * noise(vec2(radius * 38.0, 3.0) + ring * 0.3);
            if (shape > 1.5 && shape < 2.5) gas = noise(vec2(radius * 30.0, 1.0)) * 0.55;
            float wave = exp(-(radius - wave_at) * (radius - wave_at) / 0.006) * Kick;
            float level = spread * gas * (0.45 + 0.55 * exp(-(radius - inner) * 2.5));
            light.r += level * (0.34 + 0.75 * wave);
            light.g += level * wave * 0.25;
            light.b += level * Snare * 0.35 * sector_light(atan(hit.x, hit.z) / TAU, sector_now);
        }
    }
    return light;
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float shape = floor(Variant + 0.5);
    float tension = smoothstep(0.0, 1.0, Tension);
    float rock = sin(Beat * TAU / 64.0);

    float lens = 3.6 * min(1.0, aspect / 1.75);                   // the whole disc stays on a narrow screen
    float tilt = mix(0.14, 0.52, ParamA) + 0.035 * rock;
    float roll = -0.17 + 0.05 * sin(Beat * TAU / 96.0);
    float inner = 0.34, outer = 1.12, core = 0.20;
    if (shape > 0.5 && shape < 1.5) {
        tilt = mix(0.75, 1.45, ParamA) + 0.03 * rock;
        inner = 0.07; outer = 0.78; core = 0.0; roll = 0.35;
    } else if (shape > 1.5 && shape < 2.5) {
        core = 0.33; inner = 0.46; outer = 1.02; roll = 0.30;
    } else if (shape > 2.5) {
        inner = 0.60; outer = 0.84; core = 0.17; roll = 0.62;
    }

    vec2 s = vec2(cos(roll) * p.x - sin(roll) * p.y, sin(roll) * p.x + cos(roll) * p.y);
    vec3 light = disc(s, tilt, lens, inner, outer, core, 0.0);
    if (shape > 2.5) {
        float other = -0.62;
        vec2 s2 = vec2(cos(other) * p.x - sin(other) * p.y, sin(other) * p.x + cos(other) * p.y);
        light += disc(s2, tilt * 0.8, lens, inner * 1.02, outer * 1.02, core, 1.0);
    }

    // the dark body: a thin ring of bent light round it, brighter from above
    float size = lens * core / FAR;
    float len = length(p);
    if (core > 0.0) {
        float d = len - size;
        float above = 0.5 + 0.5 * dot(s / max(len, 1e-4), vec2(0.0, 1.0));
        float rim = 1.0 - smoothstep(0.0, max(1.8 * px, 0.0022), abs(d - 0.004));
        float halo = d > 0.0 ? exp(-d * 34.0) : exp(d * 240.0);
        float behind = d < 0.0 ? smoothstep(0.0, 0.7, light.r + light.g) : 0.0;   // the near side of the disc crosses in front
        light += vec3((rim * (0.25 + 0.75 * above) + halo * above * 0.24) * (0.85 + 0.4 * Kick), halo * above * 0.05, rim * above * above * (0.35 + 0.4 * Kick)) * (1.0 - behind);
        if (shape > 1.5 && shape < 2.5 && d < 0.0) {
            float z = sqrt(max(1.0 - len * len / (size * size), 0.0));
            float sun = max(dot(vec3(p / size, z), normalize(vec3(-0.85, 0.42, -0.22))), 0.0);
            float bands = 0.45 + 0.55 * noise(vec2(s.y / size * 7.0, 2.0 + 0.3 * noise(s * 14.0 + Beat * 0.05)));
            light.rg = max(light.rg, vec2(sun * bands * 0.85, sun * sun * 0.30));
        }
    } else {
        float bulge = exp(-len * len * 420.0);
        light += vec3(bulge * (0.75 + 0.4 * Kick) + exp(-len * 16.0) * 0.14, 0.0, bulge * bulge * 0.8);
    }

    light *= (1.0 - 0.45 * tension) * (1.0 + 0.2 * Drop);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
