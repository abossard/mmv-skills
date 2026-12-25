/*{
	"DESCRIPTION": "FFT Canyon: a flight through a canyon whose two mirrored walls are the spectrum history. Sub and kick roll down the floor as dunes, bass builds the wall faces, mids and highs form the skyline. New terrain grows in at the horizon and reaches the camera 12 Fly units later. The scroll is integrated from Fly, so it has inertia and never pops.",
	"CREDIT": "mmv-skills vj-toolbox",
	"ISFVSN": "2.0",
	"CATEGORIES": ["Generator", "Audio Visualizer"],
	"INPUTS": [
		{"NAME": "fftImage", "LABEL": "FFT", "TYPE": "audioFFT"},
		{"NAME": "tick", "LABEL": "Tick", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "fly", "LABEL": "Fly", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 4096.0},
		{"NAME": "camHeight", "LABEL": "Cam Height", "TYPE": "float", "DEFAULT": 0.3, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "lift", "LABEL": "Lift", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "gain", "LABEL": "Gain", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0.05, "MAX": 4.0},
		{"NAME": "sub", "LABEL": "Sub", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "kick", "LABEL": "Kick", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "state", "LABEL": "State", "TYPE": "float", "DEFAULT": 3.0, "MIN": 0.0, "MAX": 4.0},
		{"NAME": "fog", "LABEL": "Fog", "TYPE": "float", "DEFAULT": 0.4, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "colorA", "LABEL": "Color A", "TYPE": "color", "DEFAULT": [1.0, 0.08, 0.05, 1.0]},
		{"NAME": "colorB", "LABEL": "Color B", "TYPE": "color", "DEFAULT": [1.0, 1.0, 1.0, 1.0]},
		{"NAME": "age", "LABEL": "Age", "TYPE": "float", "DEFAULT": 10.0, "MIN": 0.0, "MAX": 10.0}
	],
	"PASSES": [
		{"TARGET": "spec", "PERSISTENT": true, "FLOAT": true, "WIDTH": "128", "HEIGHT": "108"},
		{"TARGET": "mid", "FLOAT": true, "WIDTH": "$WIDTH/2", "HEIGHT": "$HEIGHT/2"},
		{}
	]
}*/

// spec buffer: 128 frequency bins (30 Hz .. 16 kHz, log) x 104 history rows, plus one state row.
//   row 0      live: r = height (quick rise, slow fall), g = slow average magnitude of the bin (auto level)
//   row 1..103 history, one row further for every row of flight
//   row 106    state texels: 0 = (row fraction, rows per frame, last Fly phase, marker)
//                            1 = (frames since init, bend phase 1 coarse, fine, 1)
//                            2 = (buildup, drop, breakdown, intro) followers of State, about 1.2 s
//                            3 = (tick rate, Fly moving, jump rejected last frame, 1)
//                            4 = (bend phase 2 coarse, fine, 0, 1)
// All state values stay in 0..1 or are small integers, and the phases are split in coarse + fine,
// so a 16 bit float target is enough.
const float NB = 128.0;
const float ROWS = 104.0;
const float TEXH = 108.0;
const float CTLV = 106.5 / 108.0;
const float MARK = 0.625;
const float AHEAD = 96.0;       // rows between the camera and the newest row
const float KROWS = 8.0;        // rows per Fly unit: 96 rows = 12 Fly units (3 bars when Fly counts beats)
const float DZ = 0.2;           // world length of one row
const float XW = 2.2;           // world half width at the top frequency
const float HW = 1.9;           // wall height at full level
const float HF = 0.28;          // floor dune height at full level
const float BASE = 0.35;        // share of the wall that stands without sound
const float PI = 3.14159265;

vec4 ctlAt(float i) { return IMG_NORM_PIXEL(spec, vec2((i + 0.5) / NB, CTLV)); }
float sat(float x) { return clamp(x, 0.0, 1.0); }

// ---- terrain ----
float gPos;        // row fraction of the scroll, 0..1
float gWide;       // half width (breakdown opens the canyon)
float gWall;       // wall height factor (intro low, buildup and drop full)
float gS;          // level at the last lookup
float gPh1, gPh2;  // bend phases at the camera

const float BEND1 = 96.0, BEND2 = 39.5;      // rows per bend period
// centre line of the canyon: fixed in the terrain, so the bends come towards the camera with the rows
float path(float z) {
	return 0.9 * sin(2.0 * PI * (gPh1 + z / (BEND1 * DZ))) + 0.35 * sin(2.0 * PI * (gPh2 + z / (BEND2 * DZ)));
}
float unsplit(vec2 p) { return p.x + p.y / 256.0; }
vec2 split(float p) { p = fract(p); float c = floor(p * 256.0); return vec2(c / 256.0, p * 256.0 - c); }

