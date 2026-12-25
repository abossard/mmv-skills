// Serves site/ and out/ on one origin: node serve.cjs [port]
const http = require("http"), fs = require("fs"), path = require("path");
const SITE = path.join(__dirname, "site"), OUT = path.join(__dirname, "out");
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".jpg": "image/jpeg", ".css": "text/css" };

function serve(port = 0) {
  const server = http.createServer((req, res) => {
    const rel = decodeURIComponent(req.url.split("?")[0]).replace(/^\/+/, "") || "index.html";
    const file = [SITE, OUT].map((d) => path.join(d, rel)).find((f) => f.startsWith(__dirname) && fs.existsSync(f) && fs.statSync(f).isFile());
    if (!file) { res.writeHead(404).end(); return; }
    res.writeHead(200, { "content-type": TYPES[path.extname(file)] || "application/octet-stream" }).end(fs.readFileSync(file));
  });
  return new Promise((ok) => server.listen(port, "127.0.0.1", () => ok(server)));
}

module.exports = { serve };
if (require.main === module) serve(Number(process.argv[2]) || 8765).then((s) => console.log(`http://127.0.0.1:${s.address().port}/`));
