/*{
	"DESCRIPTION": "Sub-bass heat haze: displaces the image along a slowly rising two-octave value-noise field, mostly a horizontal wobble of vertical lines. Amount 0 returns the input unchanged.",
	"CREDIT": "mmv-skills VJ toolbox",
	"ISFVSN": "2.0",
	"CATEGORIES": ["Distortion Effect"],
	"INPUTS": [
		{"NAME": "inputImage", "TYPE": "image"},
		{"NAME": "amount", "LABEL": "Amount", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "cells", "LABEL": "Scale", "TYPE": "float", "DEFAULT": 9.0, "MIN": 1.0, "MAX": 40.0},
		{"NAME": "rise", "LABEL": "Rise", "TYPE": "float", "DEFAULT": 0.3, "MIN": 0.0, "MAX": 2.0}
	]
}*/

// Largest offset at Amount 1, in frame heights.
const float MAX_OFFSET = 0.012;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = hash12(i);
	float b = hash12(i + vec2(1.0, 0.0));
	float c = hash12(i + vec2(0.0, 1.0));
	float d = hash12(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// two octaves, -1..1
float field(vec2 p) {
	return (vnoise(p) + 0.5 * vnoise(p * 2.03 + 17.1)) / 1.5 * 2.0 - 1.0;
}

void main() {
	vec2 uv = isf_FragNormCoord;
	if (amount <= 0.0) {
		gl_FragColor = IMG_NORM_PIXEL(inputImage, uv);
		return;
	}
	float aspect = RENDERSIZE.x / RENDERSIZE.y;
	// the field drifts upward: sample it lower as time goes on
	vec2 p = vec2(uv.x * aspect, uv.y) * cells - vec2(0.0, TIME * rise * cells);
	vec2 n = vec2(field(p), field(p + vec2(31.7, 11.3)));
	vec2 off = n * vec2(1.0, 0.35) * clamp(amount, 0.0, 1.0) * MAX_OFFSET;
	off.x /= aspect;
	vec2 px = 0.5 / RENDERSIZE;
	gl_FragColor = IMG_NORM_PIXEL(inputImage, clamp(uv + off, px, 1.0 - px));
}
