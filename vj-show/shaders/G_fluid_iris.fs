/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Fluid: a living iris, a ring of slow organic matter around a black pupil. Variant: 0 fibres, 1 coral reaction lines, 2 vortex that drains inward, 3 giant iris cut by the screen edge. ParamA pupil size, ParamB ring size. Beat: the matter flows outward, the gaze drifts over 32 beats. Kick: the iris lights up, most on the pupil edge. Snare: the middle collar lights. Hat: glints in the ring. Bass: the matter churns. Tension: the pupil closes and the ring dims. Drop: the pupil snaps wide and a ring of light leaves the eye.",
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

// noise that closes on itself after `period` cells in x, for anything that goes round the circle
float round_noise(vec2 x, float period) {
    vec2 i = floor(x), f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    float a = mod(i.x, period), b = mod(i.x + 1.0, period);
    return mix(mix(hash(vec2(a, i.y)), hash(vec2(b, i.y)), f.x), mix(hash(vec2(a, i.y + 1.0)), hash(vec2(b, i.y + 1.0)), f.x), f.y);
}

float fbm(vec2 p) { return 0.57 * noise(p) + 0.29 * noise(p * 2.03 + 7.1) + 0.14 * noise(p * 4.11 + 3.7); }

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float shape = floor(Variant + 0.5);
    float tension = smoothstep(0.0, 1.0, Tension);
    float giant = step(2.5, shape);

    float outer = mix(0.27, 0.41, ParamB) * (1.0 + giant * 1.22);
    vec2 centre = vec2(giant * (-aspect * 0.52), giant * -0.26);
    vec2 gaze = 0.014 * vec2(sin(Beat * TAU / 32.0), sin(Beat * TAU / 23.0 + 1.0));
    float pupil = outer * mix(0.18, 0.48, ParamA) * (1.0 - 0.78 * tension) + 0.01 * sin(Beat * TAU / 16.0);
    pupil = mix(pupil, outer * 0.60, Drop);

    vec2 q = p - centre;
    float r = length(q);
    vec2 qi = q - gaze * (1.0 - smoothstep(0.0, outer, r));          // the pupil moves inside a still rim
    float ri = length(qi);
    float turn = atan(qi.y, qi.x) / TAU + 0.5;               // 0..1 round the circle
    float t = (ri - pupil) / max(outer - pupil, 0.01);       // 0 at the pupil, 1 at the rim

    vec3 light = vec3(0.0);
    if (t > -0.02 && t < 1.25) {
        float soft = smoothstep(0.0, 0.035, t) * (1.0 - smoothstep(0.72, 1.18, t + 0.22 * (round_noise(vec2(turn * 40.0, 2.0), 40.0) - 0.5)));
        float churn = round_noise(vec2(turn * 24.0, t * 4.0 - Beat * 0.12), 24.0) - 0.5;
        float swell = round_noise(vec2(turn * 11.0, t * 2.0 - Beat * 0.07), 11.0) - 0.5;
        float warp = churn * (0.022 + 0.040 * Bass) + swell * (0.030 + 0.050 * Bass);
        float collar_at = 0.36 + 0.09 * (round_noise(vec2(turn * 30.0, Beat * 0.1), 30.0) - 0.5);
        float collar = exp(-(t - collar_at) * (t - collar_at) * 260.0);
        float matter = 0.0, accent = 0.0;

        if (shape > 0.5 && shape < 1.5) {
            // coral: fine level lines of one churning field, a labyrinth that keeps reshaping
            vec2 bend = vec2(fbm(qi / outer * 4.0 + Beat * 0.06), fbm(qi / outer * 4.0 - Beat * 0.05 + 9.0)) - 0.5;
            vec2 s = qi / outer * 9.0 + bend * (2.6 + 2.5 * Bass);
            float v = (noise(s) + 0.35 * noise(s * 2.1 + 5.0)) * 5.0;
            float to_line = abs(fract(v) - 0.5);                     // 0 on a line
            float soft_px = px * 9.0 / outer * 5.0;                  // one pixel, in units of v
            float line = 1.0 - smoothstep(0.04, 0.04 + max(soft_px * 1.6, 0.05), to_line);
            float level = mod(floor(v), 3.0);
            matter = line * step(level, 1.5) * (0.20 + 0.60 * (1.0 - t)) + line * collar * 0.45;
            accent = line * step(1.5, level) * (0.25 + 0.65 * t) + line * collar * Snare * 1.2;
        } else if (shape > 1.5 && shape < 2.5) {
            float spiral = turn + warp + log(max(ri, 0.01) / outer) * 0.42 - Beat / 64.0;
            float a = round_noise(vec2(spiral * 34.0, t * 2.2 - Beat * 0.25), 34.0);
            float b = round_noise(vec2(spiral * 89.0 + 3.0, t * 5.0 - Beat * 0.45), 89.0);
            float ridge = pow(1.0 - abs(2.0 * a - 1.0), 5.0);
            matter = ridge * (0.25 + 0.9 * b) * (1.15 - 0.6 * t) + 0.05 * a;
            accent = pow(b, 5.0) * 0.9 * t + collar * Snare * a;
        } else {
            float fine = shape > 2.5 ? 2.0 : 1.0;
            float a = round_noise(vec2((turn + warp) * 70.0 * fine, t * 2.6 - Beat * 0.10), 70.0 * fine);
            float b = round_noise(vec2((turn - warp * 0.7) * 151.0 * fine, t * 6.0 - Beat * 0.18), 151.0 * fine);
            float c = round_noise(vec2((turn + warp * 0.4) * 26.0 * fine, t * 3.5 - Beat * 0.05), 26.0 * fine);
            float ridge = pow(1.0 - abs(2.0 * a - 1.0), 3.0);
            float hair = pow(1.0 - abs(2.0 * b - 1.0), 6.0);
            float crypt = smoothstep(0.58, 0.82, round_noise(vec2((turn + warp) * 19.0 * fine, t * 5.5 - Beat * 0.08), 19.0 * fine));
            matter = (ridge * 0.50 * (0.3 + c) + hair * 0.30) * (1.0 - 0.75 * crypt) * (1.1 - 0.55 * t)
                   + collar * (0.20 + 0.45 * ridge);
            accent = (hair * 0.7 + ridge * 0.25) * smoothstep(0.38, 0.80, t) * (0.4 + c)
                   + collar * Snare * (0.5 + ridge);
        }

        float level_of = (1.0 - 0.5 * tension) * (1.0 - 0.25 * giant) * (0.7 + 0.6 * Kick);
        light.r += matter * soft * level_of * (shape > 0.5 && shape < 1.5 ? 0.75 : 1.0);
        light.g += accent * soft * level_of * (shape > 0.5 && shape < 1.5 ? 0.75 : 1.0);
        light.b += collar * soft * Snare * 0.22;

        // glints that sit in the ring and light with the hats
        vec2 cell = vec2(turn * 90.0, t * 9.0 - Beat * 0.18);
        cell.x = mod(cell.x, 90.0);
        float seed = hash(floor(cell) + floor(Beat * 2.0) * 3.1);
        float dot_shape = 1.0 - smoothstep(0.14, 0.40, length(fract(cell) - 0.5));
        light.b += dot_shape * step(0.86, seed) * Hat * soft;
    }

    // the two edges: a bright living one at the pupil, a faint still one at the rim
    float lip = (noise(qi / max(ri, 0.001) * 9.0 + Beat * 0.2) - 0.5) * 0.010;
    float edge = ri - pupil - lip;
    float thin = 1.0 - smoothstep(0.0, max(2.0 * px, 0.0022), abs(edge));
    float halo = edge > 0.0 ? exp(-edge * 55.0) : exp(edge * 220.0);     // a product with step() overflows to NaN
    light.r += thin * (0.45 + 0.55 * Kick) + halo * (0.14 + 0.50 * Kick);
    light.b += thin * (0.10 + 0.55 * Kick);
    float rim = 1.0 - smoothstep(0.0, max(1.6 * px, 0.0016), abs(r - outer * 1.13));
    light.g += rim * (0.30 + 0.30 * sin(atan(q.y, q.x) - Beat * TAU / 32.0));

    // one still catchlight
    vec2 spot = (qi - pupil * vec2(-0.72, 0.78)) / (1.0 + giant);
    float gleam = exp(-dot(spot * vec2(1.0, 1.5), spot * vec2(1.0, 1.5)) * 9000.0);
    light.b += gleam * 0.85;

    float out_ring = r - outer * (1.13 + 1.1 * (1.0 - Drop));
    float blast = exp(-out_ring * out_ring / (0.00002 + 0.0006 * (1.0 - Drop))) * Drop;
    light += vec3(blast * 0.6, 0.0, blast * 0.4);

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
