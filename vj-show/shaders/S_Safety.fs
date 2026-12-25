/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Last pass of the show: master level, then a flash limit. Every block of 2x2 tiles of a 16x9 grid (the area of a large flash), and the whole frame, may rise in luminance 3 times per 1.05 s; after that it is held just under a flash until the window frees up. Darkening is never held back. Under the limit the picture passes unchanged. Level: master dim and blackout.",
  "CATEGORIES": ["Show"],
  "INPUTS": [
    {"NAME": "inputImage", "TYPE": "image"},
    {"NAME": "Level", "TYPE": "float", "DEFAULT": 1, "MIN": 0, "MAX": 1}
  ],
  "PASSES": [
    {"TARGET": "means", "WIDTH": "16", "HEIGHT": "9", "FLOAT": true},
    {"TARGET": "gains", "WIDTH": "16", "HEIGHT": "9", "PERSISTENT": true, "FLOAT": true},
    {"TARGET": "lowest", "WIDTH": "16", "HEIGHT": "9", "FLOAT": true},
    {"TARGET": "history", "WIDTH": "18", "HEIGHT": "9", "PERSISTENT": true, "FLOAT": true},
    {}
  ]
}*/

// A window is 2x2 tiles, named by its lower left one. Per frame: tile means, one gain per window, the lowest gain
// that reaches each tile, then the history of what is really shown, so a flash made by a neighbour's gain counts too.
// history texels: x 0..15 windows, x 16 whole frame, x 17 (row 0) frame gain.
//   = (age budget of the last three rises, 0.49 * reference luminance + 0.5 while high)
// gain buffers hold 1 - gain, so a fresh buffer means full picture.

#define RISE 0.06
#define WINDOW 1.05
#define RECOVER 0.5

float step_time() { return clamp(TIMEDELTA, 0.0, 1.0 / 30.0); }
vec4 past(vec2 at) { return IMG_NORM_PIXEL(history, (at + 0.5) / vec2(18.0, 9.0)); }
float tile_mean(vec2 tile) { return IMG_NORM_PIXEL(means, (tile + 0.5) / vec2(16.0, 9.0)).r; }
float window_gain(vec2 tile) { return 1.0 - IMG_NORM_PIXEL(gains, (tile + 0.5) / vec2(16.0, 9.0)).r; }
float tile_gain(vec2 tile) { return 1.0 - IMG_NORM_PIXEL(lowest, (tile + 0.5) / vec2(16.0, 9.0)).r; }
// the tile's light after the output pass, whose gain blends into the neighbours: 1/8, 3/4, 1/8 on each axis
float shown_at(vec2 tile) {
    float gain = 0.0;
    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            float w = (x == 0 ? 0.75 : 0.125) * (y == 0 ? 0.75 : 0.125);
            gain += w * tile_gain(clamp(tile + vec2(float(x), float(y)), vec2(0.0), vec2(15.0, 8.0)));
        }
    }
    return gain * tile_mean(tile);
}

// The gain a region may use now, from what it has already done and the gain it had.
float allowed(vec4 before, float held, float light) {
    bool spent = before.b - step_time() / WINDOW > 0.0;
    if (before.a < 0.495 && spent) {
        float ref = before.a / 0.49;
        return min(held, min(1.0, (ref + 0.9 * RISE) / max(light, 0.0001)));
    }
    return min(1.0, held + RECOVER * step_time());
}

// The region's history after it has shown luminance `shown`.
vec4 remember(vec4 before, float shown) {
    vec3 budget = max(before.rgb - step_time() / WINDOW, 0.0);
    float high = step(0.495, before.a);
    float ref = (before.a - 0.5 * high) / 0.49;
    if (high < 0.5) {
        ref = min(ref, shown);
        if (shown > ref + RISE) {
            budget = vec3(1.0, budget.x, budget.y);
            high = 1.0;
            ref = shown;
        }
    } else {
        ref = max(ref, shown);
        if (shown < ref - RISE) {
            high = 0.0;
            ref = shown;
        }
    }
    return vec4(budget, 0.5 * high + 0.49 * clamp(ref, 0.0, 1.0));
}

void main() {
    vec2 uv = isf_FragNormCoord;
    vec2 at = floor(gl_FragCoord.xy);
    if (PASSINDEX == 0) {
        float sum = 0.0;
        for (int y = 0; y < 16; y++) {
            for (int x = 0; x < 16; x++) {
                vec2 spot = (at + (vec2(float(x), float(y)) + 0.5) / 16.0) / vec2(16.0, 9.0);
                vec3 c = clamp(IMG_NORM_PIXEL(inputImage, spot).rgb * Level, 0.0, 1.0);
                sum += dot(pow(c, vec3(2.2)), vec3(0.2126, 0.7152, 0.0722));
            }
        }
        gl_FragColor = vec4(vec3(sum / 256.0), 1.0);
    } else if (PASSINDEX == 1) {
        vec2 o = min(at, vec2(14.0, 7.0));
        float light = 0.25 * (tile_mean(o) + tile_mean(o + vec2(1.0, 0.0))
            + tile_mean(o + vec2(0.0, 1.0)) + tile_mean(o + vec2(1.0, 1.0)));
        gl_FragColor = vec4(1.0 - allowed(past(at), window_gain(at), light), 0.0, 0.0, 1.0);
    } else if (PASSINDEX == 2) {
        // the lowest gain of every window that reaches this tile or a neighbour, so blending between tiles never
        // exceeds the gain of a window that covers the pixel
        float low = 1.0;
        for (int y = -2; y <= 1; y++) {
            for (int x = -2; x <= 1; x++) {
                low = min(low, window_gain(clamp(at + vec2(float(x), float(y)), vec2(0.0), vec2(15.0, 8.0))));
            }
        }
        gl_FragColor = vec4(1.0 - low, 0.0, 0.0, 1.0);
    } else if (PASSINDEX == 3) {
        if (at.x < 15.5) {
            vec2 o = min(at, vec2(14.0, 7.0));
            float shown = 0.25 * (shown_at(o) + shown_at(o + vec2(1.0, 0.0))
                + shown_at(o + vec2(0.0, 1.0)) + shown_at(o + vec2(1.0, 1.0)));
            gl_FragColor = remember(past(at), shown);
        } else {
            float light = 0.0;
            for (int i = 0; i < 144; i++) {
                light += shown_at(vec2(mod(float(i), 16.0), floor((float(i) + 0.5) / 16.0))) / 144.0;
            }
            vec4 before = past(vec2(16.0, 0.0));
            float gain = allowed(before, 1.0 - past(vec2(17.0, 0.0)).r, light);
            gl_FragColor = at.x < 16.5 ? remember(before, gain * light) : vec4(1.0 - gain, 0.0, 0.0, 1.0);
        }
    } else {
        vec2 p = clamp(uv * vec2(16.0, 9.0) - 0.5, vec2(0.0), vec2(15.0, 8.0));
        vec2 i = floor(p);
        vec2 f = p - i;
        float below = mix(tile_gain(i), tile_gain(i + vec2(1.0, 0.0)), f.x);
        float above = mix(tile_gain(i + vec2(0.0, 1.0)), tile_gain(i + vec2(1.0, 1.0)), f.x);
        float gain = mix(below, above, f.y) * (1.0 - past(vec2(17.0, 0.0)).r);
        gl_FragColor = vec4(IMG_NORM_PIXEL(inputImage, uv).rgb * Level * pow(clamp(gain, 0.0, 1.0), 1.0 / 2.2), 1.0);
    }
}
