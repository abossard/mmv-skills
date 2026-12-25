#!/usr/bin/env python3
"""Download the featured and most starred shaders of the ISF online library into out/isf-library.json.

    python3 fetch_isf_library.py [--pages 20]

The library search lists shaders by star count, 18 per request. One request per 1.5 seconds.
Each shader keeps its own author and licence: read the CREDIT line before you reuse one.
"""
import argparse, json, os, time, urllib.request

BASE = "https://editor.isf.video/api/search"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "isf-library.json")
PAGE = 18


def get(params):
    url = BASE + "?" + "&".join(f"{k}={v}" for k, v in params.items())
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "shader-lab/1.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except Exception as e:
            if attempt:
                raise
            print("retry after", e)
            time.sleep(5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=20)
    args = ap.parse_args()
    found = {}
    queries = [{"featured": "true", "from": i * PAGE} for i in range(2)] + [{"from": i * PAGE} for i in range(args.pages)]
    for q in queries:
        data = get(q)
        for s in data["shaders"]:
            if s.get("private") or not s.get("rawFragmentSource"):
                continue
            found[s["_id"]] = {
                "id": s["_id"], "title": s["title"], "stars": len(s["stars"]) if isinstance(s["stars"], list) else s["stars"],
                "featured": bool(s.get("featured")), "categories": s.get("publicCategories") or [], "type": s.get("shaderType"),
                "created": (s.get("createdAt") or "")[:10], "description": s.get("description") or "", "working": s.get("working"),
                "fragment": s["rawFragmentSource"], "vertex": s.get("rawVertexSource") or "",
            }
        print(q, len(found), "shaders so far")
        time.sleep(1.5)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(sorted(found.values(), key=lambda s: -s["stars"]), f)
    print("wrote", OUT, len(found), "shaders, featured:", sum(s["featured"] for s in found.values()))


if __name__ == "__main__":
    main()
