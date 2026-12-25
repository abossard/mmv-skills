// Verifies every shader in a real browser and writes out/verification.json and out/atlas-N.jpg.
//   NODE_PATH=<dir with playwright>/node_modules node verify.cjs
// Needs Google Chrome and out/shaders.json from build_catalog.py.
const fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
const { serve } = require("./serve.cjs");

const OUT = path.join(__dirname, "out");

(async () => {
  const server = await serve();
  const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--ignore-gpu-blocklist", "--enable-gpu-rasterization"] });
  const page = await browser.newPage();
  page.on("console", (m) => { if (m.type() === "error") console.log("page:", m.text().slice(0, 200)); });
  await page.exposeFunction("progress", (i, n) => process.stdout.write(`\r${i}/${n}`));
  await page.goto(`http://127.0.0.1:${server.address().port}/verify.html`);
  console.log("GPU:", await page.evaluate(() => { const g = document.createElement("canvas").getContext("webgl2"); const e = g.getExtension("WEBGL_debug_renderer_info"); return e ? g.getParameter(e.UNMASKED_RENDERER_WEBGL) : "unknown"; }));
  const t0 = Date.now();
  const { results, atlases } = await page.evaluate((p) => window.verifyAll(window.progress), null).catch((e) => { console.error(e); process.exit(1); });
  atlases.forEach((a, i) => fs.writeFileSync(path.join(OUT, `atlas-${i}.jpg`), Buffer.from(a.split(",")[1], "base64")));
  const gpu = await page.evaluate(() => { const g = document.createElement("canvas").getContext("webgl2"); const e = g.getExtension("WEBGL_debug_renderer_info"); return e ? g.getParameter(e.UNMASKED_RENDERER_WEBGL) : "unknown"; });
  fs.writeFileSync(path.join(OUT, "verification.json"), JSON.stringify({ _meta: { gpu, date: new Date().toISOString(), size: "480x270" }, ...results }));
  const count = {};
  for (const r of Object.values(results)) count[r.status] = (count[r.status] || 0) + 1;
  console.log(`\ndone in ${((Date.now() - t0) / 1000).toFixed(0)} s`, count);
  await browser.close();
  server.close();
})();
