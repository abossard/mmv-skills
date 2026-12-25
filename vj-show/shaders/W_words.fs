/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Sung words as part of the picture. textImage comes from words.py (r letters, g soft field, b order of appearance, bottom left corner b = strength of the text). Without a text the look passes unchanged. WordLevel: presence, 0 passes the look through. WordMode: 0 fill (letters cut out of the light, filled by the look), 1 eclipse (black letters against a corona), 2 horizon (letters rise and reflect in water), 3 slices (slats that slide together), 4 print (the look prints rows of the word). Beat: light orbit, water travel, drift. Kick: corona. Snare: slat gap. Bass: ripple. WordDim: how far the look steps back. WordGlow, WordMotion, WordSettle (level at which the entrance is complete), WordHorizon, WordRows: style, from words.json.",
  "CATEGORIES": ["Show"],
  "INPUTS": [
    {"NAME": "inputImage", "TYPE": "image"},
    {"NAME": "textImage", "TYPE": "image"},
    {"NAME": "Beat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 100000},
    {"NAME": "Kick", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Snare", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Bass", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "WordLevel", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "WordMode", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 4},
    {"NAME": "WordDim", "TYPE": "float", "DEFAULT": 0.72, "MIN": 0, "MAX": 1},
    {"NAME": "WordGlow", "TYPE": "float", "DEFAULT": 0.55, "MIN": 0, "MAX": 1},
    {"NAME": "WordMotion", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "WordSettle", "TYPE": "float", "DEFAULT": 0.65, "MIN": 0.05, "MAX": 1},
    {"NAME": "WordHorizon", "TYPE": "float", "DEFAULT": 0.36, "MIN": 0.1, "MAX": 0.6},
    {"NAME": "WordRows", "TYPE": "float", "DEFAULT": 7, "MIN": 1, "MAX": 40}
  ]
}*/

// Everything is light: r main, g accent, b white. S_Grade colours it, so no colour is chosen here.

#define TAU 6.2831853

float hash(float n) { return fract(sin(n * 127.1 + 3.7) * 43758.5453); }

float noise(float x) { return mix(hash(floor(x)), hash(floor(x) + 1.0), smoothstep(0.0, 1.0, fract(x))); }

float ease(float x) { x = clamp(x, 0.0, 1.0); return x * x * (3.0 - 2.0 * x); }

vec3 look(vec2 uv) { return IMG_NORM_PIXEL(inputImage, clamp(uv, 0.0, 1.0)).rgb; }

// outside the text image there is no text
vec3 ink(vec2 uv) {
    vec2 inside = step(vec2(0.0), uv) * step(uv, vec2(1.0));
    return IMG_NORM_PIXEL(textImage, uv).rgb * inside.x * inside.y;
}

// The reveal of one letter, word or row: they follow each other while the level rises.
float element(float order, float reveal) { return ease(reveal * 1.7 - order * 0.7); }

// words.py writes how strong the current text is into the bottom left corner; 0 without a text.
float strength() { return IMG_NORM_PIXEL(textImage, vec2(0.001, 0.001)).b; }

// The look steps back, most where the words are.
vec3 recede(vec3 image, float near) { return image * (1.0 - WordDim * (0.45 * strength() + 0.55 * sqrt(near))); }

// The letters are windows into the look, magnified and exposed up; a slow sheen keeps them readable over black.
vec3 fill(vec2 uv, vec2 px, float aspect, float reveal) {
    float shown = element(ink(uv).b, reveal);
    vec2 at = (uv - 0.5) / (1.0 + 0.07 * (1.0 - shown)) + 0.5;
    vec3 text = ink(at);
    vec2 drift = vec2(sin(Beat * TAU / 32.0), cos(Beat * TAU / 48.0)) * 0.10 * WordMotion;
    vec3 seen = max(look((uv - 0.5) * 0.30 + 0.5 + drift), look((uv - 0.5) * 0.62 + 0.5 - drift));
    vec3 inner = (1.0 - exp(-seen * 3.0)) * 0.85;
    float band = 0.5 + 0.5 * sin((uv.x * aspect * 0.45 + uv.y * 0.55) * TAU - Beat * TAU / 8.0);
    band = pow(band, 7.0);
    float up = clamp((uv.y - 0.3) / 0.4, 0.0, 1.0);
    vec3 body = inner + vec3(0.13 + 0.27 * up + 0.55 * band, 0.03, 0.22 * band * band);
    float outline = max(text.r - min(min(ink(at + vec2(2.0 * px.x, 0.0)).r, ink(at - vec2(2.0 * px.x, 0.0)).r),
                                     min(ink(at + vec2(0.0, 2.0 * px.y)).r, ink(at - vec2(0.0, 2.0 * px.y)).r)), 0.0);
    float letter = text.r * shown;
    vec3 around = recede(look(uv), text.g * shown);
    around.g += text.g * text.g * (1.0 - text.r) * shown * WordGlow * 0.30;
    return mix(around, body, letter) + vec3(0.30, 0.0, 0.45) * outline * shown;
}

