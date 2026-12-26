/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Turns a plain text of Magic (inputImage) into the text image of W_words: r letters, g soft field, b order of appearance from left to right, bottom left corner b = strength. Rows above 1 repeats the text in that many rows, for the print style.",
  "CATEGORIES": ["Show"],
  "INPUTS": [
    {"NAME": "inputImage", "TYPE": "image"},
    {"NAME": "Rows", "TYPE": "float", "DEFAULT": 1, "MIN": 1, "MAX": 12}
  ],
  "PASSES": [
    {"TARGET": "letters", "WIDTH": "$WIDTH/4", "HEIGHT": "$HEIGHT/4"},
    {"TARGET": "across", "WIDTH": "$WIDTH/4", "HEIGHT": "$HEIGHT/4"},
    {"TARGET": "soft", "WIDTH": "$WIDTH/4", "HEIGHT": "$HEIGHT/4"},
    {}
  ]
}*/

// In rows, the middle band of the picture, where the text is, fills each row, three times across.
float letters_at(vec2 uv) {
    vec2 at = uv;
    if (Rows > 1.5) {
        at = vec2(fract((uv.x - 0.5) * 3.0 + 0.5 + 0.5 * floor(uv.y * Rows)), 0.5 + (fract(uv.y * Rows) - 0.5) * 0.32);
    }
    vec4 c = IMG_NORM_PIXEL(inputImage, at);
    return max(c.r, max(c.g, c.b)) * c.a;
}

// 9 texel gaussian in 5 bilinear taps, its width a share of the screen height
float blur(vec2 uv, vec2 step_) {
    float sum = 0.0;
    for (int i = -4; i <= 4; i++) {
        float x = float(i);
        sum += (PASSINDEX == 1 ? IMG_NORM_PIXEL(letters, uv + step_ * x).r : IMG_NORM_PIXEL(across, uv + step_ * x).r)
            * exp(-x * x / 8.0);
    }
    return sum / 4.9;
}

void main() {
    vec2 uv = isf_FragNormCoord;
    vec2 reach = vec2(RENDERSIZE.y / RENDERSIZE.x, 1.0) * 0.012;
    if (PASSINDEX == 0) {
        gl_FragColor = vec4(vec3(letters_at(uv)), 1.0);
    } else if (PASSINDEX == 1) {
        gl_FragColor = vec4(vec3(blur(uv, vec2(reach.x, 0.0))), 1.0);
    } else if (PASSINDEX == 2) {
        gl_FragColor = vec4(vec3(blur(uv, vec2(0.0, reach.y))), 1.0);
    } else if (uv.x < 0.004 && uv.y < 0.006) {
        gl_FragColor = vec4(0.0, 0.0, 1.0, 1.0);
    } else {
        float order = clamp((uv.x - 0.5) / 0.85 + 0.5, 0.0, 1.0);
        gl_FragColor = vec4(letters_at(uv), IMG_NORM_PIXEL(soft, uv).r, order, 1.0);
    }
}
