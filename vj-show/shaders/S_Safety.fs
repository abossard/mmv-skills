/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Last pass of the show: master level, then a flash limit on the picture that is really shown (a flash of ITU-R BT.1702: a rise and fall of 0.1 in relative luminance). Every block of 2x2 tiles of a 16x9 grid, and the whole frame: at most 3 flashes in 1.05 s. Cells of 1/96 of the width: at most 20% of the frame flashes more often. Over a limit the region is held just under a flash. Darkening is never held back. Under the limits the picture passes unchanged. Level: master dim and blackout.",
  "CATEGORIES": ["Show"],
  "INPUTS": [
    {"NAME": "inputImage", "TYPE": "image"},
    {"NAME": "Level", "TYPE": "float", "DEFAULT": 1, "MIN": 0, "MAX": 1}
  ],
  "PASSES": [
    {"TARGET": "light", "WIDTH": "480", "HEIGHT": "270", "FLOAT": true},
    {"TARGET": "means", "WIDTH": "16", "HEIGHT": "9", "FLOAT": true},
    {"TARGET": "gains", "WIDTH": "16", "HEIGHT": "9", "PERSISTENT": true, "FLOAT": true},
    {"TARGET": "lowest", "WIDTH": "16", "HEIGHT": "9", "FLOAT": true},
    {"TARGET": "cells", "WIDTH": "96", "HEIGHT": "54", "FLOAT": true},
    {"TARGET": "frame", "WIDTH": "1", "HEIGHT": "1", "PERSISTENT": true, "FLOAT": true},
    {"TARGET": "tally", "WIDTH": "16", "HEIGHT": "9", "FLOAT": true},
    {"TARGET": "share", "WIDTH": "1", "HEIGHT": "1", "FLOAT": true},
    {"TARGET": "hold", "WIDTH": "96", "HEIGHT": "54", "PERSISTENT": true, "FLOAT": true},
    {"TARGET": "firm", "WIDTH": "96", "HEIGHT": "54", "FLOAT": true},
    {"TARGET": "seen", "WIDTH": "96", "HEIGHT": "54", "PERSISTENT": true, "FLOAT": true},
    {"TARGET": "history", "WIDTH": "17", "HEIGHT": "9", "PERSISTENT": true, "FLOAT": true},
    {}
  ]
}*/

// Sizes: a tile is 30x30 texels of `light`, 6x6 cells. A window is 2x2 tiles, named by its lower left one.
// Per frame: tile means, one gain per window, the lowest gain that reaches each tile, the light of every cell under
// those gains, one gain for the frame, then the cells that want to rise too often. The histories record what is
// really shown, after all three gains, so a release of one gain cannot make a flash of its own.
// History (seen: cells; history: x 0..15 windows, x 16 row 0 the frame)
//   = (age budget of the last three rises, 0.49 * reference luminance + 0.5 while high)
// Gain buffers hold 1 - gain, so a fresh buffer means full picture.

#define RISE 0.06
// a cell judges area only: it counts nearer to the 0.1 of a flash, so that moving lines do not add up
#define CELL_RISE 0.09
#define WINDOW 1.05
#define RECOVER 0.5
#define AREA 0.2
#define RECENT WINDOW
#define TILES vec2(16.0, 9.0)
#define CELLS vec2(96.0, 54.0)
#define TEXELS vec2(480.0, 270.0)
#define AT(image, at, size) IMG_NORM_PIXEL(image, ((at) + 0.5) / (size))

float step_time() { return clamp(TIMEDELTA, 0.0, 1.0 / 30.0); }
float tile_mean(vec2 tile) { return AT(means, tile, TILES).r; }
float window_gain(vec2 tile) { return 1.0 - AT(gains, tile, TILES).r; }
float tile_gain(vec2 tile) { return 1.0 - AT(lowest, tile, TILES).r; }
float frame_gain() { return 1.0 - AT(frame, vec2(0.0), vec2(1.0)).r; }

