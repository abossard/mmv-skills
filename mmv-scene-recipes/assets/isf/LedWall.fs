/*{
	"DESCRIPTION": "LED wall: square cells (Pitch cells per frame height), each a round dot (Batten 1: a tall pill) lit with the colour at the cell centre, radius growing with brightness, dark Gap between dots, halo from the cell and its 4 neighbours. Amount 0 returns the input unchanged.",
	"CREDIT": "mmv-skills VJ toolbox",
	"ISFVSN": "2.0",
	"CATEGORIES": ["Stylize"],
	"INPUTS": [
		{"NAME": "inputImage", "TYPE": "image"},
		{"NAME": "amount", "LABEL": "Amount", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "pitch", "LABEL": "Pitch", "TYPE": "float", "DEFAULT": 40.0, "MIN": 8.0, "MAX": 200.0},
		{"NAME": "dotSize", "LABEL": "Dot", "TYPE": "float", "DEFAULT": 0.8, "MIN": 0.1, "MAX": 1.0},
		{"NAME": "gap", "LABEL": "Gap", "TYPE": "float", "DEFAULT": 0.15, "MIN": 0.0, "MAX": 0.6},
		{"NAME": "glow", "LABEL": "Glow", "TYPE": "float", "DEFAULT": 0.3, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "batten", "LABEL": "Batten", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0}
	]
}*/

// smallest dot radius (share of the full radius) for a dark cell, so unlit LEDs still read as a grid
const float MIN_RADIUS = 0.3;

vec4 cellColour(vec2 id, float n, float aspect) {
	vec2 uv = (id + 0.5) / n;
	uv.x /= aspect;
	return IMG_NORM_PIXEL(inputImage, clamp(uv, 0.0, 1.0));
}

void main() {
	vec2 uv = isf_FragNormCoord;
	vec4 src = IMG_NORM_PIXEL(inputImage, uv);
	if (amount <= 0.0) {
		gl_FragColor = src;
		return;
	}
	float aspect = RENDERSIZE.x / RENDERSIZE.y;
	float n = max(pitch, 1.0);
	vec2 p = vec2(uv.x * aspect, uv.y) * n;
	vec2 id = floor(p);
	vec2 f = fract(p) - 0.5;

	vec4 c = cellColour(id, n, aspect);
	float lum = max(c.r, max(c.g, c.b));
	float rMax = 0.5 * (1.0 - gap) * dotSize;
	float r = rMax * mix(MIN_RADIUS, 1.0, sqrt(clamp(lum, 0.0, 1.0)));
	// batten: squeeze the vertical distance so the dot becomes a pill filling the cell height
	float b = clamp(batten, 0.0, 1.0);
	float d = length(f * vec2(1.0, 1.0 - 0.8 * b));
	float aa = n / RENDERSIZE.y;
	float dotMask = 1.0 - smoothstep(r - aa, r + aa, d);

	// halo: own cell plus 4 neighbours, falling off from the cell centre
	vec4 halo = c * 2.0
		+ cellColour(id + vec2(1.0, 0.0), n, aspect) + cellColour(id - vec2(1.0, 0.0), n, aspect)
		+ cellColour(id + vec2(0.0, 1.0), n, aspect) + cellColour(id - vec2(0.0, 1.0), n, aspect);
	halo /= 6.0;
	float haloMask = exp(-4.0 * d * d / max(rMax * rMax, 1e-4)) * (1.0 - dotMask);

	vec3 led = c.rgb * dotMask + halo.rgb * haloMask * glow;
	gl_FragColor = vec4(mix(src.rgb, led, clamp(amount, 0.0, 1.0)), src.a);
}
