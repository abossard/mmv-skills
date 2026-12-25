# Shader gallery

A web page that runs shaders from the Magic app, the Magic folders, the ISF online library, Swift VJ and mmv-skills in WebGL2.

- Each shader plays on a fake 124 BPM groove. Spectrum, waveform and level values come from `site/runtime.js`. No sound plays.
- Each shader has a source, a style, a type, a music need and a colour. The build step guesses the style from name and code.
- A browser run checks each shader: it must compile, draw, move and react to music. The page shows the result.
- Each shader is a Generator, a Mask or an Effect. A mask draws grey tones only at default settings. An effect reads an input image. You can change the type of a shader.
- An effect reads the generator that you pick. A mask mixes two generators: A where it is white, B where it is black. The picks stay for every effect and mask.
- You rate each shader, write a note, add tags and change the style. Records go to the page database, or to localStorage when no database is present.
- You can search every word in names, credits, tags, notes and code, and filter by any group on the left.

## Sources

- `/Applications/Magic.app/Contents/MacOS/Modules` and `Modules2`: the built-in Magic menu folders (v002, Tile Effect, Blur and others).
- `synesthesia-visuals/magic`: your Magic folders (Effects, Layers, IDFGEN, ISF-bareimage, AI-SLOP).
- `out/isf-library.json`: the featured and most starred shaders of editor.isf.video. Each shader keeps its own author and licence.
- Swift VJ: only the ids in `keep-swiftvj.json` (4 or more stars on 2026-12-17).
- mmv-skills recipes and the VJUniverse archive.

## Build

Run the commands in this folder.

1. `python3 fetch_isf_library.py` downloads the library shaders into `out/isf-library.json`. Run it again to refresh.
2. `python3 build_catalog.py` reads all sources and writes `out/shaders.json`.
3. `NODE_PATH=<folder with playwright>/node_modules node verify.cjs` needs Google Chrome. It writes `out/verification.json` and the thumbnail sheets `out/atlas-N.jpg`.
4. `node serve.cjs` serves `site/` and `out/` at http://127.0.0.1:8765/.

To publish, upload `site/index.html`, `site/runtime.js`, `site/app.js`, `out/shaders.json`, `out/verification.json` and `out/atlas-N.jpg` into one flat folder.

## Limits

- 36 Metal shaders in swift-vj have no GLSL source. They are listed in `out/skipped-metal.json`.
- A few Magic effects need a `.vs` vertex shader file that is not in their folder. They show as compile errors.
- Input images for effects are a built-in moving test picture.
