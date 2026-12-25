/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Particle: dust in four depths of field around one hairline thread. Variant: 0 horizon, 1 standing pillar, 2 halo ring, 3 diagonal river. ParamA dust amount, ParamB width of the cloud. Beat: the dust drifts, a knot of light runs along the thread once per 16 beats. Kick: light of the knot and thread. Snare: the cloud breathes apart. Hat: single grains glint. Bass: the thread vibrates like a string. Tension: the dust is drawn onto the thread. Drop: the grains scatter to the whole screen and return, the haze clears and the thread stays lit.",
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

float noise(vec2 x) {
    vec2 i = floor(x), f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

// The thread: x = signed distance across it, y = position along it.
vec2 thread(vec2 p, float shape, float swing) {
    vec2 at;
    if (shape < 0.5) at = vec2(p.y + 0.05, p.x);
    else if (shape < 1.5) at = vec2(p.x, p.y);
    else if (shape < 2.5) {
        float a = atan(p.x, p.y);
        at = vec2(length(p) - 0.30, a * 0.30);
    } else {
        at = vec2(dot(p, vec2(-0.34, 0.94)), dot(p, vec2(0.94, 0.34)));
        at.x -= 0.10 * sin(at.y * 3.4 + Beat * TAU / 64.0);
    }
    // a slow bend, and a standing wave that the bass plucks
    float loop_on = shape > 1.5 && shape < 2.5 ? TAU * 0.30 : 0.0;
    float along = loop_on > 0.0 ? abs(at.y) : at.y;              // a ring has no seam when mirrored
    at.x -= 0.018 * sin(along * 3.1 + Beat * TAU / 32.0) + swing * sin(along * 20.9) * sin(Beat * TAU / 2.0);
    return at;
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float shape = floor(Variant + 0.5);
    float tension = smoothstep(0.0, 1.0, Tension);
    float scatter = Drop * Drop;
    float width = mix(0.045, 0.15, ParamB) * (1.0 - 0.80 * tension) * (1.0 + 0.55 * Snare);
    float swing = 0.022 * Bass;

    vec3 light = vec3(0.0);

    for (int i = 0; i < 4; i++) {
        float n = float(i);                                       // 0 far and sharp, 3 near and soft
        float near = n / 3.0;
        float size = n < 0.5 ? 0.020 : n < 1.5 ? 0.032 : n < 2.5 ? 0.062 : 0.170;
        // the drop throws the grains away from the middle; near grains fly further
        float spread = 1.0 + scatter * (2.2 + 2.6 * near);
        vec2 q = p / spread;
        vec2 wind = vec2(Beat * (0.0018 + 0.0050 * near * near), 0.012 * sin(Beat * TAU / 64.0 + n * 2.0));
        if (shape > 0.5 && shape < 1.5) wind = wind.yx;
        if (shape > 1.5 && shape < 2.5) {
            float turn = Beat * (0.0035 + 0.0045 * near) * (mod(n, 2.0) < 0.5 ? 1.0 : -1.0);
            q = vec2(cos(turn) * q.x - sin(turn) * q.y, sin(turn) * q.x + cos(turn) * q.y);
            wind = vec2(0.0);
        }
        vec2 grid = (q + wind) / size + n * 17.3;
        vec2 id = floor(grid);
        float h1 = hash(id), h2 = hash(id + 7.7), h3 = hash(id + 13.1);

        float big = step(0.93, h3);
        float radius = n < 0.5 ? 0.075 : n < 1.5 ? 0.085 : n < 2.5 ? 0.11 : 0.20;
        radius *= (0.55 + 0.75 * h2) * (1.0 + 0.6 * big);
        float room = max(0.5 - radius * 1.25, 0.0);
        vec2 home = 0.5 + (vec2(h1, h2) - 0.5) * 2.0 * room * 0.8
                  + room * 0.2 * vec2(sin(Beat * TAU / 16.0 + h3 * TAU), cos(Beat * TAU / 16.0 + h1 * TAU));
        float d = length(fract(grid) - home) * size * spread;

        // how thick the cloud is where this grain sits
        vec2 centre = (id + home - n * 17.3) * size - wind;
        if (shape > 1.5 && shape < 2.5) centre = q;
        vec2 at = thread(centre, shape, swing);
        float cloud = exp(-at.x * at.x / (width * width * (1.0 + 2.2 * near)));
        float chance = cloud * mix(0.25, 1.0, ParamA) + 0.015 + 0.25 * scatter;
        float present = smoothstep(0.0, 0.12, chance - h3 * h3);    // grains fade in and out, they never pop
        if (present <= 0.0) continue;

        float r = radius * size;
        float soft = n < 1.5 ? px : n < 2.5 ? r * 0.45 : r * 0.30;
        float disc = 1.0 - smoothstep(r - soft, r + max(soft, px), d);
        if (n > 1.5) disc *= 0.65 + 0.55 * smoothstep(0.35, 1.0, d / r);      // a lens shows its rim
        disc *= n < 0.5 ? 0.55 : n < 1.5 ? 0.85 : n < 2.5 ? 0.42 : 0.17;

        float glint = step(0.88, hash(id + floor(Beat * 2.0) * 3.7)) * Hat;
        float amount = present * disc * (0.45 + 0.75 * h1) * (0.55 + 0.45 * cloud);
        float accent = step(0.66, hash(id + 29.0));
        light.r += amount * (1.0 - accent) * (1.0 + glint);
        light.g += amount * accent * (1.0 + glint);
        light.b += amount * glint * 2.2;
    }

    vec2 at = thread(p, shape, swing);
    float line = 1.0 - smoothstep(0.0, max(1.7 * px, 0.0019), abs(at.x));
    float run = shape > 1.5 && shape < 2.5 ? 0.30 * TAU : shape > 0.5 && shape < 1.5 ? 1.0 : aspect;
    float away = mod(at.y - (Beat / 16.0) * run + run * 0.5, run) - run * 0.5;
    float knot = exp(-away * away * 26.0);
    float ends = shape > 1.5 && shape < 2.5 ? 1.0 : exp(-pow(abs(at.y) / (run * 0.46), 4.0));
    float glow = exp(-abs(at.x) * 75.0);
    float kick = 0.35 + 0.65 * Kick;
    float keep = ends * (1.0 + 0.6 * Drop);                  // the thread stays: only the grains scatter
    light.r += line * (0.20 + knot * (0.7 + 0.6 * Kick) + 0.20 * Kick) * keep + glow * knot * 0.55 * kick * keep;
    light.b += line * knot * knot * (0.45 + 0.55 * Kick) * keep;

    // a faint haze that holds the dust together
    float mist = exp(-at.x * at.x / (width * width * 5.0));
    float along = shape > 1.5 && shape < 2.5 ? abs(at.y) : at.y;
    mist *= noise(vec2(along * 3.0 - Beat * 0.03, at.x * 14.0)) * noise(vec2(along * 7.0 + Beat * 0.05, 3.0));
    light.g += mist * (0.08 + 0.09 * Kick) * ends * (1.0 - smoothstep(0.02, 0.25, Drop));

    gl_FragColor = vec4(clamp(light * (1.0 + 0.25 * Drop), 0.0, 1.0), 1.0);
}
