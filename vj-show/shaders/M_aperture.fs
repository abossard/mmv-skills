/*{
  "ISFVSN": "2.0",
  "CREDIT": "mmv-skills",
  "DESCRIPTION": "Aperture: the picture lives in screen windows. Variant: 0 centred panel that changes size every 8 beats, 1 two round windows that each show the centre, 2 the picture split and pushed apart into two columns, 3 half frame that changes side every 16 beats. ParamA window size, ParamB panel shape (0), window distance (1), gap (2), edge slant (3). Beat: size steps and side changes. Kick: the window opens a little. Snare: window edge light. Tension: the window closes. Drop: the window opens wide; in variant 1 both windows give way to the one whole picture, which then closes to a point.",
  "CATEGORIES": ["mask"],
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
  ]
}*/

// Channels are only cut or moved. Lengths are in screen heights.

float aspect() { return RENDERSIZE.x / RENDERSIZE.y; }
float fill(float d) { float aa = 0.8 / RENDERSIZE.y; return 1.0 - smoothstep(-aa, aa, d); }
float boxDistance(vec2 q, vec2 half_size) {
    vec2 d = abs(q) - half_size;
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}
vec3 picture(vec2 q) { return IMG_NORM_PIXEL(inputImage, clamp(q / vec2(aspect(), 1.0) + 0.5, 0.0, 1.0)).rgb; }

float panelSize(float k) {
    k = mod(k, 4.0);
    return k < 0.5 ? 1.0 : k < 1.5 ? 0.74 : k < 2.5 ? 1.22 : 0.56;
}

void main() {
    float asp = aspect();
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(asp, 1.0);
    float variant = floor(Variant + 0.5);
    float drop = smoothstep(0.0, 0.8, Drop);
    float shut = smoothstep(0.0, 1.0, Tension);
    vec2 at = p;
    float d;

    if (variant < 0.5) {
        float bar = Beat / 8.0;
        float size = mix(panelSize(floor(bar) - 1.0), panelSize(floor(bar)), smoothstep(0.0, 1.0, min(fract(bar) * 8.0, 1.0)));
        vec2 half_size = mix(0.18, 0.40, ParamA) * size * vec2(mix(0.6, 2.2, ParamB), 1.0) * (1.0 + 0.035 * Kick);
        half_size.y *= 1.0 - 0.93 * shut;
        half_size = mix(half_size, vec2(asp, 1.0) * 0.52, drop);
        d = boxDistance(p, half_size) - 0.004;
    } else if (variant < 1.5) {
        float side = p.x < 0.0 ? -1.0 : 1.0;
        vec2 centre = vec2(side * mix(0.30, 0.60, ParamB), 0.0);
        float radius = mix(0.18, 0.40, ParamA) * (0.93 + 0.12 * Kick) * (1.0 - 0.8 * shut);
        d = length(p - centre) - radius;
        at = (p - centre) * 1.35;
        at.x *= -side;                                        // the two windows mirror each other
    } else if (variant < 2.5) {
        float gap = mix(0.0, 0.34, ParamB) + 0.025 * Kick;
        float wide = mix(0.22, 0.75, ParamA) * (1.0 - 0.8 * shut);
        gap *= 1.0 - drop;
        wide = mix(wide, asp, drop);
        vec2 q = vec2(abs(p.x) - gap - 0.5 * wide, p.y);
        d = boxDistance(q, vec2(0.5 * wide, mix(0.44, 0.52, drop)));
        at.x = sign(p.x) * max(abs(p.x) - gap, 0.0);
    } else {
        float phrase = Beat / 16.0;
        float now = mod(floor(phrase), 2.0) * 2.0 - 1.0;
        float side = mix(-now, now, smoothstep(0.0, 1.0, min(fract(phrase) * 16.0, 1.0)));
        float wide = mix(0.30, 0.66, ParamA) * asp * (1.0 + 0.02 * Kick);
        float centre = side * (0.5 * asp - 0.5 * wide - 0.04) * (1.0 - drop);
        wide = mix(wide, 1.3 * asp, drop);
        float x = p.x - (ParamB - 0.5) * 0.8 * p.y;
        d = boxDistance(vec2(x - centre, p.y), vec2(0.5 * wide, mix(mix(0.44, 0.05, shut), 0.55, drop)));
        at.x = p.x - centre;
    }

    vec3 light = picture(at) * fill(d);
    float edge = 1.0 - smoothstep(0.0, max(0.0022, 1.5 / RENDERSIZE.y), abs(d));
    light.g += edge * (0.14 + 0.66 * Snare) * (1.0 - drop);
    if (variant > 0.5 && variant < 1.5) {
        // at a drop the two copies leave first, so the picture is never seen twice
        float whole = fill(length(p) - 1.25 * asp * 0.5 * smoothstep(0.02, 0.6, Drop) - 0.02) * step(0.02, Drop);
        light = mix(light * (1.0 - smoothstep(0.02, 0.2, Drop)), picture(p), whole);
    }
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
