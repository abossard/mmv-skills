/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Turns a borrowed full-colour picture into main and accent light by brightness. The black point follows the picture's own average, so bright sources keep dark space. Variant: 0 main mids with accent highlights, 1 swapped, 2 contour lines, 3 three flat tones. ParamA black point, ParamB accent share. Kick: opens the blacks. Hat: accent gain. Energy: overall gain. Tension: closes the blacks. Drop: holds the light back where the grade lifts it, so shapes keep their tones; a little white on the brightest cores.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["modify"],
  "INPUTS": [
    {"NAME": "inputImage", "TYPE": "image"},
    {"NAME": "Beat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 100000},
    {"NAME": "Kick", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Snare", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Hat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Bass", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Energy", "TYPE": "float", "DEFAULT": 0.6, "MIN": 0, "MAX": 1},
    {"NAME": "Tension", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Drop", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "ParamA", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "ParamB", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "Variant", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 3}
  ],
  "PASSES": [
    {"TARGET": "small", "WIDTH": "64", "HEIGHT": "36"},
    {}
  ]
}*/

float tone(vec2 uv) {
    vec4 c = IMG_NORM_PIXEL(inputImage, uv);
    return mix(dot(c.rgb, vec3(0.2126, 0.7152, 0.0722)), max(c.r, max(c.g, c.b)), 0.5) * c.a;
}

void main() {
    vec2 uv = isf_FragNormCoord;
    if (PASSINDEX == 0) {
        vec2 o = 0.25 / RENDERSIZE;
        float t = tone(uv - o) + tone(uv + o) + tone(uv + vec2(o.x, -o.y)) + tone(uv + vec2(-o.x, o.y));
        gl_FragColor = vec4(vec3(t * 0.25), 1.0);
        return;
    }

    float average = 0.0;
    for (int i = 0; i < 16; i++) {
        vec2 at = (vec2(mod(float(i), 4.0), floor(float(i) / 4.0)) + 0.5) / 4.0;
        average += IMG_NORM_PIXEL(small, at).r / 16.0;
    }
    float black = clamp(average + 0.08 + (ParamA - 0.5) * 0.8 + 0.15 * Tension - 0.10 * Kick, 0.02, 0.85);
    float x = smoothstep(black, min(black + 0.6, 1.0) + 0.25 * Drop, tone(uv));   // at a drop the tops stay apart

    float split = mix(0.90, 0.25, ParamB);
    float high = smoothstep(split - 0.15, split + 0.15, x);
    float main_light = x * (1.0 - high);
    float accent = x * high;

    float variant = floor(Variant + 0.5);
    if (variant > 1.5 && variant < 2.5) {
        vec2 o = vec2(RENDERSIZE.y / RENDERSIZE.x, 1.0) / 600.0;
        vec2 slope = vec2(tone(uv + vec2(o.x, 0.0)) - tone(uv - vec2(o.x, 0.0)),
                          tone(uv + vec2(0.0, o.y)) - tone(uv - vec2(0.0, o.y)));
        main_light = smoothstep(0.04, 0.25, length(slope));
        accent = x * high * mix(0.10, 0.60, ParamB);
    } else if (variant > 2.5) {
        float soft = max(fwidth(x), 0.01);
        float first = smoothstep(0.18 - soft, 0.18 + soft, x);
        float second = smoothstep(0.50 - soft, 0.50 + soft, x);
        float third = smoothstep(split - soft, split + soft, x);
        main_light = (0.30 * first + 0.55 * second) * (1.0 - third);
        accent = third;
    }

    float gain = (0.75 + 0.25 * Energy) * (1.0 - 0.32 * Drop);
    vec2 ink = clamp(vec2(main_light, accent * (1.0 + 0.6 * Hat)) * gain, 0.0, 1.0);
    if (variant > 0.5 && variant < 1.5) ink = ink.yx;
    gl_FragColor = vec4(ink, clamp(x * x * x * x * high * Drop * 0.14, 0.0, 1.0), 1.0);
}
