/*{
  "ISFVSN": "2.0",
  "CREDIT": "mmv-skills",
  "DESCRIPTION": "Slats: a few wide blinds in front of the picture. Variant: 0 one wide clear opening with a few louvres above and below that drift away from it, 1 vertical blades of unequal width, mirrored, 2 one diagonal bar with two thin bars that turns a quarter every 16 beats, 3 fan of wedges from a point under the screen. ParamA opening, ParamB where the blinds open most (0), blade width (1), bar offset (2), fan pivot (3). Beat: slow drift and turns. Kick: the slats open a little. Snare: light on the slat edges. Hat: white glint on the edges. Tension: the slats close. Drop: fully open.",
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

#define TAU 6.2831853

float hash(float n) { return fract(sin(n * 91.3458) * 47453.5453); }
float fill(float d) { float aa = 0.9 / RENDERSIZE.y; return 1.0 - smoothstep(-aa, aa, d); }

void main() {
    float asp = RENDERSIZE.x / RENDERSIZE.y;
    vec2 uv = isf_FragNormCoord;
    vec2 p = (uv - 0.5) * vec2(asp, 1.0);
    float variant = floor(Variant + 0.5);
    float drop = smoothstep(0.0, 0.8, Drop);
    float open = mix(0.48, 0.96, ParamA) * (1.0 - 0.86 * smoothstep(0.0, 1.0, Tension)) + 0.08 * Kick;
    float d;                                                  // < 0 inside an opening

    if (variant < 0.5) {
        // nothing crosses the middle: the bars start past the edges of the central opening
        float from = abs(p.y - (ParamB - 0.5) * 0.5) - (0.03 + 0.27 * open);
        float pitch = 0.19;
        float wide = clamp(open * (0.86 - 1.3 * max(from, 0.0)), 0.0, 0.92);
        float slot = (abs(fract(from / pitch - Beat / 16.0) - 0.5) - 0.5 * wide) * pitch;
        d = min(from, slot);
    } else if (variant < 1.5) {
        float pitch = mix(0.12, 0.34, ParamB);
        float x = abs(p.x) / pitch + 0.5;
        float blade = floor(x);
        float bar = Beat / 4.0;
        float ease = smoothstep(0.0, 1.0, min(fract(bar) * 4.0, 1.0));
        float amount = mix(hash(blade + 7.0 * floor(bar) - 7.0), hash(blade + 7.0 * floor(bar)), ease);
        float wide = blade < 0.5 ? 0.55 * open + 0.45 : open * (0.35 + 0.95 * amount);
        d = (abs(fract(x) - 0.5) - 0.5 * min(wide, 0.92)) * pitch;
    } else if (variant < 2.5) {
        float phrase = Beat / 16.0;
        float turn = floor(phrase) - 1.0 + smoothstep(0.0, 1.0, min(fract(phrase) * 8.0, 1.0));
        float angle = TAU * (0.125 + 0.25 * turn);
        float along = dot(p, vec2(cos(angle), sin(angle))) - (ParamB - 0.5) * 0.6;
        float half_wide = 0.40 * open;
        float side = abs(abs(along) - half_wide - 0.17) - 0.075 * open;
        d = min(abs(along) - half_wide, side);
    } else {
        vec2 v = p - vec2((ParamB - 0.5) * 1.6, -0.95);
        float pitch = 0.17;
        float a = atan(v.x, v.y) / pitch + Beat / 16.0;
        d = (abs(fract(a) - 0.5) - 0.5 * min(open, 0.94)) * pitch * length(v);
    }

    d = mix(d, -1.0, drop);
    vec3 light = IMG_NORM_PIXEL(inputImage, uv).rgb * fill(d);
    float edge = 1.0 - smoothstep(0.0, max(0.0025, 1.8 / RENDERSIZE.y), abs(d));
    float reach = exp(-dot(p, p) * 2.2);
    light.g += edge * reach * (0.05 + 0.20 * Snare) * (1.0 - drop);
    light.b += edge * reach * reach * 0.35 * Hat * (1.0 - drop);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
