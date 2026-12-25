/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Turns the three light amounts (r main, g accent, b white) into the chapter palette, with two-size glow, a soft shoulder and dither. Black stays black while bg is black. main2, accent2: second colours; Spread brings them in by a slow sweep across the screen that turns with Beat, Shade brings them into the dimmer light. bg: background where no light is. Pastel: paler colours, lifted shadows. Variant: 0 duotone, 1 colours swapped, 2 one colour, 3 white core with coloured glow. ParamA glow, ParamB contrast. Energy: glow amount. Tension: colour drains. Drop: exposure lift.",
  "CATEGORIES": ["Show"],
  "INPUTS": [
    {"NAME": "inputImage", "TYPE": "image"},
    {"NAME": "Beat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 100000},
    {"NAME": "Kick", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Snare", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Hat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Bass", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Energy", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "Tension", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Drop", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "ParamA", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "ParamB", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "Variant", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 3},
    {"NAME": "mainR", "TYPE": "float", "DEFAULT": 1.0, "MIN": 0, "MAX": 1},
    {"NAME": "mainG", "TYPE": "float", "DEFAULT": 0.42, "MIN": 0, "MAX": 1},
    {"NAME": "mainB", "TYPE": "float", "DEFAULT": 0.16, "MIN": 0, "MAX": 1},
    {"NAME": "accentR", "TYPE": "float", "DEFAULT": 0.08, "MIN": 0, "MAX": 1},
    {"NAME": "accentG", "TYPE": "float", "DEFAULT": 0.50, "MIN": 0, "MAX": 1},
    {"NAME": "accentB", "TYPE": "float", "DEFAULT": 1.0, "MIN": 0, "MAX": 1},
    {"NAME": "main2R", "TYPE": "float", "DEFAULT": 1.0, "MIN": 0, "MAX": 1},
    {"NAME": "main2G", "TYPE": "float", "DEFAULT": 0.42, "MIN": 0, "MAX": 1},
    {"NAME": "main2B", "TYPE": "float", "DEFAULT": 0.16, "MIN": 0, "MAX": 1},
    {"NAME": "accent2R", "TYPE": "float", "DEFAULT": 0.08, "MIN": 0, "MAX": 1},
    {"NAME": "accent2G", "TYPE": "float", "DEFAULT": 0.50, "MIN": 0, "MAX": 1},
    {"NAME": "accent2B", "TYPE": "float", "DEFAULT": 1.0, "MIN": 0, "MAX": 1},
    {"NAME": "bgR", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "bgG", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "bgB", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Spread", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Shade", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Pastel", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1}
  ],
  "PASSES": [
    {"TARGET": "quarter", "WIDTH": "$WIDTH/4", "HEIGHT": "$HEIGHT/4", "FLOAT": true},
    {"TARGET": "nearH", "WIDTH": "$WIDTH/4", "HEIGHT": "$HEIGHT/4", "FLOAT": true},
    {"TARGET": "near", "WIDTH": "$WIDTH/4", "HEIGHT": "$HEIGHT/4", "FLOAT": true},
    {"TARGET": "wideH", "WIDTH": "$WIDTH/16", "HEIGHT": "$HEIGHT/16", "FLOAT": true},
    {"TARGET": "wide", "WIDTH": "$WIDTH/16", "HEIGHT": "$HEIGHT/16", "FLOAT": true},
    {}
  ]
}*/

// The glow radius is a share of the screen height, so every size looks the same.
vec2 tap(float height_share) { return vec2(RENDERSIZE.y / RENDERSIZE.x, 1.0) * height_share; }

// 9 texel gaussian in 5 bilinear taps
#define BLUR(image, axis) (IMG_NORM_PIXEL(image, uv).rgb * 0.227 \
    + (IMG_NORM_PIXEL(image, uv + (axis) * 1.385).rgb + IMG_NORM_PIXEL(image, uv - (axis) * 1.385).rgb) * 0.316 \
    + (IMG_NORM_PIXEL(image, uv + (axis) * 3.231).rgb + IMG_NORM_PIXEL(image, uv - (axis) * 3.231).rgb) * 0.0703)

// one soft sweep, less than one period over the screen, so it cannot read as stripes
float sweep(vec2 uv) {
    vec2 p = (uv - 0.5) * vec2(RENDERSIZE.x / RENDERSIZE.y, 1.0);
    float turn = Beat * 6.2831853 / 128.0;
    float bend = 0.25 * sin(p.x * 1.7 - p.y * 2.3 + Beat * 6.2831853 / 64.0);
    return smoothstep(-0.7, 0.7, dot(p, vec2(cos(turn), sin(turn))) + bend);
}

// a light colour: its second colour by place and by dimness, then the pastel tint
vec3 tone(vec3 first, vec3 second, float amount, float place) {
    float share = clamp(Spread * place + Shade * (1.0 - smoothstep(0.05, 0.9, amount)), 0.0, 1.0);
    return mix(mix(first, second, share), vec3(1.0), 0.45 * Pastel);
}