// the tile gains, blended between tile centres
float block_gain(vec2 uv) {
    vec2 p = clamp(uv * TILES - 0.5, vec2(0.0), TILES - 1.0);
    vec2 i = floor(p);
    vec2 f = p - i;
    float below = mix(tile_gain(i), tile_gain(i + vec2(1.0, 0.0)), f.x);
    float above = mix(tile_gain(i + vec2(0.0, 1.0)), tile_gain(i + vec2(1.0, 1.0)), f.x);
    return mix(below, above, f.y);
}

// the light of a cell as it would be shown without the cell's own gain
float candidate(vec2 cell) { return AT(cells, cell, CELLS).r * frame_gain(); }
float cell_gain(vec2 cell) { return 1.0 - AT(firm, cell, CELLS).r; }
float shown(vec2 cell) { return candidate(cell) * cell_gain(cell); }

bool spent(vec4 before) { return before.a < 0.495 && before.b - step_time() / WINDOW > 0.0; }
// the most light that is still no rise
float ceiling_of(vec4 before, float rise) { return before.a / 0.49 + 0.9 * rise; }

// The gain a region may use now, from what it has already done and the gain it had.
float allowed(vec4 before, float held, float light) {
    if (spent(before)) {
        return min(held, min(1.0, ceiling_of(before, RISE) / max(light, 0.0001)));
    }
    return min(1.0, held + RECOVER * step_time());
}

// The region's history after it has shown luminance `now`.
vec4 remember(vec4 before, float now, float rise) {
    vec3 budget = max(before.rgb - step_time() / WINDOW, 0.0);
    float high = step(0.495, before.a);
    float ref = (before.a - 0.5 * high) / 0.49;
    if (high < 0.5) {
        ref = min(ref, now);
        if (now > ref + rise) {
            budget = vec3(1.0, budget.x, budget.y);
            high = 1.0;
            ref = now;
        }
    } else {
        // a rise is as old as its last step up: a viewer sees it only when it is 0.1 high, later than it counts here
        if (now > ref) {
            budget.x = 1.0;
            ref = now;
        }
        if (now < ref - rise) {
            high = 0.0;
            ref = now;
        }
    }
    return vec4(budget, 0.5 * high + 0.49 * clamp(ref, 0.0, 1.0));
}

