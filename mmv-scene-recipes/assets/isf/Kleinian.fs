/*{
	"DESCRIPTION": "Kleinian cavern: a slow flight between the floor and the ceiling of a pseudo-Kleinian lattice (box fold, clamped sphere inversion), sphere traced at half resolution. The camera circles a closed loop of lanes between the columns, near the mirror plane between floor and ceiling, so it never enters the solid. Its position is integrated from Fly (inertia, no jumps). Fold squeezes the lattice and the camera path with it.",
	"CREDIT": "mmv-skills vj-toolbox. Distance estimator after the pseudo-Kleinian formula by Knighty (Fragmentarium), from the Kleinian group formula by Theli-at (fractalforums.com).",
	"ISFVSN": "2.0",
	"CATEGORIES": ["Generator"],
	"INPUTS": [
		{"NAME": "fly", "LABEL": "Fly", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 4096.0},
		{"NAME": "fold", "LABEL": "Fold", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "glow", "LABEL": "Glow", "TYPE": "float", "DEFAULT": 0.4, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "sparkle", "LABEL": "Sparkle", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "fog", "LABEL": "Fog", "TYPE": "float", "DEFAULT": 0.4, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "exposure", "LABEL": "Exposure", "TYPE": "float", "DEFAULT": 1.0, "MIN": 0.0, "MAX": 3.0},
		{"NAME": "colorA", "LABEL": "Color A", "TYPE": "color", "DEFAULT": [1.0, 0.08, 0.05, 1.0]},
		{"NAME": "colorB", "LABEL": "Color B", "TYPE": "color", "DEFAULT": [1.0, 1.0, 1.0, 1.0]},
		{"NAME": "quality", "LABEL": "Quality", "TYPE": "float", "DEFAULT": 1.0, "MIN": 0.0, "MAX": 2.0}
	],
	"PASSES": [
		{"TARGET": "kst", "PERSISTENT": true, "FLOAT": true, "WIDTH": "4", "HEIGHT": "1"},
		{"TARGET": "km", "FLOAT": true, "WIDTH": "$WIDTH/2", "HEIGHT": "$HEIGHT/2"},
		{}
	]
}*/

const float PI = 3.14159265;
const float MARK = 0.625;
const float LOOP = 64.0;        // Fly units per lap (16 bars when Fly counts beats)
const float TMAX = 14.0;

// kst: 4 state texels. 0 = (lap phase coarse, fine, Fly units per frame, marker)
//                      1 = (last Fly phase, Fold follower, frames since init, jump rejected last frame)
// Values stay in 0..1 or are small integers and the phase is split in coarse + fine: a 16 bit float target is enough.
float sat(float x) { return clamp(x, 0.0, 1.0); }
vec4 stAt(float i) { return IMG_NORM_PIXEL(kst, vec2((i + 0.5) / 4.0, 0.5)); }
float unsplit(vec2 p) { return p.x + p.y / 256.0; }
vec2 split(float p) { p = fract(p); float c = floor(p * 256.0); return vec2(c / 256.0, p * 256.0 - c); }

vec3 gCS;          // box fold size
vec2 gTrap;        // orbit traps of the last map() call: smallest radius, smallest distance to the z axis

// Mirror fold of all space into one cell, then the pseudo-Kleinian iteration on that cell: the lattice has no end.
// One cell holds a column on its z axis; the planes z = +-gCS.z are mirror planes halfway between floor and ceiling.
// 5 iterations: the finest detail stays larger than a pixel of the half resolution pass. With more, the trace stops
// inside sub-pixel lace at a depth that changes from frame to frame, which shows as noise.
float map(vec3 p) {
	p = abs(mod(p + gCS, 4.0 * gCS) - 2.0 * gCS) - gCS;
	float s = 1.0;
	vec2 trap = vec2(1.0e9);
	for (int i = 0; i < 5; i++) {
		p = 2.0 * clamp(p, -gCS, gCS) - p;        // box fold
		float r2 = dot(p, p);
		float k = max(1.0 / r2, 1.0);             // sphere inversion, clamped: never shrinks
		p *= k;
		s *= k;
		trap = min(trap, vec2(r2, length(p.xy)));
	}
	gTrap = trap;
	float rxy = length(p.xy);
	return 0.5 * max(rxy - 0.92784, abs(rxy * p.z) / length(p)) / s;
}

