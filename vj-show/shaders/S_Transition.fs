/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Deck change from inputImage (deck A) to nextImage (deck B); each deck counts with its alpha. Progress 0 is exactly A, 1 is exactly B. Mode: 0 dissolve, 1 wipe, 2 cut, 3 zoom through.",
  "CATEGORIES": ["Show"],
  "INPUTS": [
    {"NAME": "inputImage", "TYPE": "image"},
    {"NAME": "nextImage", "TYPE": "image"},
    {"NAME": "Progress", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Mode", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 3}
  ]
}*/

// Black outside the frame, so a shrunken picture floats in dark space instead of smearing its edge.
float inside(vec2 uv) {
    vec2 in_frame = step(vec2(0.0), uv) * step(uv, vec2(1.0));
    return in_frame.x * in_frame.y;
}

// A mask of Magic cuts only alpha, and the grade reads only the three light amounts: cut alpha is no light.
vec3 light(vec4 pixel) { return pixel.rgb * pixel.a; }

void main() {
    vec2 uv = isf_FragNormCoord;
    float p = clamp(Progress, 0.0, 1.0);
    float mode = floor(Mode + 0.5);
    vec3 a, b;
    float share;

    if (mode > 2.5) {
        vec2 from_a = 0.5 + (uv - 0.5) / (1.0 + 2.5 * p * p);
        vec2 from_b = 0.5 + (uv - 0.5) / (0.5 + 0.5 * p * (2.0 - p));
        a = light(IMG_NORM_PIXEL(inputImage, from_a));
        b = light(IMG_NORM_PIXEL(nextImage, from_b)) * inside(from_b);
        share = smoothstep(0.15, 0.85, p);
    } else {
        a = light(IMG_NORM_PIXEL(inputImage, uv));
        b = light(IMG_NORM_PIXEL(nextImage, uv));
        if (mode > 1.5) {
            share = step(0.5, p);
        } else if (mode > 0.5) {
            // a soft slanted front, left to right; 0..1 across the frame at any aspect
            float aspect = RENDERSIZE.x / RENDERSIZE.y;
            float across = (uv.x * aspect + (1.0 - uv.y) * 0.35) / (aspect + 0.35);
            float soft = 0.08;
            float front = mix(-soft, 1.0 + soft, smoothstep(0.0, 1.0, p));
            share = 1.0 - smoothstep(front - soft, front + soft, across);
        } else {
            share = smoothstep(0.0, 1.0, p);
        }
    }
    gl_FragColor = vec4(mix(a, b, share), 1.0);
}