vec3 paint(vec3 main_colour, vec3 accent_colour, vec3 white_core, vec3 direct, vec3 glow) {
    return mix(main_colour, vec3(1.0), white_core) * direct.r
         + mix(accent_colour, vec3(1.0), white_core) * direct.g + vec3(direct.b)
         + main_colour * glow.r + accent_colour * glow.g + vec3(glow.b);
}

vec3 drain(vec3 colour) { return mix(colour, vec3(dot(colour, vec3(0.2126, 0.7152, 0.0722))), 0.55 * Tension); }

void main() {
    vec2 uv = isf_FragNormCoord;
    if (PASSINDEX == 0) {
        vec2 o = 0.25 / RENDERSIZE;
        gl_FragColor = vec4((IMG_NORM_PIXEL(inputImage, uv - o).rgb + IMG_NORM_PIXEL(inputImage, uv + o).rgb
            + IMG_NORM_PIXEL(inputImage, uv + vec2(o.x, -o.y)).rgb
            + IMG_NORM_PIXEL(inputImage, uv + vec2(-o.x, o.y)).rgb) * 0.25, 1.0);
    } else if (PASSINDEX == 1) {
        gl_FragColor = vec4(BLUR(quarter, vec2(tap(1.0 / 270.0).x, 0.0)), 1.0);
    } else if (PASSINDEX == 2) {
        gl_FragColor = vec4(BLUR(nearH, vec2(0.0, tap(1.0 / 270.0).y)), 1.0);
    } else if (PASSINDEX == 3) {
        gl_FragColor = vec4(BLUR(near, vec2(tap(1.0 / 68.0).x, 0.0)), 1.0);
    } else if (PASSINDEX == 4) {
        gl_FragColor = vec4(BLUR(wideH, vec2(0.0, tap(1.0 / 68.0).y)), 1.0);
    } else {
        float variant = floor(Variant + 0.5);
        vec3 main_first = vec3(mainR, mainG, mainB);
        vec3 main_second = vec3(main2R, main2G, main2B);
        vec3 accent_first = vec3(accentR, accentG, accentB);
        vec3 accent_second = vec3(accent2R, accent2G, accent2B);
        if (variant > 0.5 && variant < 1.5) {
            main_first = vec3(accentR, accentG, accentB);
            main_second = vec3(accent2R, accent2G, accent2B);
            accent_first = vec3(mainR, mainG, mainB);
            accent_second = vec3(main2R, main2G, main2B);
        } else if (variant > 1.5 && variant < 2.5) {
            accent_first = mix(main_first, vec3(1.0), 0.45) * 0.75;
            accent_second = mix(main_second, vec3(1.0), 0.45) * 0.75;
        }

        vec3 direct = IMG_NORM_PIXEL(inputImage, uv).rgb;
        vec3 glow = (IMG_NORM_PIXEL(near, uv).rgb * 0.55 + IMG_NORM_PIXEL(wide, uv).rgb * 0.60)
            * ParamA * 2.0 * (0.55 + 0.65 * Energy);
        vec3 white_core = variant > 2.5 ? vec3(0.8) : vec3(0.0);
        vec3 light = paint(main_first, accent_first, white_core, direct, glow);
        // added as a difference, so that the picture without the new inputs keeps its exact pixels
        if (Spread + Shade + Pastel > 0.0) {
            float place = sweep(uv);
            light += paint(tone(main_first, main_second, direct.r + glow.r, place),
                           tone(accent_first, accent_second, direct.g + glow.g, place), white_core, direct, glow)
                   - paint(main_first, accent_first, white_core, direct, glow);
        }
        light *= 1.0 + 0.45 * Drop;
        light = drain(light);

        // shoulder on the brightest channel keeps the hue; only real overload turns white
        float peak = max(light.r, max(light.g, light.b));
        if (peak > 0.8) {
            float rolled = 0.8 + 0.2 * (1.0 - exp(-(peak - 0.8) / 0.35));
            light = mix(light * rolled / peak, vec3(rolled), clamp((peak - 1.0) * 0.4, 0.0, 0.75));
        }
        float curve = mix(0.75, 1.25, ParamB) * (1.0 - 0.3 * Pastel);
        light = pow(max(light, 0.0), vec3(curve));

        // the background goes under the light, so a dark colour on a pale background stays itself
        float cover = pow(clamp(dot(direct + glow, vec3(1.0)), 0.0, 1.0), curve);
        light += drain(vec3(bgR, bgG, bgB)) * (1.0 - cover);

        vec2 q = uv - 0.5;
        light *= 1.0 - 0.35 * (1.0 - 0.7 * Pastel) * dot(q, q);
        float noise = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
        light += (noise - 0.5) / 255.0 * step(0.004, max(light.r, max(light.g, light.b)));
        gl_FragColor = vec4(light, 1.0);
    }
}
