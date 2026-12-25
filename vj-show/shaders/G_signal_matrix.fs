/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Signal: the waveform as a huge silhouette of fixed dots that the screen edges cut off; the sound moves through the dots, the dots never move. Variant: 0 mirrored waveform, 1 the crown of one giant disc that rises from under the screen, 2 the waveform bent round one giant ring that the screen cuts on three sides, 3 two facing waves with a slot between. ParamA dot size, ParamB silhouette height. Beat: the sound travels away from the right (in 1 and 2, along the arc). Kick: tall swells. Snare: accent slices. Hat: single dots glint. Bass: body thickness. Energy: inner fill. Tension: the outline breaks into spikes, near dark before the drop. Drop: the silhouette swells and empties to a white-dotted outline. Wave: the silhouette is the live waveform. Spectrum: its thickness.",
  "CATEGORIES": ["signal"],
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
    {"NAME": "Variant", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 3},
    {"NAME": "inputWave", "TYPE": "audio"},
    {"NAME": "inputFFT", "TYPE": "audioFFT"}
  ],
  "PASSES": [
    {"TARGET": "ear", "WIDTH": "128", "HEIGHT": "1", "PERSISTENT": true, "FLOAT": true},
    {"TARGET": "memory", "WIDTH": "128", "HEIGHT": "1", "PERSISTENT": true, "FLOAT": true},
    {}
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.
// memory holds one texel per eighth beat: r kick, g snare, b bass, a the step it belongs to.

#define SLOTS 128.0
#define RATE 8.0

// The ear: what the sound looks like now, 128 texels. r is the waveform -1..1, locked to its last shape and
// eased, so that a tone stands still. g is the spectrum 0..1, 44 Hz to 5 kHz on a log scale. Each is gained to its
// own recent peak, which b and a keep. Without a sound source all of it stays 0.
#define EARS 128.0

float raw_wave(float t) { return IMG_NORM_PIXEL(inputWave, vec2(t, 0.5)).r; }

// the waveform from `at`, without its finest ripples
float soft_wave(float at) {
    float sum = 0.0;
    for (int i = -4; i <= 4; i++) sum += (5.0 - abs(float(i))) * raw_wave(at + float(i) * 0.007);
    return sum / 25.0;
}

float raw_tone(float u) {
    return IMG_NORM_PIXEL(inputFFT, vec2(0.002 * pow(125.0, clamp(u, 0.0, 1.0)), 0.5)).r * (0.6 + 3.0 * u * u);
}

vec4 listen(float u) {
    float mean = 0.0;
    for (int i = 0; i < 32; i++) mean += raw_wave((float(i) + 0.5) / 32.0);
    mean /= 32.0;
    float peak = 0.0, top = 0.0;
    for (int i = 0; i < 20; i++) {
        peak = max(peak, abs(soft_wave(0.03 + 0.94 * float(i) / 19.0) - mean));
        top = max(top, raw_tone((float(i) + 0.5) / 20.0));
    }
    // the window starts where it looks most like the shape so far, so that a tone stands still
    float start = 0.0, best = -1000.0;
    for (int i = 0; i < 24; i++) {
        float from = float(i) * 0.016;
        float match = 0.0;
        for (int k = 0; k < 10; k++) {
            float w = (float(k) + 0.5) / 10.0;
            match += (raw_wave(from + 0.03 + w * 0.55) - mean) * IMG_NORM_PIXEL(ear, vec2(w, 0.5)).r;
        }
        if (match > best) {
            best = match;
            start = from;
        }
    }
    float shape = soft_wave(start + 0.03 + u * 0.55) - mean;
    float tone = 0.25 * raw_tone(u - 0.012) + 0.5 * raw_tone(u) + 0.25 * raw_tone(u + 0.012);

    vec4 old = IMG_NORM_PIXEL(ear, vec2(u, 0.5));
    float dt = clamp(TIMEDELTA, 0.008, 0.1);
    float loud = max(max(top, 0.08), old.b * exp(-dt / 4.0));
    float gain = max(max(peak, 0.02), old.a * exp(-dt / 4.0));
    float level = sqrt(clamp(tone / loud, 0.0, 1.0));
    return vec4(mix(old.r, clamp(0.8 * shape / gain, -1.0, 1.0), 1.0 - exp(-dt / 0.06)),
                mix(old.g, level, 1.0 - exp(-dt / (level > old.g ? 0.07 : 0.25))), loud, gain);
}

// the ear at u 0..1, even between its texels: x waveform, y spectrum
vec2 hear(float u) {
    float x = clamp(u, 0.0, 1.0) * (EARS - 1.0);
    float i = floor(x);
    return mix(IMG_NORM_PIXEL(ear, vec2((i + 0.5) / EARS, 0.5)), IMG_NORM_PIXEL(ear, vec2((i + 1.5) / EARS, 0.5)),
               x - i).rg;
}

// a closed ring of `folds` mirrored copies: turn 0..1 -> u, without a seam
float folded(float turn, float folds) { return abs(fract(turn * folds) * 2.0 - 1.0); }

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

vec4 slot(float s) { return IMG_NORM_PIXEL(memory, vec2((mod(s, SLOTS) + 0.5) / SLOTS, 0.5)); }

vec3 heard(float k) {
    float s = floor(Beat * RATE) - k;
    vec4 h = slot(s);
    vec3 sound = h.rgb * step(abs(h.a - mod(s, 512.0)), 0.5);
    if (k < 0.5) sound = max(sound, vec3(Kick, Snare, Bass));
    return sound;
}

// the sound `age` steps ago, sliding smoothly so the dots change evenly
vec3 sliding(float age) {
    float k = age - fract(Beat * RATE);
    if (k < 0.0) return heard(0.0);
    float i = floor(k);
    return mix(heard(i), heard(i + 1.0), k - i);
}

void main() {
    if (PASSINDEX == 0) {
        gl_FragColor = listen(gl_FragCoord.x / EARS);
        return;
    }
    if (PASSINDEX == 1) {
        float now = floor(Beat * RATE);
        float i = floor(gl_FragCoord.x);
        vec4 old = slot(i);
        if (abs(i - mod(now, SLOTS)) < 0.5) {
            float id = mod(now, 512.0);
            vec4 fresh = vec4(Kick, Snare, Bass, id);
            if (abs(old.a - id) < 0.5) fresh.rgb = max(old.rgb, fresh.rgb);
            gl_FragColor = fresh;
        } else {
            gl_FragColor = old;
        }
        return;
    }

    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float kind = floor(Variant + 0.5);
    float pitch = 1.0 / 44.0;
    vec2 cell = floor(p / pitch);
    vec2 c = (cell + 0.5) * pitch;                      // the dot this pixel belongs to
    float tall = mix(0.65, 1.25, ParamB);
    float columns = (0.5 * aspect - c.x) / pitch;       // 0 at the right edge
    float seed = hash(vec2(cell.x, 3.0));

    float age = columns;
    // variants 1 and 2 bend the sound along a circle that is far larger than what the screen shows
    vec2 hub = kind < 1.5 ? vec2(0.16 * aspect, -1.13) : vec2(-0.5 * aspect + 0.16, -0.03);
    float R = kind < 1.5 ? 1.04 : 0.47;
    vec2 from_hub = c - hub;
    if (kind > 0.5 && kind < 1.5) age = (1.1 - atan(from_hub.x, from_hub.y)) * R / pitch * 0.9;
    else if (kind > 1.5 && kind < 2.5) age = abs(atan(from_hub.y, from_hub.x)) * R / pitch * 1.6;    // mirrored
    vec3 sound = sliding(max(age, 0.0));
    float kick = sound.r;
    float level = kick * 0.30 + sound.g * 0.14 + sound.b * 0.06 + Bass * 0.07;
    float carrier = 0.62 + 0.38 * sin(age * 1.9) * sin(age * 0.53 + 1.0);
    float spikes = Tension * (hash(vec2(cell.x, floor(Beat * 4.0))) - 0.35) * 0.20;

    // the silhouette is the live waveform, thickened by the spectrum
    float u = kind < 0.5 ? c.x / aspect + 0.5 : folded(age / 110.0, 1.0);
    vec2 now = hear(u);
    float wave = abs(now.x) * tall;
    float lean = now.x * tall;
    level = level * 0.7 + now.y * 0.07;

    // `inside` is the depth below the outline, negative outside
    float inside;
    float drift = sin(age * 0.085 + Beat * 0.19635);
    if (kind < 0.5) {
        float half_height = (0.014 + level * carrier * 1.05 + spikes) * tall + 0.16 * Drop;
        inside = half_height + 0.12 * wave - abs(c.y - 0.06 * drift - 0.17 * lean);
    } else if (kind < 1.5) {
        float outline = R + (level * carrier * 1.1 + 0.02 * drift + spikes) * tall + 0.10 * Drop + 0.06 * wave + 0.13 * lean;
        inside = outline - length(from_hub);
    } else if (kind < 2.5) {
        float d = length(from_hub) - 0.10 * lean;
        float grow = (level * carrier * 0.90 + spikes) * tall;
        inside = min(R + grow + 0.08 * Drop + 0.10 * wave - d, d - (R - 0.07 - grow * 0.5 - 0.04 * sound.b - 0.04 * wave));
    } else {
        float reach = (0.05 + level * carrier * 0.85 + 0.035 * drift + spikes) * tall + 0.10 * Drop + 0.06 * wave + 0.13 * lean * sign(c.y);
        inside = reach - (0.5 - abs(c.y));
    }

    float lit = smoothstep(-0.5 * pitch, 0.5 * pitch, inside);    // dots fade, so the outline does not flicker
    float rim = pitch * (1.6 + 0.7 * step(0.1, Drop));
    float edge = lit * (1.0 - smoothstep(rim - 0.5 * pitch, rim + 0.5 * pitch, inside));
    float core = lit * (1.0 - edge);
    float radius = pitch * mix(0.22, 0.40, ParamA) * (1.0 - 0.35 * Tension) * (1.0 + 0.12 * Drop + 0.30 * Kick * edge);
    float d = length(p - c);
    float dot_shape = 1.0 - smoothstep(radius - px, radius + px, d);
    float small_dot = 1.0 - smoothstep(radius * 0.45 - px, radius * 0.45 + px, d);

    float accent = max(step(0.45, sound.g) * max(edge, step(mod(cell.x, 3.0), 0.5)), step(0.5, Snare) * edge);
    float hollow = smoothstep(0.02, 0.2, Drop);             // at a drop only the outline stays
    float body = dot_shape * (edge * 0.90 + core * (0.14 + 0.34 * Energy) * (1.0 - hollow));
    vec3 light = vec3(body * (1.0 - accent), body * accent, 0.0);
    light.b += dot_shape * edge * (step(0.55, kick) * 0.75 + Drop * 0.8);
    // the silent grid stays as faint pin points, the still anchor
    light.r += small_dot * (1.0 - lit) * step(mod(cell.x, 4.0), 0.5) * step(mod(cell.y, 4.0), 0.5) * 0.22;

    float glint = step(0.945, hash(cell + 19.0 * floor(Beat * 4.0))) * Hat;
    float near = step(-0.16, inside);
    light.b += dot_shape * glint * near * 1.2;

    light *= 1.0 - 0.8 * smoothstep(0.84, 1.0, Tension);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