// Camera lap: a rounded square of lanes around a 2 x 2 block of columns, in cell units (lanes run halfway between
// column rows, where the clearance is largest: 0.3 of a cell, checked for Fold 0..1 with the CPU copy of map()).
const float HS = 2.0, RHO = 0.8;
vec2 lane(float s) {
	float a = HS - RHO, seg = 2.0 * a, arc = 0.5 * PI * RHO;
	float d = fract(s) * 4.0;
	float k = floor(d);
	d = (d - k) * (seg + arc);
	float th = (d - seg) / RHO;
	vec2 p = d < seg ? vec2(HS, d - a) : vec2(a) + RHO * vec2(cos(th), sin(th));
	if (k > 2.5) p = vec2(p.y, -p.x);
	else if (k > 1.5) p = -p;
	else if (k > 0.5) p = vec2(-p.y, p.x);
	return p;
}
vec3 camAt(float s) {
	return vec3((lane(s) + 1.0) * gCS.xy, gCS.z * (1.0 + 0.16 * sin(2.0 * PI * 3.0 * s)));
}

void main() {
	vec2 uv = isf_FragNormCoord;
	vec4 s0 = stAt(0.0), s1 = stAt(1.0);
	bool fresh = !(abs(s0.a - MARK) < 0.01);          // leftover memory or NaN: start clean
	if (fresh) { s0 = vec4(0.0); s1 = vec4(0.0, fold, 0.0, 0.0); }

	// ---- pass 0: integrate the camera ----
	if (PASSINDEX == 0) {
		float dt = 1.0 / 60.0;        // followers count frames: no clock uniform, so Magic adds no Speed param
		float ph = fract(fly / 4.0);
		float d = ph - s1.x; d -= floor(d + 0.5); d *= 4.0;                 // Fly units this frame, any wrap modulus
		bool jump = abs(d - s0.z) > 0.2 && s1.a < 0.5 && s1.z > 1.5;       // Fly wrapped or was reset: skip one frame
		if (jump || fresh) d = s0.z;
		float vel = mix(s0.z, clamp(d, 0.0, 0.5), 0.06);                   // inertia: speed changes glide in
		float lap = unsplit(s0.xy) + max(vel, 0.0012) / LOOP;              // never quite still
		float xi = floor(uv.x * 4.0);
		if (xi < 0.5) gl_FragColor = vec4(split(lap), vel, MARK);
		else gl_FragColor = vec4(ph, mix(s1.y, fold, 1.0 - exp(-dt / 1.5)), min(s1.z + 1.0, 1024.0), jump ? 1.0 : 0.0);
		return;
	}

	// ---- pass 2: depth aware upsample (no blend across depth edges), tone map ----
	if (PASSINDEX == 2) {
		vec2 hs = IMG_SIZE(km);
		vec2 q = uv * hs - 0.5;
		vec2 i = floor(q), f = q - i;
		vec4 t00 = IMG_NORM_PIXEL(km, (i + vec2(0.5, 0.5)) / hs), t10 = IMG_NORM_PIXEL(km, (i + vec2(1.5, 0.5)) / hs);
		vec4 t01 = IMG_NORM_PIXEL(km, (i + vec2(0.5, 1.5)) / hs), t11 = IMG_NORM_PIXEL(km, (i + vec2(1.5, 1.5)) / hs);
		vec4 w = vec4((1.0 - f.x) * (1.0 - f.y), f.x * (1.0 - f.y), (1.0 - f.x) * f.y, f.x * f.y);
		float dRef = f.x < 0.5 ? (f.y < 0.5 ? t00.a : t01.a) : (f.y < 0.5 ? t10.a : t11.a);
		vec4 dd = (vec4(t00.a, t10.a, t01.a, t11.a) - dRef) / (0.04 * dRef + 0.004);
		w *= exp(-dd * dd) + 0.0001;
		vec3 col = (t00.rgb * w.x + t10.rgb * w.y + t01.rgb * w.z + t11.rgb * w.w) / (w.x + w.y + w.z + w.w);
		col *= exposure;
		float peak = max(col.r, max(col.g, col.b));
		col *= (1.0 - exp(-1.4 * peak)) / max(peak, 0.0001);                 // tone map on the peak channel: hues hold
		vec2 v = uv - 0.5;
		col *= 1.0 - 0.5 * dot(v, v);
		float n = fract(sin(dot(uv * RENDERSIZE, vec2(12.9898, 78.233))) * 43758.5453);
		gl_FragColor = vec4(col + (n - 0.5) / 255.0, 1.0);
		return;
	}

	// ---- pass 1: sphere trace at half resolution, colour in rgb, distance in a ----
	gCS = vec3(mix(0.92436, 0.8, s1.y), 0.90756, 0.92436);
	float lap = unsplit(s0.xy);
	vec3 ro = camAt(lap);
	vec3 ta = camAt(lap + 0.03);
	ta.z = mix(ro.z, ta.z, 0.5);
	float roll = 0.14 * sin(2.0 * PI * 2.0 * lap + 1.0);
	vec3 fw = normalize(ta - ro);
	vec3 rt = normalize(cross(fw, vec3(sin(roll), 0.0, cos(roll))));
	vec3 up = cross(rt, fw);
	vec2 sc = (uv * 2.0 - 1.0) * vec2(RENDERSIZE.x / RENDERSIZE.y, 1.0);
	vec3 rd = normalize(fw * 0.95 + rt * sc.x + up * sc.y);

	float steps = 64.0 + 32.0 * floor(clamp(quality, 0.0, 2.0) + 0.5);     // 64, 96, 128
	float pxl = 1.0 / (RENDERSIZE.y * 0.95);              // footprint of a pixel of this pass per unit distance
	float t = 0.0, n = 0.0, halo = 0.0;
	bool hit = false;
	for (int i = 0; i < 128; i++) {
		if (n >= steps) break;
		float d = map(ro + rd * t);
		halo += exp(-d * 28.0) * exp(-0.35 * t);
		if (d < pxl * t + 0.0003) { hit = true; break; }
		t += d * 0.9;
		n += 1.0;
		if (t > TMAX) break;
	}
	vec3 cA = colorA.rgb, cB = colorB.rgb;
	float fd = 0.03 + 0.35 * fog;
	vec3 fogCol = cA * 0.06;
	vec3 col = fogCol;
	if (hit || n >= steps) {
		vec3 p = ro + rd * t;
		float e = max(10.0 * pxl * t, 0.003);                               // wide normal: pixel-sized bumps would sparkle in motion
		float dc = map(p);
		vec2 trap = gTrap;
		vec3 nor = normalize(vec3(map(p + vec3(e, 0.0, 0.0)), map(p + vec3(0.0, e, 0.0)), map(p + vec3(0.0, 0.0, e))) - dc);
		float ao = 1.0 - 0.8 * pow(n / steps, 1.5);          // many steps = a crevice
		float nv = max(dot(nor, -rd), 0.0);
		// two lights: one on the camera, one that flies ahead of it down the lane
		vec3 lv = camAt(lap + 0.05) - p;
		float l2 = dot(lv, lv);
		float key = max(dot(nor, lv) * inversesqrt(l2), 0.0) / (0.35 + l2);
		float lit = 0.06 + 0.6 * nv / (1.0 + 0.1 * t * t) + 0.7 * key;
		// colour and detail come from the orbit traps (stable under motion), the light only models the large forms
		float hot = smoothstep(0.12, 0.5, trap.x);                           // streaks that run with the lattice
		float orn = exp(-4.0 * trap.y);                                      // ornament zones around the cell axes
		float close = 1.0 / (1.0 + 0.3 * t * t);
		vec3 base = mix(cA, cB, 0.75 * hot * sat(1.6 * lit)) * (0.05 + 0.95 * smoothstep(0.0, 0.55, trap.x));
		vec3 surf = base * lit * ao * 4.0 + cB * key * key * ao * 0.15;
		surf += mix(cA, cB, 0.6) * orn * ao * (0.06 + 1.3 * glow) * (0.3 + 0.7 * close);
		surf += cB * sparkle * 2.5 * orn * orn * ao * close;
		col = mix(fogCol, surf, exp(-fd * t));
	} else t = TMAX;
	col += cA * halo * 0.012 * (0.2 + 3.0 * glow);
	gl_FragColor = vec4(col, t);
}
