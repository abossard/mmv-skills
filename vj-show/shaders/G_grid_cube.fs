/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Grid: a volume of light points in a thin frame, turning slowly, with a scan plane that runs through it. Variant: 0 cube, 1 wide slab, 2 tower, 3 sphere. ParamA size on screen, ParamB number of points. Beat: the volume turns, the plane steps one layer and changes its axis every 8 beats. Kick: the points on the plane swell. Snare: the frame lights. Hat: single points flash white. Bass: the points grow. Energy: the trail of the plane and the point size. Tension: the volume fills from the bottom and the layers pull apart. Drop: all points light dimly, far ones darker, then go out from the outside in.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["Generator", "grid"],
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
// An orthographic camera: each horizontal layer of points is found with one ray-plane hit, so the cost per
// pixel is one step per layer and not one per point.

#define TAU 6.2831853
#define LAYERS 13

float hash(vec3 p) { return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453); }

float segment(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a, ba = b - a;
    return length(pa - ba * clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0));
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float variant = floor(Variant + 0.5);

    float many = floor(mix(3.0, 5.0, ParamB) + 0.5);            // points from the centre to a face
    vec3 count = vec3(many);                                    // half counts in x, y, z
    if (variant > 0.5 && variant < 1.5) count = vec3(many + 2.0, 1.0, many + 2.0);
    else if (variant > 1.5 && variant < 2.5) count = vec3(2.0, many + 1.0, 2.0);
    float tallest = variant > 0.5 && variant < 1.5 ? many * 0.95 : max(count.y, many);
    float lift = smoothstep(0.0, 1.0, Tension);
    float unit = mix(0.20, 0.28, ParamA) * (variant > 1.5 && variant < 2.5 ? 1.18 : 1.0) / tallest / (1.0 + 0.22 * lift);

    vec3 gap = vec3(unit, unit * (1.0 + 0.55 * lift), unit);
    float bar = Beat / 8.0;
    // a quarter turn every 16 beats, over two beats; in between it sways and never faces the viewer flat
    float yaw = 0.70 + TAU / 4.0 * (floor(bar / 2.0) + smoothstep(0.0, 1.0, min(fract(bar / 2.0) * 8.0, 1.0)))
        + 0.26 * sin(Beat * TAU / 48.0);
    float pitch = variant > 1.5 && variant < 2.5 ? 0.34 : 0.52;
    float cy = cos(yaw), sy = sin(yaw), cp = cos(pitch), sp = sin(pitch);
    // world -> screen: x right, y up, seen from a little above
    vec3 right = vec3(cy, 0.0, -sy);
    vec3 over = vec3(sy * sp, cp, cy * sp);
    vec3 forward = vec3(sy * cp, -sp, cy * cp);

    float axis = mod(floor(bar), 3.0);
    float half_axis = axis < 0.5 ? count.x : axis < 1.5 ? count.y : count.z;
    float steps = floor(Beat) + smoothstep(0.0, 0.5, fract(Beat));
    float travel = mod(steps, 4.0 * half_axis);
    float plane = travel < 2.0 * half_axis ? travel - half_axis : 3.0 * half_axis - travel;

    float dot_size = max(0.0045 * (1.0 + 0.9 * Bass) * (1.0 + 0.35 * Energy * Energy), 0.9 * px);
    vec3 light = vec3(0.0);

    for (int j = 0; j < LAYERS; j++) {
        float level = float(j) - count.y;
        if (level > count.y) break;
        float height = level * gap.y;
        // the ray through this pixel, origin = right * p.x + over * p.y
        vec3 origin = right * p.x + over * p.y;
        vec3 hit = origin + forward * ((height - origin.y) / forward.y);
        vec2 cell = floor(hit.xz / gap.xz + 0.5);
        if (abs(cell.x) > count.x || abs(cell.y) > count.z) continue;
        vec3 node = vec3(cell.x, level, cell.y);
        float shell = length(node / max(count, vec3(1.0)));
        if (variant > 2.5 && (length(node) > many + 0.25 || length(node) < many - 0.9)) continue;

        vec3 world = node * gap;
        vec2 screen = vec2(dot(world, right), dot(world, over));
        float d = length(p - screen);
        float depth = clamp(0.62 - dot(world, forward) / (unit * many * 2.6), 0.18, 1.0);

        float along = axis < 0.5 ? node.x : axis < 1.5 ? node.y : node.z;
        float behind = travel < 2.0 * half_axis ? plane - along : along - plane;
        float on = exp(-abs(along - plane) * 3.0) + step(0.0, behind) * exp(-behind * (1.7 - 1.3 * Energy)) * 0.35;
        float burst = smoothstep(0.0, 0.12, Drop * 1.15 - min(shell, 1.0) * 0.9);
        float flash = step(0.90, hash(node + floor(Beat * 4.0) * 1.7)) * Hat;

        // tension fills the volume from the bottom, layer by layer
        float filled = smoothstep(0.0, 0.15, lift * 1.15 - (node.y + count.y) / (2.0 * count.y + 1.0));
        // capped under the spacing: the points never join to a solid face
        float size = min(dot_size * (1.0 + on * (0.45 + 1.1 * Kick) + flash * 0.25) * (0.65 + 0.45 * depth), 0.25 * unit)
            * (1.0 - 0.1 * Drop);
        float core = 1.0 - smoothstep(size - px * 0.8, size + px * 0.8, d);
        float halo = exp(-d / (size * 2.2)) * 0.30 * (on * (1.0 - 0.7 * Drop) + flash);
        float main_light = (core * (0.24 + 0.80 * on + 0.55 * burst * depth + 0.42 * filled) + halo) * depth;
        vec3 add = vec3(main_light, core * burst * step(0.55, shell) * 0.25 * depth,
            core * (flash * 0.9 + exp(-abs(along - plane) * 4.0) * Kick * 0.75 * (1.0 - Drop)) * depth);
        // at a drop the layers do not add up, so each point stays a point
        light = mix(light + add, max(light, add), smoothstep(0.0, 0.3, Drop));
    }

    // the frame: twelve thin edges around the volume
    vec3 box = (count + 0.55) * gap;
    float edge = 1e3, far_edge = 1e3;
    for (int e = 0; e < 12; e++) {
        float k = float(e);
        float run = floor(k / 4.0);
        float u = mod(k, 2.0) * 2.0 - 1.0;
        float v = mod(floor(k / 2.0), 2.0) * 2.0 - 1.0;
        vec3 a, b;
        if (run < 0.5) { a = vec3(-1.0, u, v); b = vec3(1.0, u, v); }
        else if (run < 1.5) { a = vec3(u, -1.0, v); b = vec3(u, 1.0, v); }
        else { a = vec3(u, v, -1.0); b = vec3(u, v, 1.0); }
        vec3 wa = a * box, wb = b * box;
        float d = segment(p, vec2(dot(wa, right), dot(wa, over)), vec2(dot(wb, right), dot(wb, over)));
        if (dot(wa + wb, forward) > 0.0) far_edge = min(far_edge, d);
        else edge = min(edge, d);
    }
    float line = max(0.0008, 0.55 * px);
    float near_line = 1.0 - smoothstep(line - px * 0.6, line + px * 0.6, edge);
    float back_line = 1.0 - smoothstep(line - px * 0.6, line + px * 0.6, far_edge);
    float hold = variant > 2.5 ? 0.0 : 1.0;
    light.g += hold * (near_line * (0.22 + 0.75 * Snare) + back_line * (0.08 + 0.35 * Snare)
        + exp(-edge * 60.0) * Snare * 0.22);
    if (variant > 2.5) {
        float ring = abs(length(p) - (many + 1.4) * unit);
        light.g += (1.0 - smoothstep(line - px * 0.6, line + px * 0.6, ring)) * (0.15 + 0.8 * Snare)
            + exp(-ring * 60.0) * Snare * 0.22;
    }

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
