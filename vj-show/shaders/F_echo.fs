/*{
  "ISFVSN": "2.0",
  "CREDIT": "mmv-skills",
  "DESCRIPTION": "Echo: hits leave a wake that fades in about one beat. Variant: 0 wake that sinks, 1 separate shells that each hit throws outward, 2 smoke that rises and sways, 3 inward spiral. ParamA wake length, ParamB wake speed. Beat: the wake moves and fades with the beat. Kick: the wake jumps ahead and takes more light. Snare: the wake takes more light. Hat: the wake brightens. Tension: the wake gets shorter. Drop: the wake gets long.",
  "CATEGORIES": ["modify"],
  "INPUTS": [
    {"NAME": "inputImage", "TYPE": "image"},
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
  ],
  "PASSES": [
    {"TARGET": "trail", "PERSISTENT": true, "FLOAT": true},
    {"TARGET": "clock", "PERSISTENT": true, "WIDTH": "1", "HEIGHT": "1"},
    {}
  ]
}*/

#define TAU 6.2831853

// beats since the last frame; the clock buffer keeps the beat phase in two 8 bit channels
float passed() {
    vec2 stored = IMG_NORM_PIXEL(clock, vec2(0.5)).rg;
    float last = stored.r + stored.g / 255.0;
    float step_beats = fract(fract(Beat) - last);
    if (step_beats > 0.5) step_beats = 0.0;
    // a stopped Beat must not freeze the wake for ever
    return max(step_beats, TIMEDELTA * 0.5);
}

void main() {
    float asp = RENDERSIZE.x / RENDERSIZE.y;
    vec2 uv = isf_FragNormCoord;

    if (PASSINDEX == 1) {
        float scaled = fract(Beat) * 255.0;
        gl_FragColor = vec4(floor(scaled) / 255.0, fract(scaled), 0.0, 1.0);
        return;
    }

    vec3 now = IMG_NORM_PIXEL(inputImage, uv).rgb;
    float variant = floor(Variant + 0.5);

    if (PASSINDEX == 0) {
        float beats = passed();
        float speed = mix(0.3, 1.7, ParamB) * (1.0 + 1.5 * Kick);
        float go = beats * speed;
        vec2 p = (uv - 0.5) * vec2(asp, 1.0);
        vec2 from = p;                                        // where this pixel's wake was one frame ago
        if (variant < 0.5) {
            from.y += 0.24 * go;
        } else if (variant < 1.5) {
            from /= 1.0 + 1.3 * go;
        } else if (variant < 2.5) {
            from.y -= 0.40 * go;
            from.x += 0.20 * go * sin(p.y * 14.0 + Beat * TAU / 4.0);
        } else {
            float a = 2.8 * go;
            from = mat2(cos(a), sin(a), -sin(a), cos(a)) * p * (1.0 + 1.1 * go);
        }
        float len = mix(0.25, 1.35, ParamA) * (1.0 - 0.7 * Tension) * (1.0 + 0.25 * Drop) * (variant > 0.5 && variant < 1.5 ? 0.75 : 1.0);
        vec2 at = from / vec2(asp, 1.0) + 0.5;
        vec2 inside = step(vec2(0.0), at) * step(at, vec2(1.0));
        // the half step fills the gap that a fast thin line leaves between two frames
        vec3 old = max(IMG_NORM_PIXEL(trail, at).rgb * inside.x * inside.y, IMG_NORM_PIXEL(trail, 0.5 * (at + uv)).rgb);
        old = max(old * exp(-beats / len) - (variant > 2.5 ? 0.25 : 0.12) * beats / len - 0.002, 0.0);
        if (FRAMEINDEX < 1) old = vec3(0.0);
        // only bright parts leave a wake, and mostly on a hit
        float struck = max(Kick, Snare);
        // shells are thrown by the hits only; the other wakes are fed all the time
        float hit = variant > 0.5 && variant < 1.5 ? smoothstep(0.45, 0.85, struck) : 0.65 + 0.35 * struck;
        vec3 fed = max(now - 0.14, 0.0) / 0.86 * hit;
        gl_FragColor = vec4(max(fed, old), 1.0);
        return;
    }

    vec3 wake = IMG_NORM_PIXEL(trail, uv).rgb;
    vec3 light = max(now, wake * (0.62 + 0.20 * Hat + 0.14 * Kick) * (variant > 2.5 ? 0.6 : 1.0));
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