// Black letters in front of a hidden light that wanders behind them: corona, shafts, one bright edge.
vec3 eclipse(vec2 uv, vec2 px, float aspect, float reveal) {
    float shown = element(ink(uv).b, reveal);
    vec3 text = ink(uv);
    vec2 source = vec2(0.5 + 0.30 * sin(Beat * TAU / 32.0 * (0.5 + WordMotion)),
                       0.60 + 0.12 * cos(Beat * TAU / 64.0));
    vec2 toward = (source - uv) * vec2(aspect, 1.0);
    vec2 sun = toward / max(length(toward), 1e-4);
    vec2 reach = vec2(0.007 / aspect, 0.007);
    vec2 slope = vec2(ink(uv - vec2(reach.x, 0.0)).g - ink(uv + vec2(reach.x, 0.0)).g,
                      ink(uv - vec2(0.0, reach.y)).g - ink(uv + vec2(0.0, reach.y)).g);
    vec2 normal = slope / max(length(slope), 1e-4);
    float facing = max(dot(normal, sun), 0.0);

    // shafts: the glow around the letters, smeared away from the light
    vec2 stride = (source - uv) * 0.014;
    vec2 at = uv + stride * fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
    float shaft = 0.0;
    for (int i = 0; i < 18; i++) {
        vec3 there = ink(at);
        shaft += there.g * (1.0 - there.r) * (1.0 - float(i) / 18.0);
        at += stride;
    }
    float near = exp(-length(toward) * 1.6);
    float power = (0.72 + 0.36 * Kick) * (0.45 + 1.0 * WordGlow);
    shaft *= 0.10 * (0.20 + 1.4 * near * near) * power * shown;
    float corona = text.g * text.g * (0.06 + 0.80 * facing * facing + 0.45 * near) * power;

    float spread = max(max(ink(uv + vec2(2.0 * px.x, 0.0)).r, ink(uv - vec2(2.0 * px.x, 0.0)).r),
                       max(ink(uv + vec2(0.0, 2.0 * px.y)).r, ink(uv - vec2(0.0, 2.0 * px.y)).r));
    float rim = max(spread - text.r, 0.0) * (0.16 + 0.84 * facing * facing) * shown;
    // inside the body, the edge that faces the light catches a thin line of it
    float catchlight = max(text.r - ink(uv + sun * px * 5.0).r, 0.0) * shown;
    vec3 behind = recede(look(uv), text.g * shown) * (1.0 - text.r * shown);
    float open = 1.0 - text.r * shown;
    float amount = (corona * shown + shaft) * open;
    return behind + vec3(amount + rim + catchlight * 0.40,
                         amount * amount * 0.35 + shaft * open * 0.20,
                         rim * facing * facing * 0.9 + corona * near * open * shown * 0.25);
}

// The words rise from behind a horizon and lie in the water below it.
vec3 horizon(vec2 uv, vec2 px, float aspect, float reveal) {
    float h = WordHorizon;
    float shown = element(ink(vec2(uv.x, max(uv.y, h + 0.05))).b, reveal);
    float sink = (1.0 - shown) * 0.24;
    vec3 image = look(uv);
    vec3 light;
    if (uv.y >= h) {
        vec3 text = ink(uv + vec2(0.0, sink));
        float up = clamp((uv.y - h) / 0.32, 0.0, 1.0);
        vec3 body = vec3(0.42 + 0.36 * up, 0.03, 0.36 * up * up * up) + image * 0.45;
        float rim = max(text.r - ink(uv + vec2(0.0, sink + 3.0 * px.y)).r, 0.0);
        light = mix(image * (1.0 - WordDim * sqrt(text.g)), body, text.r);
        light += vec3(0.0, text.g * text.g * (1.0 - text.r) * WordGlow * 0.30, rim * 0.6);
        light.g += exp(-(uv.y - h) * 22.0) * 0.14 * reveal * (1.0 - text.r) * strength();
    } else {
        float deep = (h - uv.y) / h;
        float travel = 0.16 / (0.05 + h - uv.y);
        float wave = sin(travel * 9.0 + uv.x * aspect * 7.0 + Beat * TAU / 4.0)
                   + sin(travel * 17.0 - uv.x * aspect * 13.0 + Beat * TAU / 8.0);
        vec2 mirrored = vec2(uv.x + wave * (0.0012 + 0.0050 * Bass * WordMotion * 2.0) * (0.3 + 2.2 * deep),
                             h + (h - uv.y) * 1.08 + sink);
        float image_of = ink(mirrored).r * 0.8 + ink(mirrored).g * 0.2;
        float blur = clamp(0.16 * 7.0 * px.y / pow(0.05 + h - uv.y, 2.0), 0.03, 0.5);
        float sliver = smoothstep(0.5 - blur, 0.5 + blur, abs(fract(travel * 7.0 + Beat * 0.25) - 0.5) * 2.0);
        float fade = max(1.0 - deep * 0.95, 0.0);
        float amount = image_of * fade * fade * (0.10 + 0.80 * sliver) * step(uv.y, h - px.y);
        light = image * (1.0 - WordDim * sqrt(image_of)) + vec3(amount * 0.55, amount * 0.70, 0.0);
    }
    float line = 1.0 - smoothstep(0.6 * px.y, 1.8 * px.y, abs(uv.y - h));
    line *= exp(-pow(abs(uv.x - 0.5) / (0.46 * reveal + 0.001), 6.0)) * ease(reveal * 3.0) * strength();
    return light + vec3(line * 0.8, 0.0, line * exp(-pow((uv.x - 0.5) * 5.0, 2.0)) * 0.6);
}