float specRow(float tu, float j) { return IMG_NORM_PIXEL(spec, vec2(tu, (clamp(j, 0.0, ROWS - 1.0) + 0.5) / TEXH)).r; }
// height at a world position. Cubic B-spline across the rows (2 linear taps): bilinear rows would crease the
// surface every row, which reads as a bar chart in the skyline and in the shading
float terrain(vec2 xz) {
	float ax = abs(xz.x - path(xz.y));
	float u = sat(ax / gWide);
	float tu = (u * (NB - 1.0) + 0.5) / NB;
	float j = AHEAD - gPos - xz.y / DZ;
	float i = floor(j), f = j - i, f2 = f * f, f3 = f2 * f;
	float w0 = (1.0 - f) * (1.0 - f) * (1.0 - f) / 6.0, w1 = (3.0 * f3 - 6.0 * f2 + 4.0) / 6.0, w3 = f3 / 6.0;
	float g0 = w0 + w1, g1 = 1.0 - g0;
	float s = g0 * specRow(tu, i - 1.0 + w1 / g0) + g1 * specRow(tu, i + 1.0 + w3 / g1);
	s *= smoothstep(0.0, 12.0, j);                 // new terrain grows in at the far end
	gS = s;
	float w = smoothstep(0.16, 0.55, u);
	float outer = max(ax - gWide, 0.0);
	return HW * gWall * w * (BASE + s) + HF * (1.0 - w) * s - 0.8 * outer * outer / (outer + 0.3);
}

// optical depth of a fog layer with density d0 at y = 0 falling off as exp(-b y)
float layer(float d0, float b, float roy, float rdy, float t) {
	float k = b * rdy * t;
	float f = abs(k) < 0.001 ? 1.0 - 0.5 * k : (1.0 - exp(-clamp(k, -30.0, 30.0))) / k;
	return d0 * exp(-b * roy) * t * f;
}

