/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Terrain: a mountain cut into stacked contour layers, seen from above at a slant, turning very slowly. One lit level climbs it. Variant: 0 island, 1 twin peaks, 2 crater, 3 long ridge. ParamA map size, ParamB number of levels. Beat: the lit level climbs one step per beat. Kick: the lit level. Snare: all contour lines. Hat: survey points on the lines. Bass: the layers spread apart. Energy: line width and the trail under the lit level. Tension: the mountain stretches upward and fills from the ground. Drop: every level lights, then they leave from the ground up.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["Generator", "terrain"],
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
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.
// Levels are drawn from the top down: the first plateau that contains the pixel hides the ones below.

#define LEVELS 18

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), f.x), f.y);
}

// height 0..1 over the map; q is in map units, the map has radius 1
float height_at(vec2 q, float variant) {
    float base;
    if (variant < 0.5) base = 1.0 - length(q * vec2(0.95, 1.05));
    else if (variant < 1.5) {
        vec2 a = q - vec2(-0.45, 0.08), b = q - vec2(0.48, -0.10);
        base = max(0.95 - length(a) * 1.75, 0.80 - length(b) * 1.70);
        base = max(base, 0.28 - 0.3 * length(q));
    } else if (variant < 2.5) {
        float r = length(q);
        base = 0.85 - abs(r - 0.52) * 2.1;
    } else base = 0.90 - length(vec2(q.x * 0.78, q.y * 2.1 - 0.35 * sin(q.x * 3.0)));
    float rough = noise(q * 3.1 + 7.0) * 0.55 + noise(q * 6.7) * 0.30 + noise(q * 13.0 + 3.0) * 0.10;
    return base + (rough - 0.48) * 0.55 * smoothstep(-0.25, 0.25, base);
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float variant = floor(Variant + 0.5);

    float size = mix(0.46, 0.66, ParamA);                       // map radius on screen
    float count = floor(mix(9.0, 18.0, ParamB) + 0.5);
    float squash = 0.52;                                        // the slant
    float rise = (0.30 + 0.10 * Bass + 0.14 * smoothstep(0.0, 1.0, Tension)) / count;
    float angle = 0.55 * sin(Beat * 0.0490874);                 // one swing in 128 beats
    mat2 turn = mat2(cos(angle), sin(angle), -sin(angle), cos(angle));

    float ease = smoothstep(0.0, 0.3, fract(Beat));             // the step falls on the beat
    float cursor = mod(floor(Beat), count + 2.0);
    float before = mod(floor(Beat) - 1.0, count + 2.0);
    float line = max(0.0010, 0.6 * px) * (1.0 + 0.9 * Energy * Energy);

    vec3 light = vec3(0.0);
    float low = -0.19;
    float hidden = 0.0;                                         // how much the levels in front cover

    if (abs(p.x) < size * 1.35) {
        for (int k = 0; k < LEVELS; k++) {
            float level = float(LEVELS - 1 - k);                // top first
            if (level > count - 1.0) continue;
            float cut = (level + 0.35) / (count + 0.6);
            vec2 flat_point = vec2(p.x, (p.y - low - level * rise) / squash) / size;
            if (dot(flat_point, flat_point) > 2.2) continue;
            vec2 q = turn * flat_point;
            float h = height_at(q, variant);
            if (h < cut - 0.12) continue;

            float e = 0.012;
            vec2 slope = vec2(height_at(q + vec2(e, 0.0), variant), height_at(q + vec2(0.0, e), variant)) - h;
            float per_unit = max(length(slope) / e, 0.25);
            // distance to the contour in screen units, with the slant taken into account
            float dist = (h - cut) / per_unit * size * mix(squash, 1.0, 0.35);
            float edge = 1.0 - smoothstep(line - px * 0.6, line + px * 0.6, abs(dist));

            float share = level / max(count - 1.0, 1.0);
            float tail = 2.4 - 1.8 * Energy;
            float lit = mix(before >= level ? exp((level - before) * tail) : 0.0,
                            cursor >= level ? exp((level - cursor) * tail) : 0.0, ease);
            float filled = smoothstep(0.0, 0.10, Tension * 1.1 - share);
            float burst = smoothstep(0.0, 0.10, Drop * 1.1 - (1.0 - share));
            float here = smoothstep(-px, px, dist);             // this plateau covers the pixel

            if (here > 0.0 || edge > 0.0) {
                float near_edge = exp(-max(dist, 0.0) / 0.020);
                float body = near_edge * (lit * (0.22 + 0.60 * Kick) + burst * 0.34 + filled * 0.10);
                float outline = edge * (0.34 + 0.20 * share + 0.75 * lit + 0.30 * filled + 0.45 * burst);
                float flash = edge * Snare;
                float cover = max(here, edge);
                body *= here;
                vec3 layer = vec3((body + outline) * (1.0 - 0.9 * flash), flash * 0.95 + body * filled * 0.25,
                                  edge * lit * (0.15 + 0.6 * Kick));
                vec2 cell = floor(q * 16.0);
                vec2 spot = fract(q * 16.0) - 0.5;
                float chosen = step(0.80, hash(cell + floor(Beat * 4.0) * 3.1 + level));
                layer.b += chosen * Hat * exp(-dot(spot, spot) * 22.0) * exp(-abs(dist) / 0.004);
                light += (1.0 - hidden) * layer;                // front to back
                hidden += (1.0 - hidden) * cover;
                if (hidden > 0.99) break;
            }
        }
    }

    // the still survey ring around the map
    vec2 ground = vec2(p.x, (p.y - low) / squash) / size;
    float ring = abs(length(ground) - 1.22) * size * 0.75;
    float ticks = step(0.5, fract(atan(ground.y, ground.x) * 15.2789));
    float free = 1.0 - hidden;
    light.g += free * (1.0 - smoothstep(line * 0.6 - px * 0.6, line * 0.6 + px * 0.6, ring)) * (0.10 + 0.22 * ticks);

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