// Slats of the picture and of the words slide in from both sides and lock together.
vec3 slices(vec2 uv, vec2 px, float reveal) {
    float count = 26.0;
    float slat = floor(uv.y * count);
    float seed = hash(slat);
    float locked = ease(reveal * 1.6 - seed * 0.6);
    float side = mod(slat, 2.0) * 2.0 - 1.0;
    float away = (1.0 - locked) * (1.0 - locked);
    float shift = side * (away * (0.20 + 0.30 * seed) + 0.0022 * WordMotion * exp(-fract(Beat) * 5.0));
    float f = fract(uv.y * count);
    float aa = px.y * count;
    float low = 0.03 + 0.10 * Snare;
    float body = smoothstep(low, low + aa, f) * (1.0 - smoothstep(0.95 - aa, 0.95, f));
    vec3 text = ink(uv + vec2(shift, 0.0));
    float letter = text.r * body * ease(locked * 3.0);
    float trail = ink(uv + vec2(shift * 1.35, 0.0)).r * body * away * ease(locked * 3.0);
    float near = ink(uv).g * reveal;
    vec3 image = look(uv + vec2(side * away * 0.03 * strength(), 0.0));
    float run = 0.5 + 0.5 * sin(slat * 0.62 - Beat * TAU / 4.0);             // a soft light climbs the slats
    run *= run;
    vec3 lit = vec3(0.26 + 0.30 * locked + 0.42 * run, (1.0 - locked) * 0.6 + 0.02, 0.45 * locked * run * run * f)
             + (1.0 - exp(-look(uv + vec2(shift, 0.0)) * 3.0)) * 0.7;
    vec3 around = recede(image, near);
    around.g += text.g * text.g * WordGlow * 0.30 * locked;
    return mix(around, lit, letter) + vec3(0.0, trail * 0.55 * (1.0 - letter), 0.0);
}

// Rows of the word cover the frame; they show where the look has light.
vec3 print_rows(vec2 uv, float reveal) {
    float row = floor(uv.y * WordRows);
    float side = mod(row, 2.0) * 2.0 - 1.0;
    float shown = ease(reveal * 2.0 - uv.x * 0.5 - (1.0 - row / WordRows) * 0.5);
    float text = ink(vec2(fract(uv.x + side * Beat * WordMotion / 96.0), uv.y)).r;
    vec3 image = look(uv);
    vec3 magnified = look((uv - 0.5) * 0.4 + 0.5);
    float wave = 0.5 + 0.5 * sin((uv.x * 0.7 - uv.y * 0.5) * TAU - Beat * TAU / 16.0);
    vec3 printed = image * 1.7 + magnified * 0.9 + vec3(0.02, 0.015 + 0.16 * wave * wave * wave, 0.0);
    vec3 ground = image * (1.0 - WordDim * 0.75 * shown * strength());
    return mix(ground, printed, text * shown);
}

void main() {
    vec2 uv = isf_FragNormCoord;
    vec3 image = IMG_NORM_PIXEL(inputImage, uv).rgb;
    if (WordLevel <= 0.0) {
        gl_FragColor = vec4(image, 1.0);
        return;
    }
    vec2 px = 1.0 / RENDERSIZE;
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float mode = floor(WordMode + 0.5);
    float reveal = ease(WordLevel / WordSettle);
    vec3 light = mode < 0.5 ? fill(uv, px, aspect, reveal)
               : mode < 1.5 ? eclipse(uv, px, aspect, reveal)
               : mode < 2.5 ? horizon(uv, px, aspect, reveal)
               : mode < 3.5 ? slices(uv, px, reveal)
               : print_rows(uv, reveal);
    gl_FragColor = vec4(clamp(mix(image, light, ease(WordLevel)), 0.0, 1.0), 1.0);
}
