/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Fluid: ink plumes in dark water, one launch every 8 beats, the one before ages behind it in the accent light. Variant: 0 rising plume, 1 two jets that meet, 2 bloom seen from above, 3 three thin columns. ParamA curl, ParamB plume size. Beat: launch and rise. Kick: brightness of the leading front. Snare: an inner contour lights. Hat: motes carried in the ink. Bass: swirl at the core. Tension: the plume narrows and dims. Drop: a pressure ring leaves the source.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["fluid"],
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

float fbm(vec2 p) { return 0.57 * noise(p) + 0.29 * noise(p * 2.03 + 7.1) + 0.14 * noise(p * 4.11 + 3.7); }

vec2 turn(vec2 v, float a) { return vec2(cos(a) * v.x - sin(a) * v.y, sin(a) * v.x + cos(a) * v.y); }

// One plume in its own frame: the source is the origin, it travels along +y.
// Returns x: body light, y: front line, z: inner contour, w: motes.
vec4 plume(vec2 q, float age, float seed, float reach, float size, float curl) {
    float h = reach * (1.0 - exp(-2.3 * age));
    float w = size * (0.30 + 0.70 * (1.0 - exp(-2.0 * age)));
    // nothing far from the plume, so most of the screen costs nothing
    if (abs(q.x) > w * 3.4 || q.y > h + w * 2.2 || q.y < -0.05) return vec4(0.0);

    float rough = 0.012 + 0.030 * age;
    q += (vec2(fbm(q * 9.0 + seed), fbm(q * 9.0 + seed + 19.0)) - 0.5) * rough * 2.0;

    vec2 v = q - vec2(0.05 * sin(seed * 2.4) * age, h);
    float side = v.x < 0.0 ? -1.0 : 1.0;
    v.x = abs(v.x);
    vec2 eye = vec2(w * 0.95, -w * 0.30);
    vec2 d = v - eye;
    float strength = curl * (1.0 + 0.22 * sin(seed * 5.0 + side)) * (1.0 - exp(-2.5 * age));
    d = turn(d, strength * exp(-dot(d, d) / (w * w * 0.85)));
    v = eye + d;
    // a second small eye rolls the lower lip under
    vec2 eye2 = vec2(w * 0.42, -w * 0.95);
    d = v - eye2;
    d = turn(d, -0.45 * strength * exp(-dot(d, d) / (w * w * 0.22)));
    v = eye2 + d;

    float cap = (length(v / vec2(1.62, 0.56)) - w) * 0.62;
    float neck = w * (0.07 + 0.16 * exp(-max(q.y, 0.0) * 7.0));
    float lean = 0.05 * sin(seed * 2.4) * age * clamp(q.y / max(h, 0.01), 0.0, 1.0);
    float stem = max(abs(q.x - lean) - neck, max(-q.y, q.y - h + w * 0.25));   // straight, so it stays joined to the head
    float blend = clamp(0.5 + 0.5 * (stem - cap) / (w * 0.5), 0.0, 1.0);
    float shape = mix(stem, cap, blend) - w * 0.5 * blend * (1.0 - blend);

    float aa = 1.4 / RENDERSIZE.y;     // not fwidth: the early return above leaves no valid neighbour
    float inside = 1.0 - smoothstep(-aa, aa, shape);

    float flow = fbm(vec2(v.x * 30.0 + seed, (v.y + h * 0.35) * 8.0 - age * 1.4));
    float streak = smoothstep(0.44, 0.78, flow);
    float rim = exp(min(shape, 0.0) / (w * 0.16));
    float body = inside * (0.09 + 0.62 * streak * streak + 0.24 * rim);

    float lead = 0.22 + 0.78 * smoothstep(-w * 0.8, w * 0.45, v.y) * smoothstep(0.0, w, q.y);
    float front = (1.0 - smoothstep(0.0, max(aa * 1.6, 0.0017), abs(shape))) * lead;
    front += exp(-max(shape, 0.0) / (w * 0.10)) * (1.0 - inside) * 0.16 * lead;

    float ring = abs(shape + w * 0.20 - (flow - 0.5) * w * 0.35);
    float contour = (1.0 - smoothstep(0.0, max(aa * 1.5, 0.0016), ring)) * step(shape, 0.0);

    vec2 cell = vec2(v.x, v.y) * 58.0 + seed;
    vec2 jitter = vec2(hash(floor(cell)), hash(floor(cell) + 3.3)) - 0.5;
    float mote = 1.0 - smoothstep(0.05, 0.05 + aa * 70.0, length(fract(cell) - 0.5 - jitter * 0.6));
    mote *= step(0.80, hash(floor(cell) + 8.8)) * exp(-max(shape, 0.0) / (w * 0.35));

    return vec4(body, front, contour, mote);
}

