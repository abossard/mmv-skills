/*{
	"DESCRIPTION": "Strobe bands with alpha 0 elsewhere. Mode 0 roll: Bands bands flash on a beat clock (Phase + Lead) at Rate flashes per beat, alternate bands half a period apart, lit share of the frame = Area. Mode 1 slice: one band of 16 (Slice) at Level. The shader caps Area at 0.2 itself when Rate*Bpm/60 > 3 Hz.",
	"CREDIT": "mmv-skills VJ toolbox",
	"ISFVSN": "2.0",
	"CATEGORIES": ["Generator"],
	"INPUTS": [
		{"NAME": "mode", "LABEL": "Mode", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "phase", "LABEL": "Phase", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 4.0},
		{"NAME": "lead", "LABEL": "Lead", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "rate", "LABEL": "Rate", "TYPE": "float", "DEFAULT": 1.0, "MIN": 0.25, "MAX": 8.0},
		{"NAME": "bands", "LABEL": "Bands", "TYPE": "float", "DEFAULT": 2.0, "MIN": 2.0, "MAX": 16.0},
		{"NAME": "area", "LABEL": "Area", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0.0, "MAX": 0.5},
		{"NAME": "slice", "LABEL": "Slice", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 15.0},
		{"NAME": "level", "LABEL": "Level", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "vertical", "LABEL": "Vertical", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "tint", "LABEL": "Color", "TYPE": "color", "DEFAULT": [1.0, 1.0, 1.0, 1.0]},
		{"NAME": "bpm", "LABEL": "Bpm", "TYPE": "float", "DEFAULT": 120.0, "MIN": 30.0, "MAX": 300.0}
	]
}*/

// Above this flash rate the lit share is capped (WCAG / ITU-R BT.1702 use 25 % of the frame; 20 % leaves margin).
const float MAX_SAFE_HZ = 3.0;
const float FAST_AREA = 0.2;

// coverage of a band of half-width hw (frame units) at distance d from its centre, with 2 px soft edges
float bandCover(float d, float hw, float px) {
	return (1.0 - smoothstep(hw - px, hw + px, d)) * step(0.0001, hw);
}

void main() {
	bool vert = vertical > 0.5;
	float coord = vert ? isf_FragNormCoord.x : isf_FragNormCoord.y;
	float px = 1.0 / (vert ? RENDERSIZE.x : RENDERSIZE.y);
	float a = 0.0;
	if (mode < 0.5) {
		float n = clamp(floor(bands + 0.5), 2.0, 16.0);
		float lit = clamp(area, 0.0, 0.5);
		if (rate * bpm / 60.0 > MAX_SAFE_HZ) lit = min(lit, FAST_AREA);
		float k = min(floor(coord * n), n - 1.0);
		float centre = (k + 0.5) / n;
		float cover = bandCover(abs(coord - centre), 0.5 * lit / n, px);
		// each band flashes and decays once per period; odd bands half a period later
		float ph = fract((phase + lead) * rate + mod(k, 2.0) * 0.5);
		float env = pow(1.0 - ph, 3.0);
		a = cover * env;
	} else {
		float s = clamp(floor(slice + 0.5), 0.0, 15.0);
		a = bandCover(abs(coord - (s + 0.5) / 16.0), 0.5 / 16.0, px);
	}
	gl_FragColor = vec4(tint.rgb, a * clamp(level, 0.0, 1.0) * tint.a);
}