void main() {
    vec2 uv = isf_FragNormCoord;
    vec2 at = floor(gl_FragCoord.xy);
    if (PASSINDEX == 0) {
        float sum = 0.0;
        for (int y = 0; y < 4; y++) {
            for (int x = 0; x < 4; x++) {
                vec2 spot = (at + (vec2(float(x), float(y)) + 0.5) / 4.0) / TEXELS;
                vec3 c = clamp(IMG_NORM_PIXEL(inputImage, spot).rgb * Level, 0.0, 1.0);
                sum += dot(pow(c, vec3(2.2)), vec3(0.2126, 0.7152, 0.0722));
            }
        }
        gl_FragColor = vec4(vec3(sum / 16.0), 1.0);
    } else if (PASSINDEX == 1) {
        float sum = 0.0;
        for (int y = 0; y < 30; y++) {
            for (int x = 0; x < 30; x++) {
                sum += AT(light, at * 30.0 + vec2(float(x), float(y)), TEXELS).r;
            }
        }
        gl_FragColor = vec4(vec3(sum / 900.0), 1.0);
    } else if (PASSINDEX == 2) {
        vec2 o = min(at, TILES - 2.0);
        float mean = 0.25 * (tile_mean(o) + tile_mean(o + vec2(1.0, 0.0))
            + tile_mean(o + vec2(0.0, 1.0)) + tile_mean(o + vec2(1.0, 1.0)));
        gl_FragColor = vec4(1.0 - allowed(AT(history, at, vec2(17.0, 9.0)), window_gain(at), mean), 0.0, 0.0, 1.0);
    } else if (PASSINDEX == 3) {
        // the lowest gain of every window that reaches this tile or a neighbour, so blending between tiles never
        // exceeds the gain of a window that covers the pixel
        float low = 1.0;
        for (int y = -2; y <= 1; y++) {
            for (int x = -2; x <= 1; x++) {
                low = min(low, window_gain(clamp(at + vec2(float(x), float(y)), vec2(0.0), TILES - 1.0)));
            }
        }
        gl_FragColor = vec4(1.0 - low, 0.0, 0.0, 1.0);
    } else if (PASSINDEX == 4) {
        float sum = 0.0;
        for (int y = 0; y < 5; y++) {
            for (int x = 0; x < 5; x++) {
                vec2 texel = at * 5.0 + vec2(float(x), float(y));
                sum += AT(light, texel, TEXELS).r * block_gain((texel + 0.5) / TEXELS);
            }
        }
        gl_FragColor = vec4(vec3(sum / 25.0), 1.0);
    } else if (PASSINDEX == 5) {
        float sum = 0.0;
        for (int y = 0; y < 54; y++) {
            for (int x = 0; x < 96; x++) {
                sum += AT(cells, vec2(float(x), float(y)), CELLS).r;
            }
        }
        float gain = allowed(AT(history, vec2(16.0, 0.0), vec2(17.0, 9.0)), frame_gain(), sum / 5184.0);
        gl_FragColor = vec4(1.0 - gain, 0.0, 0.0, 1.0);
    } else if (PASSINDEX == 6) {
        float busy = 0.0;
        for (int y = 0; y < 6; y++) {
            for (int x = 0; x < 6; x++) {
                vec2 cell = at * 6.0 + vec2(float(x), float(y));
                vec4 before = AT(seen, cell, CELLS);
                bool wants = spent(before) && candidate(cell) > ceiling_of(before, CELL_RISE);
                busy += wants || AT(hold, cell, CELLS).g > step_time() ? 1.0 : 0.0;
            }
        }
        gl_FragColor = vec4(vec3(busy / 36.0), 1.0);
    } else if (PASSINDEX == 7) {
        float sum = 0.0;
        for (int y = 0; y < 9; y++) {
            for (int x = 0; x < 16; x++) {
                sum += AT(tally, vec2(float(x), float(y)), TILES).r;
            }
        }
        gl_FragColor = vec4(vec3(sum / 144.0), 1.0);
    } else if (PASSINDEX == 8) {
        vec4 before = AT(seen, at, CELLS);
        float now = candidate(at);
        float recent = max(AT(hold, at, CELLS).g - step_time(), 0.0);
        float gain = 1.0;
        if (spent(before) && now > ceiling_of(before, CELL_RISE)) {
            if (AT(share, vec2(0.0), vec2(1.0)).r > AREA) {
                gain = ceiling_of(before, CELL_RISE) / now;
            } else {
                recent = RECENT;
            }
        }
        gl_FragColor = vec4(1.0 - gain, recent, 0.0, 1.0);
    } else if (PASSINDEX == 9) {
        // a held cell holds its neighbours: a pattern as fine as a cell flashes in cells whose mean light stays
        float most = 0.0;
        for (int y = -1; y <= 1; y++) {
            for (int x = -1; x <= 1; x++) {
                most = max(most, AT(hold, clamp(at + vec2(float(x), float(y)), vec2(0.0), CELLS - 1.0), CELLS).r);
            }
        }
        gl_FragColor = vec4(most, 0.0, 0.0, 1.0);
    } else if (PASSINDEX == 10) {
        gl_FragColor = remember(AT(seen, at, CELLS), shown(at), CELL_RISE);
    } else if (PASSINDEX == 11) {
        float sum = 0.0;
        if (at.x < 15.5) {
            vec2 o = min(at, TILES - 2.0) * 6.0;
            for (int y = 0; y < 12; y++) {
                for (int x = 0; x < 12; x++) {
                    sum += shown(o + vec2(float(x), float(y)));
                }
            }
            sum /= 144.0;
        } else if (at.y < 0.5) {
            for (int y = 0; y < 54; y++) {
                for (int x = 0; x < 96; x++) {
                    sum += shown(vec2(float(x), float(y)));
                }
            }
            sum /= 5184.0;
        }
        gl_FragColor = remember(AT(history, at, vec2(17.0, 9.0)), sum, RISE);
    } else {
        float gain = block_gain(uv) * frame_gain() * cell_gain(floor(uv * CELLS));
        gl_FragColor = vec4(IMG_NORM_PIXEL(inputImage, uv).rgb * Level * pow(clamp(gain, 0.0, 1.0), 1.0 / 2.2), 1.0);
    }
}
