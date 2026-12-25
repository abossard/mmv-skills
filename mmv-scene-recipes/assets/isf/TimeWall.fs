/*{
	"DESCRIPTION": "Time wall. Pass 0 keeps a ring buffer of 16 past frames as a 4x4 atlas at 1/4 resolution: only tile Head is rewritten, every other pixel keeps its value. Mode 0 slit-scan: column x shows the frame x*Depth*15 steps back (plus a travelling Ripple bump), blended between the two nearest tiles and from the live image over the first 1.5 steps. Mode 1 beat grid: 3x3 cells, cell c shows tile Head - c (cell 0 live), crossfading from the tile before over Fade. Age (steps since the history restarted) shows the live image where no tile has been written yet.",
	"CREDIT": "mmv-skills VJ toolbox",
	"ISFVSN": "2.0",
	"CATEGORIES": ["Stylize"],
	"INPUTS": [
		{"NAME": "inputImage", "TYPE": "image"},
		{"NAME": "mode", "LABEL": "Mode", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "head", "LABEL": "Head", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 15.0},
		{"NAME": "depth", "LABEL": "Depth", "TYPE": "float", "DEFAULT": 1.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "ripple", "LABEL": "Ripple", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "rippleAmt", "LABEL": "Ripple Amt", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 4.0},
		{"NAME": "fade", "LABEL": "Fade", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "age", "LABEL": "Age", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 100000.0}
	],
	"PASSES": [
		{"TARGET": "hist", "PERSISTENT": true},
		{}
	]
}*/

// Atlas layout (same math as atlas_tests() in vj_toolbox_sim.py): tile t at column mod(t, 4), row floor(t / 4),
// row 0 at the bottom; a tile holds a whole frame at 1/4 size.
float tileOf(vec2 uv) {
	return min(floor(uv.x * 4.0), 3.0) + 4.0 * min(floor(uv.y * 4.0), 3.0);
}

vec2 atlasUV(float t, vec2 l) {
	vec2 tp = 2.0 / RENDERSIZE;                // half a tile texel (tiles are RENDERSIZE / 4)
	l = clamp(l, tp, 1.0 - tp);                // keep bilinear taps inside the tile
	return (vec2(mod(t, 4.0), floor(t / 4.0)) + l) / 4.0;
}

float ringTile(float k) {
	return mod(floor(head + 0.5) - k, 16.0);
}

vec4 past(float k, vec2 l) {
	return IMG_NORM_PIXEL(hist, atlasUV(ringTile(k), l));
}

void main() {
	vec2 uv = isf_FragNormCoord;
	if (PASSINDEX == 0) {
		if (abs(tileOf(uv) - ringTile(0.0)) < 0.5) {
			// 4 bilinear taps = average of the 4x4 input texels this atlas texel covers
			vec2 l = fract(uv * 4.0);
			vec2 ip = 1.0 / RENDERSIZE;
			vec4 c = IMG_NORM_PIXEL(inputImage, l + vec2(-ip.x, -ip.y)) + IMG_NORM_PIXEL(inputImage, l + vec2(ip.x, -ip.y))
				+ IMG_NORM_PIXEL(inputImage, l + vec2(-ip.x, ip.y)) + IMG_NORM_PIXEL(inputImage, l + vec2(ip.x, ip.y));
			gl_FragColor = c * 0.25;
		} else {
			gl_FragColor = IMG_NORM_PIXEL(hist, uv);
		}
		return;
	}
	vec4 live = IMG_NORM_PIXEL(inputImage, uv);
	float written = clamp(floor(age), 0.0, 15.0);         // tiles 0..written steps back hold real frames
	if (mode < 0.5) {
		float d = uv.x * clamp(depth, 0.0, 1.0) * 15.0 + rippleAmt * exp(-pow((uv.x - ripple) / 0.08, 2.0));
		d = clamp(d, 0.0, written);
		float k0 = floor(d);
		vec4 h = mix(past(k0, uv), past(min(k0 + 1.0, written), uv), d - k0);
		gl_FragColor = mix(live, h, smoothstep(0.0, 1.5, d));
	} else {
		float cell = min(floor(uv.x * 3.0), 2.0) + 3.0 * (2.0 - min(floor(uv.y * 3.0), 2.0));
		vec2 l = fract(uv * 3.0);
		if (cell < 0.5 || cell > written) {
			gl_FragColor = IMG_NORM_PIXEL(inputImage, l);
		} else {
			gl_FragColor = mix(past(cell, l), past(min(cell + 1.0, written), l), clamp(fade, 0.0, 1.0));
		}
	}
}
