/*{
  "ISFVSN": "2.0",
  "CREDIT": "mmv-skills",
  "DESCRIPTION": "Depth zoom: dim copies of the picture at several distances behind it. Variant: 0 endless copies that come toward the viewer, 1 two dim far copies left and right that sway, 2 streaks of light from the centre, 3 a corridor of copies whose far end swings. ParamA depth step (streak length in 2), ParamB light of the far copies. Beat: the copies travel, sway or swing. Kick: the whole picture and the copies light up (0, 1, 3), the streaks get longer and brighter (2). Snare: far copies answer. Tension: more depth. Drop: far copies flare.",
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

vec3 picture(vec2 q) { return IMG_NORM_PIXEL(inputImage, clamp(q / vec2(aspect(), 1.0) + 0.5, 0.0, 1.0)).rgb; }

// one copy of the picture, faded at its own edges so no rectangle shows
vec3 copy(vec2 q) {
    vec2 edge = 1.0 - smoothstep(vec2(0.55, 0.55), vec2(1.0, 1.0), abs(q) / (vec2(aspect(), 1.0) * 0.5));
    return picture(q) * edge.x * edge.y;
}

void main() {
    float asp = aspect();
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(asp, 1.0);
    float variant = floor(Variant + 0.5);
    float far = (0.25 + 0.75 * ParamB) * (1.0 + 0.25 * Snare + 0.2 * Drop);
    float beat_on = min(0.45 + 0.75 * Kick + 0.5 * Drop, 1.2);    // the copies rest low and light up on a kick
    float shut = smoothstep(0.0, 1.0, Tension);
    vec3 light = vec3(0.0);

    if (variant < 0.5) {
        float base = mix(1.45, 2.4, ParamA);
        float travel = fract(Beat / 8.0);
        light = picture(p);
        for (int i = 0; i < 5; i++) {
            float level = float(i) + travel;                  // 2 is life size
            float weight = far * 0.6 * beat_on * smoothstep(0.0, 1.0, level) * (1.0 - smoothstep(2.0, 4.0, level))
                * smoothstep(0.0, 0.6, abs(level - 2.0)) * (1.0 - 0.3 * shut);
            light = max(light, copy(p / pow(base, level - 2.0)) * weight);
        }
    } else if (variant < 1.5) {
        light = picture(p);
        float sway = 0.05 * sin(Beat * TAU / 16.0);
        float step_in = mix(1.35, 2.4, ParamA);
        for (int i = 1; i <= 2; i++) {
            float n = float(i);
            float scale = pow(step_in, -n * 0.6);
            float out_x = (0.34 + 0.14 * shut) * asp * 0.5 * n + sway * n;
            vec2 left = (p - vec2(-out_x, 0.03 * n)) / scale;
            vec2 right = (p - vec2(out_x, 0.03 * n)) / scale;
            float weight = far * (n < 1.5 ? 0.62 : 0.38) * beat_on;
            light = max(light, max(copy(left), copy(vec2(-right.x, right.y))) * weight);
        }
    } else if (variant < 2.5) {
        light = picture(p);
        float len = mix(0.15, 0.55, ParamA) * (0.35 + 0.65 * Kick + 0.9 * shut);
        float jitter = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
        vec3 streak = vec3(0.0);
        for (int i = 0; i < 24; i++) {
            float t = (float(i) + jitter) / 24.0;
            streak += picture(p * (1.0 - len * t)) * (1.0 - t);
        }
        light = max(light, streak / mix(15.0, 8.0, max(Kick, 0.5 * Drop)) * far);
    } else {
        // a corridor of screens; its far end swings from side to side
        vec2 far_end = vec2(0.55 * sin(Beat * TAU / 32.0), 0.16 + 0.06 * sin(Beat * TAU / 16.0));
        float step_in = mix(0.52, 0.76, ParamA);
        float scale = 1.0;
        for (int i = 0; i < 5; i++) {
            vec2 q = far_end + (p - far_end) / scale;
            float weight = i == 0 ? 1.0 : far * beat_on * pow(0.72, float(i - 1)) * (1.0 - 0.25 * shut * float(i - 1));
            light = max(light, copy(q) * weight);
            scale *= step_in * (1.0 - 0.12 * shut);
        }
    }

    gl_FragColor = vec4(clamp(light * (0.5 + 0.8 * Kick), 0.0, 1.0), 1.0);
}
