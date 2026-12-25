/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Ribbon: one endless hose drawn only by its contour lines, knotted and turning in depth, front loops hide back loops. Variant: 0 trefoil knot, 1 five-loop knot, 2 toroidal coil, 3 wide loose curls. ParamA knot size, ParamB hose thickness. Beat: the knot turns. Kick: a light pulse runs along the hose. Snare: the inner contour lines flare. Hat: white cross ticks. Bass: the hose swells. Energy: halo contour around the hose. Tension: the coils pull tight and spin, near dark before the drop. Drop: echo contours jump off the hose.",
  "CATEGORIES": ["ribbon"],
  "CREDIT": "mmv-skills",
  "INPUTS": [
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
  ],
  "PASSES": [
    {"TARGET": "path", "WIDTH": "177", "HEIGHT": "1", "FLOAT": true},
    {}
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.
// Pass 0 writes the curve: texels 0..160 are projected points, 161..176 the bounding circle of each 10 segments.

#define TAU 6.2831853
#define POINTS 160.0
#define GROUPS 16
#define RUN 10

vec3 curve(float f) {
    float t = f * TAU;
    float kind = floor(Variant + 0.5);
    float tight = smoothstep(0.0, 1.0, Tension);
    vec3 q;
    if (kind < 0.5) {
        float a = 0.135 + 0.035 * sin(Beat * TAU / 32.0) - 0.04 * tight;
        float r = 0.245 + a * cos(3.0 * t);
        q = vec3(r * cos(2.0 * t), r * sin(2.0 * t), a * 1.15 * sin(3.0 * t));
    } else if (kind < 1.5) {
        float a = 0.145 + 0.025 * sin(Beat * TAU / 32.0) - 0.035 * tight;
        float r = 0.25 + a * cos(5.0 * t);
        q = vec3(r * cos(2.0 * t), r * sin(2.0 * t), a * 0.9 * sin(5.0 * t));
    } else if (kind < 2.5) {
        float a = 0.11 - 0.03 * tight;
        float r = 0.30 + a * cos(9.0 * t + Beat * TAU / 16.0);
        q = vec3(r * cos(t), r * sin(t), a * sin(9.0 * t + Beat * TAU / 16.0));
    } else {
        float drift = Beat * TAU / 64.0;
        q = vec3(0.58 * sin(t * 2.0 + drift), 0.30 * sin(t * 3.0) * (1.0 - 0.25 * tight),
                 0.22 * cos(t * 5.0 + drift * 2.0));
    }
    q *= mix(0.8, 1.2, ParamA);
    float yaw = 0.55 * sin(Beat * TAU / 48.0) + tight * 0.7;
    float pitch = 0.45 * sin(Beat * TAU / 64.0 + 1.0) + 0.35;
    float roll = Beat * TAU / 128.0 + tight * tight * 1.6;
    if (kind > 2.5) {
        yaw *= 0.6;
        pitch *= 0.5;
        roll = 0.12 * sin(Beat * TAU / 64.0);
    }
    q.xy = mat2(cos(roll), sin(roll), -sin(roll), cos(roll)) * q.xy;
    q.xz = mat2(cos(yaw), sin(yaw), -sin(yaw), cos(yaw)) * q.xz;
    q.yz = mat2(cos(pitch), sin(pitch), -sin(pitch), cos(pitch)) * q.yz;
    float near = 1.0 / (1.0 - 0.45 * q.z);
    return vec3(q.xy * near, q.z);
}

vec4 texel(float i) { return IMG_NORM_PIXEL(path, vec2((i + 0.5) / 177.0, 0.5)); }

float stroke(float d, float width, float aa) { return 1.0 - smoothstep(width - aa, width + aa, abs(d)); }

void main() {
    if (PASSINDEX == 0) {
        float i = floor(gl_FragCoord.x);
        if (i <= POINTS) {
            gl_FragColor = vec4(curve(i / POINTS), 1.0);
        } else {
            float first = (i - POINTS - 1.0) * float(RUN);
            vec2 low = vec2(1e3);
            vec2 high = vec2(-1e3);
            for (int j = 0; j <= RUN; j++) {
                vec2 q = curve((first + float(j)) / POINTS).xy;
                low = min(low, q);
                high = max(high, q);
            }
            gl_FragColor = vec4((low + high) * 0.5, length(high - low) * 0.5, 1.0);
        }
        return;
    }

    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float tube = mix(0.026, 0.062, ParamB) * (0.85 + 0.45 * Bass);
    float reach = tube * 2.45;

    float nearest = 10.0;
    float z = -10.0;
    float d = 10.0;
    float along = 0.0;
    // one run is one piece of hose under this pixel: inside it the closest point wins, between runs the front one
    float run_d = 10.0;
    float run_z = 0.0;
    float run_at = 0.0;
    for (int g = 0; g < GROUPS; g++) {
        float n = float(g);
        vec4 bound = texel(POINTS + 1.0 + n);
        if (length(p - bound.xy) > bound.z + reach) {
            // a far group ends the run
            if (run_d < tube && run_z > z) {
                z = run_z;
                d = run_d;
                along = run_at / POINTS;
            }
            run_d = 10.0;
            continue;
        }
        float first = n * float(RUN);
        vec3 a = texel(first).xyz;
        for (int j = 1; j <= RUN; j++) {
            vec3 b = texel(first + float(j)).xyz;
            vec2 ab = b.xy - a.xy;
            float h = clamp(dot(p - a.xy, ab) / max(dot(ab, ab), 1e-7), 0.0, 1.0);
            float depth = mix(a.z, b.z, h);
            // thickness grows toward the viewer
            float local = length(p - a.xy - ab * h) / (1.0 + 0.9 * depth);
            nearest = min(nearest, local);
            float at = first + float(j - 1) + h;
            a = b;
            if (run_d < tube && (local >= tube || at - run_at > 8.0)) {
                if (run_z > z) {
                    z = run_z;
                    d = run_d;
                    along = run_at / POINTS;
                }
                run_d = 10.0;
            }
            if (local < tube && local < run_d) {
                run_d = local;
                run_z = depth;
                run_at = at;
            }
        }
    }
    if (run_d < tube && run_z > z) {
        z = run_z;
        d = run_d;
        along = run_at / POINTS;
    }

    float width = max(0.0010, 0.65 * px);
    float aa = px;
    vec3 light = vec3(0.0);
    float pulse_at = fract(along * 2.0 - Beat * 0.5) - 0.5;
    float pulse = exp(-pulse_at * pulse_at / 0.004) * Kick;

    if (z > -10.0) {
        float shade = 0.18 + 0.82 * smoothstep(-0.22, 0.24, z);
        float q = d / tube;
        float rim = stroke(d - tube * 0.91, width, aa);
        float mid = stroke(d - tube * 0.58, width * 0.8, aa);
        float core = stroke(d - tube * 0.22, width * 0.8, aa);
        light.r += rim * shade * (0.80 + 0.25 * pulse);
        light.g += mid * shade * (0.34 + 0.45 * Snare);
        light.r += core * shade * (0.10 + 0.55 * Snare);
        light.b += core * Snare * 0.2 * shade;
        float fill = (1.0 - q * q) * pulse;
        light.r += fill * 0.28 * shade;
        light.b += (rim + mid + core) * pulse * shade * 0.45;
        float tick = stroke((fract(along * 56.0) - 0.5) * 0.06, width * 0.8, aa);
        light.b += tick * Hat * shade * 0.55 * step(q, 0.9) * step(0.5, fract(along * 7.0 + floor(Beat) * 0.37));
    } else {
        float halo = stroke(nearest - tube * 1.55, width * 0.7, aa);
        light.g += halo * (0.04 + 0.30 * Energy) * (1.0 - 0.4 * Drop);
        float jump = 1.0 - Drop;
        float echo = stroke(nearest - tube * (1.25 + 1.2 * jump), width, aa)
            + 0.6 * stroke(nearest - tube * (1.6 + 0.9 * jump), width, aa);
        light.r += echo * Drop * 0.85;
        light.b += echo * Drop * 0.45;
        light.r += exp(-max(nearest - tube, 0.0) * 60.0) * (0.03 + 0.16 * pulse + 0.10 * Drop);
    }

    light *= 1.0 - 0.8 * smoothstep(0.84, 1.0, Tension);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
