/*{
	"DESCRIPTION": "Infinite Droste zoom: log-polar self-similar rings, each showing the whole frame shrunk by Ratio towards the centre. Pos 0..1 = one ring (wraps seamlessly, link it to a bar clock). Square 1 = nested picture frames instead of circles, Arms 1 = one spiral arm. Neighbouring rings blend over the last 10 % to hide the seam.",
	"CREDIT": "mmv-skills VJ toolbox",
	"ISFVSN": "2.0",
	"CATEGORIES": ["Geometry Adjustment"],
	"INPUTS": [
		{"NAME": "inputImage", "TYPE": "image"},
		{"NAME": "amount", "LABEL": "Amount", "TYPE": "float", "DEFAULT": 1.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "pos", "LABEL": "Pos", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "ratio", "LABEL": "Ratio", "TYPE": "float", "DEFAULT": 2.0, "MIN": 1.25, "MAX": 8.0},
		{"NAME": "arms", "LABEL": "Arms", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "square", "LABEL": "Square", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "spin", "LABEL": "Rotate", "TYPE": "float", "DEFAULT": 0.0, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "centerX", "LABEL": "Center X", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0.0, "MAX": 1.0},
		{"NAME": "centerY", "LABEL": "Center Y", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0.0, "MAX": 1.0}
	]
}*/

const float TAU = 6.2831853;

// q: frame coordinates around the centre, -1..1 across the frame
vec4 frameAt(vec2 q, vec2 c) {
	vec2 px = 0.5 / RENDERSIZE;
	return IMG_NORM_PIXEL(inputImage, clamp(c + q * 0.5, px, 1.0 - px));
}

void main() {
	vec2 uv = isf_FragNormCoord;
	vec4 dry = IMG_NORM_PIXEL(inputImage, uv);
	if (amount <= 0.0) {
		gl_FragColor = dry;
		return;
	}
	float aspect = RENDERSIZE.x / RENDERSIZE.y;
	vec2 c = vec2(centerX, centerY);
	vec2 q = (uv - c) * 2.0;
	// rotate in square-pixel space
	float ang = spin * TAU;
	vec2 qa = vec2(q.x * aspect, q.y);
	qa = vec2(cos(ang) * qa.x - sin(ang) * qa.y, sin(ang) * qa.x + cos(ang) * qa.y);
	q = vec2(qa.x / aspect, qa.y);
	// ring metric: round (circle of radius 1 touches the top edge) or square (the frame border is r = 1)
	float rRound = length(vec2(q.x * aspect, q.y));
	float rSquare = max(abs(q.x), abs(q.y));
	float r = mix(rRound, rSquare, clamp(square, 0.0, 1.0));
	r = max(r, 4.0 / RENDERSIZE.y);            // 2 px: no log(0), the innermost ring stays finite
	float lk = log(max(ratio, 1.01));
	float t = log(r) / lk + pos + arms * atan(q.y, q.x * aspect) / TAU;
	float f = fract(t);
	// scale that maps this point into the outer band of the frame (r' in [1/ratio, 1)), and the next ring in
	float s = exp(lk * (f - 1.0)) / r;
	vec4 wet = mix(frameAt(q * s, c), frameAt(q * s / ratio, c), smoothstep(0.9, 1.0, f));
	gl_FragColor = mix(dry, wet, clamp(amount, 0.0, 1.0));
}