// Where the plume frame of a variant lies: xy = local coordinates, z = how far the plume travels.
vec3 layout_of(vec2 p, float aspect, float shape, float slot) {
    if (shape < 0.5) return vec3(p.x, p.y + 0.47, 0.70);
    if (shape < 1.5) return vec3(p.y * (p.x < 0.0 ? 1.0 : -1.0), aspect * 0.5 - abs(p.x), aspect * 0.5 - 0.13);
    if (shape < 2.5) {
        float sector = TAU / 5.0;
        float a = atan(p.x, p.y) + 0.10 * sin(Beat * TAU / 64.0) + slot * sector * 0.5;
        a = mod(a + sector * 0.5, sector) - sector * 0.5;
        return vec3(length(p) * sin(a), length(p) * cos(a) - 0.04, 0.31);
    }
    float column = clamp(floor(p.x / (aspect * 0.30) + 0.5), -1.0, 1.0);
    return vec3(p.x - column * aspect * 0.30, p.y + 0.47, column == 0.0 ? 0.72 : 0.56);
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float shape = floor(Variant + 0.5);
    float tension = smoothstep(0.0, 1.0, Tension);

    float size = mix(0.11, 0.21, ParamB) * (1.0 - 0.35 * tension);
    if (shape > 1.5) size *= shape < 2.5 ? 0.55 : 0.54;
    float curl = mix(2.5, 7.0, ParamA) + 2.2 * Bass + 2.0 * tension;

    float cycle = Beat / 8.0;
    float launch = floor(cycle);
    vec3 light = vec3(0.0);

    for (int i = 0; i < 2; i++) {
        float older = float(i);
        float age = fract(cycle) + older;
        float seed = mod(launch - older, 37.0) * 1.7;
        vec3 at = layout_of(p, aspect, shape, mod(launch - older, 2.0));
        float life = smoothstep(0.0, 0.05, age) * (1.0 - smoothstep(1.0, 1.85, age));
        // every term depends on the age only, so nothing jumps when a plume becomes the older one
        float aged = smoothstep(0.80, 1.30, age);
        vec4 ink = plume(at.xy, age, seed, at.z, size * (1.0 + 0.25 * aged), curl) * life;
        float front = ink.y * (0.55 + 0.55 * Kick);
        float young = 1.0 - aged;
        light.r += (ink.x * (0.85 + 0.25 * Kick) + front) * young;
        light.g += ink.z * Snare * mix(0.9, 0.5, aged)
                 + (ink.x * 0.55 + ink.y * 0.22) * aged * (1.0 - 0.6 * min(light.r, 1.0));
        light.b += front * front * (0.25 + 0.5 * Kick) * young + ink.w * Hat * mix(1.0, 0.5, aged);
    }

    // the still anchor: the source of the ink
    vec3 at = layout_of(p, aspect, shape, 0.0);
    float mouth = exp(-(at.x * at.x * 900.0 + at.y * at.y * 2600.0));
    light.r += mouth * (0.35 + 0.45 * Kick);
    light.b += mouth * mouth * 0.5;

    float travelled = length(at.xy) - 0.9 * (1.0 - Drop);
    float ring = exp(-travelled * travelled / (0.00002 + 0.0007 * (1.0 - Drop))) * Drop;
    light += vec3(ring * 0.65, 0.0, ring * 0.35);

    light *= (1.0 - 0.45 * tension) * (0.85 + 0.3 * Drop);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
