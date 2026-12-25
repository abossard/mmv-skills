/*{
  "ISFVSN": "2.0",
  "CREDIT": "mmv-skills",
  "DESCRIPTION": "Mirror: makes a figure from a free picture. Variant: 0 left to right, 1 four quarters, 2 reflection across a horizontal axis, 3 tilted axis that turns slowly. ParamA which part of the picture meets the axis, ParamB height of the source (1) or of the axis (2), tilt (3). Beat: the source slides past the axis, the tilted axis turns. Kick: the figure swells toward the viewer. Snare: the source steps away from the axis. Hat: glint on the axis. Tension: a narrow gap opens at the axis. Drop: the figure jumps large and the axis blazes, then both settle.",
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
  ]
}*/

#define TAU 6.2831853

float aspect() { return RENDERSIZE.x / RENDERSIZE.y; }

// coordinates outside the picture fold back into it, so no edge is ever smeared
vec3 picture(vec2 q) {
    vec2 uv = q / vec2(aspect(), 1.0) + 0.5;
    uv = 1.0 - abs(1.0 - mod(uv, 2.0));
    return IMG_NORM_PIXEL(inputImage, uv).rgb;
}

void main() {
    float asp = aspect();
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(asp, 1.0);
    float variant = floor(Variant + 0.5);
    float slide = -0.30 * ParamA + 0.07 * sin(Beat * TAU / 32.0) + 0.035 * Snare;
    float apart = 0.030 * smoothstep(0.0, 1.0, Tension);
    float jump = smoothstep(0.0, 0.9, Drop);
    float grow = 1.0 - 0.035 * Kick - (variant > 2.5 ? 0.02 : 0.11) * jump;   // below 1 the figure is larger
    vec2 q;
    float axis;                                               // distance to the nearest axis

    if (variant < 0.5) {
        axis = abs(p.x);
        q = vec2(max(axis - apart, 0.0) + slide, p.y);
    } else if (variant < 1.5) {
        vec2 m = abs(p);
        axis = min(m.x, m.y);
        q = 1.35 * vec2(max(m.x - apart, 0.0) + slide, max(m.y - apart, 0.0) - mix(0.30, 0.0, ParamB));
    } else if (variant < 2.5) {
        float line_y = mix(-0.25, 0.10, ParamB);
        float m = p.y - line_y;
        axis = abs(m);
        q = vec2(p.x, max(axis - apart, 0.0) + slide + 0.02);
    } else {
        float angle = 0.45 * sin(Beat * TAU / 64.0) + (ParamB - 0.5) * 1.6;
        vec2 n = vec2(cos(angle), sin(angle));
        vec2 t = vec2(-n.y, n.x);
        float side = dot(p, n);
        axis = abs(side);
        q = n * (max(axis - apart, 0.0) + slide) + t * dot(p, t);
    }

    float aa = 1.0 / RENDERSIZE.y;
    float open = smoothstep(apart - aa, apart + aa, axis);
    vec3 light = picture(q * grow) * mix(1.0, open, step(0.001, apart));
    if (variant > 0.5 && variant < 1.5) {
        // four copies need dark space round them: beyond the source there is black, not a fifth copy
        vec2 off = abs(q * grow) / vec2(asp, 1.0);
        light *= 1.0 - smoothstep(0.40, 0.50, max(off.x, off.y));
    }
    float glint = (1.0 - smoothstep(0.0, max(0.0022, 1.5 / RENDERSIZE.y), abs(axis - apart)))
        * exp(-dot(p, p) * 7.0);
    light.b += glint * Hat * 0.5;
    float blaze = (0.6 * exp(-abs(axis - apart) * 170.0) + (1.0 - smoothstep(0.0, 3.0 * aa, abs(axis - apart)))) * jump
        * exp(-dot(p, p) * 4.0);
    light.r += blaze * 0.42;
    light.b += blaze * 0.5;
    light.g += glint * Hat * 0.3;
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
