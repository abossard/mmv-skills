/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Turns the three light amounts (r main, g accent, b white) into the chapter palette, with two-size glow, a soft shoulder and dither. Black stays black. Variant: 0 duotone, 1 colours swapped, 2 one colour, 3 white core with coloured glow. ParamA glow, ParamB contrast. Energy: glow amount. Tension: colour drains. Drop: exposure lift.",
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
    {"NAME": "accentB", "TYPE": "float", "DEFAULT": 1.0, "MIN": 0, "MAX": 1}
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
        vec3 main_colour = vec3(mainR, mainG, mainB);
        vec3 accent_colour = vec3(accentR, accentG, accentB);
        if (variant > 0.5 && variant < 1.5) {
            main_colour = vec3(accentR, accentG, accentB);
            accent_colour = vec3(mainR, mainG, mainB);
        } else if (variant > 1.5 && variant < 2.5) {
            accent_colour = mix(main_colour, vec3(1.0), 0.45) * 0.75;
        }

        vec3 direct = IMG_NORM_PIXEL(inputImage, uv).rgb;
        vec3 glow = (IMG_NORM_PIXEL(near, uv).rgb * 0.55 + IMG_NORM_PIXEL(wide, uv).rgb * 0.60)
            * ParamA * 2.0 * (0.55 + 0.65 * Energy);
        vec3 white_core = variant > 2.5 ? vec3(0.8) : vec3(0.0);
        vec3 light = mix(main_colour, vec3(1.0), white_core) * direct.r
                   + mix(accent_colour, vec3(1.0), white_core) * direct.g + vec3(direct.b)
                   + main_colour * glow.r + accent_colour * glow.g + vec3(glow.b);
        light *= 1.0 + 0.45 * Drop;
        light = mix(light, vec3(dot(light, vec3(0.2126, 0.7152, 0.0722))), 0.55 * Tension);

        // shoulder on the brightest channel keeps the hue; only real overload turns white
        float peak = max(light.r, max(light.g, light.b));
        if (peak > 0.8) {
            float rolled = 0.8 + 0.2 * (1.0 - exp(-(peak - 0.8) / 0.35));
            light = mix(light * rolled / peak, vec3(rolled), clamp((peak - 1.0) * 0.4, 0.0, 0.75));
        }
        light = pow(max(light, 0.0), vec3(mix(0.75, 1.25, ParamB)));

        vec2 q = uv - 0.5;
        light *= 1.0 - 0.35 * dot(q, q);
        float noise = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
        light += (noise - 0.5) / 255.0 * step(0.004, max(light.r, max(light.g, light.b)));
        gl_FragColor = vec4(light, 1.0);
    }
}