void main() {
	vec2 uv = isf_FragNormCoord;
	vec4 c0 = ctlAt(0.0), c1 = ctlAt(1.0), c2 = ctlAt(2.0), c3 = ctlAt(3.0), c4 = ctlAt(4.0);
	bool fresh = !(abs(c0.a - MARK) < 0.01);          // leftover memory or NaN: start clean
	if (fresh) { c0 = vec4(0.0); c1 = vec4(0.0); c2 = vec4(0.0); c3 = vec4(0.0); c4 = vec4(0.0); }

	// ---- pass 0: scroll and state ----
	if (PASSINDEX == 0) {
		float xi = floor(uv.x * NB), yi = floor(uv.y * TEXH);
		float dt = 1.0 / 60.0;        // followers count frames: no clock uniform, so Magic adds no Speed param
		// rows asked for this frame: Fly distance (wrap safe, any modulus), or the Tick rate while Fly stands still
		float ph = fract(fly * KROWS / 4.0);
		float d = ph - c0.z; d -= floor(d + 0.5); d *= 4.0;
		bool jump = abs(d - c0.y) > 0.75 && c3.z < 0.5 && c1.x > 1.5;     // Fly wrapped or was reset: skip one frame
		if (jump || fresh) d = c0.y;
		float tickRate = mix(c3.x, tick > 0.5 ? 1.0 : 0.0, 0.03);
		float moving = mix(c3.y, abs(d) > 0.00001 ? 1.0 : 0.0, 0.05);
		float want = clamp(mix(tickRate, d, smoothstep(0.1, 0.5, moving)), 0.0, 3.5);
		float vel = mix(c0.y, want, 0.1);                                 // inertia: speed changes glide in
		float pos = c0.x + vel;
		float shift = floor(pos);
		pos -= shift;

		if (yi > ROWS - 0.5) {
			vec4 o = vec4(0.0);
			if (yi > 105.5 && yi < 106.5) {
				float a = 1.0 - exp(-dt / 1.2);
				if (xi < 0.5) o = vec4(pos, vel, ph, MARK);
				else if (xi < 1.5) o = vec4(min(c1.x + 1.0, 1024.0), split(unsplit(c1.yz) + vel / BEND1), 1.0);
				else if (xi < 2.5) o = mix(c2, vec4(abs(state - 2.0) < 0.5 ? 1.0 : 0.0, abs(state - 3.0) < 0.5 ? 1.0 : 0.0, abs(state - 4.0) < 0.5 ? 1.0 : 0.0, state < 1.5 ? 1.0 : 0.0), a);
				else if (xi < 3.5) o = vec4(tickRate, moving, jump ? 1.0 : 0.0, 1.0);
				else if (xi < 4.5) o = vec4(split(unsplit(c4.xy) + vel / BEND2), 0.0, 1.0);
			}
			gl_FragColor = o;
			return;
		}
		if (fresh) { gl_FragColor = vec4(0.0, 0.0, 0.0, 1.0); return; }
		vec4 prev = IMG_NORM_PIXEL(spec, vec2(uv.x, (yi + 0.5) / TEXH));
		if (yi > 0.5) {
			float src = yi - shift;
			gl_FragColor = vec4(IMG_NORM_PIXEL(spec, vec2(uv.x, (max(src, 0.0) + 0.5) / TEXH)).r, 0.0, 0.0, 1.0);
			return;
		}
		// live row: log frequency, 9 tap gaussian over about +-3 bins (thin peaks would read as a picket fence)
		float u = (xi + 0.5) / NB;
		float x = 30.0 * pow(16000.0 / 30.0, u) / 22050.0;              // FFT x is linear up to Nyquist
		float m = 0.0, wsum = 0.0;
		for (int i = -4; i <= 4; i++) {
			float fi = float(i);
			float w = exp(-fi * fi / 6.0);
			m += w * IMG_NORM_PIXEL(fftImage, vec2(x * (1.0 + 0.035 * fi), 0.5)).r;
			wsum += w;
		}
		m = max(m / wsum, 0.0);
		float avg = c1.x < 1.5 ? m : mix(prev.g, m, 1.0 - exp(-dt / 4.0));
		float level = 0.0;
		for (int i = 0; i < 32; i++) level += IMG_NORM_PIXEL(spec, vec2((float(i) * 4.0 + 2.0) / NB, 0.5 / TEXH)).g;
		level = level / 32.0 + 0.00001;
		// each bin against its own slow average (mostly) and the song's loudness: every band shapes its part of the wall,
		// loud masters do not clip; soft knee instead of a clipped top
		float v = 1.0 - exp(-gain * m * (0.8 + 0.4 * u) / (mix(level, prev.g, 0.7) + 0.00001));
		// floor bins follow the kick (dunes); wall bins move slower, so the walls are shaped by notes, not ribbed by every hit
		float slow = smoothstep(0.1, 0.4, u);
		float h = mix(prev.r, v, 1.0 - exp(-dt / (v > prev.r ? mix(0.03, 0.09, slow) : mix(0.16, 0.4, slow))));
		gl_FragColor = vec4(h, avg, 0.0, 1.0);
		return;
	}

	// ---- pass 2: upsample, tone map ----
	if (PASSINDEX == 2) {
		vec3 col = IMG_NORM_PIXEL(mid, uv).rgb;
		float peak = max(col.r, max(col.g, col.b));
		col *= (1.0 - exp(-1.5 * peak)) / max(peak, 0.0001);      // tone map on the peak channel: red stays red
		vec2 q = uv - 0.5;
		col *= 1.0 - 0.35 * dot(q, q);
		col *= smoothstep(0.0, 1.0, age);
		float n = fract(sin(dot(uv * RENDERSIZE, vec2(12.9898, 78.233))) * 43758.5453);
		gl_FragColor = vec4(col + (n - 0.5) / 255.0, 1.0);
		return;
	}

	// ---- pass 1: heightfield march at half resolution ----
	float build = c2.x, drop = c2.y, brk = c2.z, intro = c2.w;
	gPos = c0.x;
	gWide = XW * (1.0 + 0.35 * brk);
	gWall = 0.7 + 0.3 * max(build, drop) - 0.15 * intro;
	vec3 cA = colorA.rgb, cB = colorB.rgb;

	// camera: rides the centre line over the floor dunes, looks into the next bend, banks with it, lifted by the drop follower
	gPh1 = unsplit(c1.yz);
	gPh2 = unsplit(c4.xy);
	float cx = path(0.0), cx1 = path(1.6), cx2 = path(3.2);
	float fl = (terrain(vec2(cx, 0.0)) + terrain(vec2(path(0.7), 0.7)) + terrain(vec2(path(1.4), 1.4)) + terrain(vec2(path(2.1), 2.1))) * 0.25;
	vec3 ro = vec3(cx, fl + 0.22 + camHeight * 1.5 * (1.0 - 0.3 * build) + lift * 2.0, 0.0);
	float pitch = 0.04 + (ro.y - fl) * 0.12;
	float yaw = 0.85 * (cx2 - cx) / 3.2;
	float roll = 0.2 * (cx2 - 2.0 * cx1 + cx);
	vec3 fw = normalize(vec3(yaw, -pitch, 1.0));
	vec3 rt = normalize(cross(vec3(sin(roll), cos(roll), 0.0), fw));
	vec3 up = cross(fw, rt);
	vec2 sc = (uv * 2.0 - 1.0) * vec2(RENDERSIZE.x / RENDERSIZE.y, 1.0);
	vec3 rd = normalize(fw * 1.1 + rt * sc.x + up * sc.y);

	float top = HW * gWall * (BASE + 1.0) + 0.05;
	float tMax = (AHEAD + 4.0) * DZ * 1.3;
	float px = 2.0 / (RENDERSIZE.y * 1.1);              // one pixel of this pass, as a slope
	float t = 0.03, tPrev = 0.0, tNear = 0.03, nearest = 1.0e9;
	bool hit = false, sky = false;
	for (int i = 0; i < 110; i++) {
		vec3 p = ro + rd * t;
		if (p.y > top && rd.y > 0.0) { sky = true; break; }
		float dd = p.y - terrain(p.xz);
		if (dd < 0.0) { hit = true; break; }
		if (dd < nearest * t) { nearest = dd / t; tNear = t; }
		tPrev = t;
		t += clamp(0.22 * dd, 0.008 + 0.008 * t, 0.12 + 0.08 * t);
		if (t > tMax) { sky = true; break; }
	}
	// coverage: a hit, a slope skimmed until the steps ran out, or a ray that passed a crest closer than one pixel
	// (the last one antialiases the skyline of the half resolution pass)
	float cov = 1.0;
	if (hit) {
		float a = tPrev, b = t;
		for (int i = 0; i < 6; i++) {
			float m = 0.5 * (a + b);
			vec3 p = ro + rd * m;
			if (p.y - terrain(p.xz) < 0.0) b = m; else a = m;
		}
		t = 0.5 * (a + b);
	} else if (sky) {
		cov = sat(1.0 - nearest / px);
		t = tNear;
	}

	vec3 L = normalize(vec3(0.0, 0.16, 1.0));           // the glow at the end of the canyon
	float toL = max(dot(rd, L), 0.0);
	float dens = 0.03 + 0.1 * fog + 0.03 * brk;
	float lowFog = 0.04 + 0.5 * sub + 0.15 * brk;
	vec3 fogCol = cA * (0.1 + 0.9 * pow(toL, 6.0)) * (0.55 + 0.45 * drop + 0.2 * sub) + cB * (0.9 * pow(toL, 90.0) + 0.25 * build * pow(toL, 10.0));
	fogCol = mix(fogCol, max(fogCol.r, max(fogCol.g, fogCol.b)) * mix(cA, cB, 0.6), 0.5 * brk);     // breakdown: paler, cooler
	fogCol *= 1.0 - 0.45 * intro;
	vec3 col = fogCol * (1.0 - exp(-layer(dens, 0.55, ro.y, rd.y, 400.0) - layer(lowFog, 4.0, ro.y, rd.y, 400.0)));
	if (cov > 0.0) {
		vec3 p = ro + rd * t;
		float e = 0.015 + 0.01 * t;
		float hc = terrain(p.xz);
		float lvl = gS;
		float hx0 = terrain(p.xz - vec2(e, 0.0)), hx1 = terrain(p.xz + vec2(e, 0.0));
		float hz0 = terrain(p.xz - vec2(0.0, e)), hz1 = terrain(p.xz + vec2(0.0, e));
		vec3 n = normalize(vec3(hx0 - hx1, 2.0 * e, hz0 - hz1));
		float nv = max(dot(n, -rd), 0.0);
		float back = max(dot(n, L), 0.0);
		float gl = pow(max(dot(reflect(rd, n), L), 0.0), 18.0);
		float rim = pow(1.0 - nv, 4.0);
		float ridge = sat((4.0 * hc - hx0 - hx1 - hz0 - hz1) / e * 0.35 - 0.3);       // convex edges catch the light
		float close = 1.0 / (1.0 + 0.1 * t * t);
		vec3 surf = cA * (0.2 * back + 0.9 * gl) * (0.7 + 0.5 * drop);
		surf += cB * 0.5 * gl * gl;
		surf += mix(cA, cB, 0.5 + 0.4 * build) * ridge * (0.18 + 0.4 * build + 0.2 * drop);
		surf += mix(cA, cB, 0.5) * rim * 0.06;
		surf += cA * lvl * lvl * 0.08 * (0.5 + drop);                     // loud strata keep some heat
		surf += cB * kick * (0.05 + 1.2 * ridge + 0.8 * rim + 0.5 * gl) * close;   // kick: light from the camera on the nearest ridges
		float tr = exp(-layer(dens, 0.55, ro.y, rd.y, t) - layer(lowFog, 4.0, ro.y, rd.y, t));
		col = mix(col, surf * tr + fogCol * (1.0 - tr), cov);
	}
	gl_FragColor = vec4(col, 1.0);
}
