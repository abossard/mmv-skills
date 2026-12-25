"use strict";
/* Shader lab: gallery, viewer and ratings. The WebGL work lives in runtime.js. */
(function () {
  const COLS = 10, PER_ATLAS = 100, START_T = 7.742; // start of the first groove bar of the fake music
  const $ = (s, el = document) => el.querySelector(s);
  const h = (tag, props, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (k === "class") e.className = v;
      else if (k === "text") e.textContent = v;
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (v === true) e.setAttribute(k, "");
      else if (v !== false && v != null) e.setAttribute(k, v);
    }
    for (const kid of kids.flat()) if (kid != null && kid !== false) e.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
    return e;
  };

  const STATUS = { ok: "Runs", static: "Static", flat: "Flat colour", blank: "Blank", error: "Compile error", unknown: "Not verified" };
  const STATUS_HELP = {
    ok: "Compiles, draws and moves.", static: "Compiles and draws, but does not move at default settings.", flat: "Draws one flat colour.",
    blank: "Draws nothing at default settings.", error: "Does not compile in WebGL2.", unknown: "No result yet.",
  };
  const TYPES = ["Generator", "Mask", "Effect"];
  const TYPE_HELP = { Generator: "Draws a picture on its own.", Mask: "Draws black and white. Shows source A where white and source B where black.", Effect: "Changes the picture of a generator." };
  // A mask draws grey tones only at default settings. An effect reads an input image.
  function autoType(s) {
    if (s.kind === "effect" || s.kind === "transition") return "Effect";
    const v = s.v;
    if (s.kind === "mask" || s.cats.some((c) => /\bmask/i.test(c))) return "Mask";
    if (v.gray !== undefined && v.gray >= 0.98 && v.std >= 0.04 && (v.status === "ok" || v.status === "static")) return "Mask";
    return "Generator";
  }
  const typeOf = (s) => ratings[s.id]?.type || s.autoType;
  const LOOKS = ["Red", "Orange", "Yellow", "Green", "Cyan", "Blue", "Purple", "Magenta", "Gray", "Dark"];
  const RATING_LABELS = ["Unrated", "5 stars", "4 stars", "3 stars", "2 stars", "1 star"];
  const ratingLabel = (s) => RATING_LABELS[ratings[s.id]?.stars ? 6 - ratings[s.id].stars : 0];

  let shaders = [], ver = {}, meta = {};
  const byId = new Map();
  let ratings = {};
  let list = [];
  const filters = { q: "", sets: {} };
  let sortMode = "catalog", shuffleRank = null;
  const cards = new Map();

  /* ------------------------------------------------------------ ratings */

  // Ratings live in the artifact database when it answers, and in localStorage otherwise.
  const store = (() => {
    const KEY = "shaderlab-ratings-v1";
    let db = null;
    const queue = new Map();
    const listeners = [];
    let quiet = false;
    // Choices that stay for every shader: which generators feed effects and masks.
    const SETTINGS_KEY = "shaderlab-settings-v1";
    let settings = { effectSource: "", maskA: "", maskB: "" };
    const settingsListeners = [];
    try { settings = { ...settings, ...JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}") }; } catch (e) { /* keep defaults */ }
    const keepSettings = () => { try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings)); } catch (e) { /* storage may be blocked */ } };
    let settingsWrite = Promise.resolve();
    function saveSettings(patch) {
      settings = { ...settings, ...patch };
      keepSettings();
      settingsListeners.forEach((f) => f());
      if (db) settingsWrite = settingsWrite.then(() => db.doc("settings/view").set(settings)).catch(() => {});
    }
    try { ratings = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { ratings = {}; }
    const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(ratings)); } catch (e) { /* storage may be blocked */ } };
    const emit = (ids) => listeners.forEach((f) => f(ids));
    async function connect() {
      try {
        if (!window.claude || !window.claude.use) return;
        db = await window.claude.use("db");
        if (!db) return;
        db.collection("ratings").onSnapshot((snap) => {
          if (snap.metadata && snap.metadata.fromCache && snap.empty) return;
          const next = {};
          for (const d of snap.docs) next[d.id] = d.data();
          ratings = next;
          keep();
          emit(null);
        }, () => { db = null; });
        db.doc("settings/view").onSnapshot((snap) => {
          if (!snap.exists || (snap.metadata && snap.metadata.hasPendingWrites)) return;
          const next = { ...settings, ...snap.data() };
          if (JSON.stringify(next) === JSON.stringify(settings)) return;
          settings = next;
          keepSettings();
          settingsListeners.forEach((f) => f());
        }, () => {});
      } catch (e) { db = null; }
    }
    function save(id, patch) {
      const next = { ...(ratings[id] || {}), ...patch, ts: Date.now() };
      for (const k of ["stars", "note", "style", "type"]) if (!next[k]) delete next[k];
      if (!next.tags || !next.tags.length) delete next.tags;
      if (!next.stars && !next.note && !next.tags && !next.style && !next.type) delete ratings[id]; else ratings[id] = next;
      keep();
      if (!quiet) emit([id]);
      if (!db) return Promise.resolve(false);
      const run = () => (ratings[id] ? db.doc("ratings/" + id).set(ratings[id]) : db.doc("ratings/" + id).delete());
      const done = (queue.get(id) || Promise.resolve()).then(run).then(() => true, () => false);
      queue.set(id, done);
      return done;
    }
    // One shader after the other, so the database sees one write per document at a time.
    async function saveMany(ids, patchFor, onProgress) {
      quiet = true;
      let n = 0, ok = true;
      for (const id of ids) {
        const done = await save(id, patchFor(ratings[id] || {}));
        onProgress(++n);
        if (db && done === false) { ok = false; break; }
      }
      quiet = false;
      emit(null);
      return ok;
    }
    return { connect, save, saveMany, saveSettings, onSettings: (f) => settingsListeners.push(f), get settings() { return settings; }, onChange: (f) => listeners.push(f), get shared() { return !!db; } };
  })();

  /* ------------------------------------------------------------ data */

  function enrich(s) {
    const v = ver[s.id] || {};
    s.v = v;
    s.status = v.status || "unknown";
    s.musicLabel = s.audio.length || (v.reactive || 0) > 0.01 ? "Music-driven" : "Ambient";
    s.look = v.look || "Unknown";
    s.autoType = autoType(s);
    s.statusLabel = STATUS[s.status];
    s.hasSettings = (s.inputs || []).some((i) => !["image", "audio", "audioFFT"].includes(i.TYPE));
  }

  const styleOf = (s) => ratings[s.id]?.style || s.style;
  const tagsOf = (s) => ratings[s.id]?.tags || [];
  const UNTAGGED = "Untagged";
  const MAX_TAGS = 12;
  const cleanTag = (raw) => String(raw).toLowerCase().replace(/[^\p{L}\p{N} _-]/gu, "").replace(/\s+/g, " ").trim().slice(0, 24);
  const FEATURES = ["Feedback buffer", "Several passes", "Custom vertex shader", "Reads an image file", "Featured in library", "Has settings", "No settings", "Has note"];
  const featuresOf = (s) => {
    const out = [];
    if (s.flags.includes("feedback")) out.push(FEATURES[0]);
    if (s.flags.includes("multipass")) out.push(FEATURES[1]);
    if (s.vs) out.push(FEATURES[2]);
    if (s.flags.includes("imported-image")) out.push(FEATURES[3]);
    if (s.featured) out.push(FEATURES[4]);
    out.push(s.hasSettings ? FEATURES[5] : FEATURES[6]);
    if (ratings[s.id]?.note) out.push(FEATURES[7]);
    return out;
  };
  const LIB_BUCKETS = ["100 or more", "50 to 99", "20 to 49", "Under 20", "Not in library"];
  const libBucket = (s) => (s.libStars === undefined ? LIB_BUCKETS[4] : s.libStars >= 100 ? LIB_BUCKETS[0] : s.libStars >= 50 ? LIB_BUCKETS[1] : s.libStars >= 20 ? LIB_BUCKETS[2] : LIB_BUCKETS[3]);

  // Every facet lists the values a shader has. A shader passes a facet when it has one of the chosen values.
  const FACETS = [
    { key: "source", label: "Source", open: true, vals: (s) => [s.source] },
    { key: "coll", label: "Collection", open: false, vals: (s) => [s.group] },
    { key: "kind", label: "Type", open: true, vals: (s) => [typeOf(s)] },
    { key: "style", label: "Style", open: true, vals: (s) => [styleOf(s)] },
    { key: "music", label: "Music", open: true, vals: (s) => [s.musicLabel] },
    { key: "status", label: "Verification", open: true, vals: (s) => [s.statusLabel] },
    { key: "look", label: "Colour", open: false, vals: (s) => [s.look] },
    { key: "features", label: "Features", open: false, vals: featuresOf },
    { key: "lib", label: "Library stars", open: false, vals: (s) => [libBucket(s)] },
    { key: "rating", label: "My rating", open: true, vals: (s) => [ratingLabel(s)] },
    { key: "tags", label: "My tags", open: true, vals: (s) => (tagsOf(s).length ? tagsOf(s) : [UNTAGGED]) },
  ];
  const facetValues = (f) => {
    const counts = new Map();
    for (const s of shaders) for (const v of f.vals(s)) counts.set(v, (counts.get(v) || 0) + 1);
    const keys = [...counts.keys()];
    if (f.key === "look") return LOOKS.filter((k) => counts.has(k));
    if (f.key === "rating") return RATING_LABELS;
    if (f.key === "status") return Object.values(STATUS).filter((k) => counts.has(k));
    if (f.key === "features") return FEATURES;
    if (f.key === "lib") return LIB_BUCKETS.filter((k) => counts.has(k));
    if (f.key === "tags") return [UNTAGGED, ...keys.filter((k) => k !== UNTAGGED).sort((a, b) => counts.get(b) - counts.get(a) || a.localeCompare(b))];
    if (f.key === "kind") return TYPES;
    if (f.key === "style" || f.key === "source") return keys.sort((a, b) => counts.get(b) - counts.get(a));
    return keys;
  };
  for (const f of FACETS) filters.sets[f.key] = new Set();

  // Every word of the search must appear in the name, credit, tags, note or code.
  function failing(s) {
    const out = [];
    if (filters.q) {
      const r = ratings[s.id];
      const mine = r ? ((r.tags || []).join(" ") + " " + (r.note || "")).toLowerCase() : "";
      const code = (s.lower ||= s.src.toLowerCase());
      if (!filters.q.toLowerCase().split(/\s+/).filter(Boolean).every((w) => s.hay.includes(w) || mine.includes(w) || code.includes(w))) out.push("q");
    }
    for (const f of FACETS) {
      const set = filters.sets[f.key];
      if (set.size && !f.vals(s).some((v) => set.has(v))) out.push(f.key);
    }
    return out;
  }

  /* ------------------------------------------------------------ filter panel and grid */

  const chipCounts = new Map();
  const openState = new Map(FACETS.map((f) => [f.key, f.open]));
  function buildFilters() {
    const root = $("#filters");
    chipCounts.clear();
    root.replaceChildren(h("div", { class: "head" }, h("strong", { text: "Filters" }), h("button", { class: "btn", type: "button", text: "Clear all", onclick: clearFilters })));
    for (const f of FACETS) {
      f.badge = h("span", { class: "sel" });
      const box = h("details", { class: "fgroup" }, h("summary", {}, h("span", { text: f.label }), f.badge), h("div", { class: "chips" }, facetValues(f).map((v) => {
        const count = h("i", { text: "0" });
        const chip = h("button", { class: "chip", type: "button", "aria-pressed": "false", onclick: () => toggle(f.key, v) }, v, count);
        chipCounts.set(f.key + "\u0000" + v, { chip, count });
        return chip;
      })));
      box.open = openState.get(f.key);
      box.addEventListener("toggle", () => openState.set(f.key, box.open));
      root.append(box);
    }
  }

  function toggle(key, value, only) {
    const set = filters.sets[key];
    if (only) { set.clear(); set.add(value); } else if (set.has(value)) set.delete(value); else set.add(value);
    refresh();
  }
  function clearFilters() {
    filters.q = "";
    $("#q").value = "";
    for (const set of Object.values(filters.sets)) set.clear();
    refresh();
  }

  function updateFilterUi(failMap) {
    const tally = {};
    for (const f of FACETS) tally[f.key] = new Map();
    for (const s of shaders) {
      const fails = failMap.get(s);
      if (fails.length > 1) continue;
      for (const f of FACETS) {
        if (fails.length === 0 || fails[0] === f.key) for (const v of f.vals(s)) tally[f.key].set(v, (tally[f.key].get(v) || 0) + 1);
      }
    }
    for (const [id, { chip, count }] of chipCounts) {
      const [key, value] = id.split("\u0000");
      const n = tally[key].get(value) || 0;
      count.textContent = n;
      chip.classList.toggle("zero", n === 0);
      chip.setAttribute("aria-pressed", String(filters.sets[key].has(value)));
    }
    for (const f of FACETS) if (f.badge) f.badge.textContent = filters.sets[f.key].size || "";
  }

  // The chosen filters as removable chips above the grid.
  function renderActive() {
    const items = [];
    const chip = (text, label, onclick) => h("button", { class: "chip on-x", type: "button", "aria-label": label, onclick }, text, h("i", { text: "×" }));
    if (filters.q) items.push(chip(`Search: ${filters.q}`, "Remove the search", () => { filters.q = ""; $("#q").value = ""; refresh(); }));
    for (const f of FACETS) for (const v of filters.sets[f.key]) items.push(chip(`${f.label}: ${v}`, `Remove filter ${f.label}: ${v}`, () => toggle(f.key, v)));
    const bar = $("#active");
    bar.replaceChildren(...items);
    bar.hidden = !items.length;
  }

  // Add or remove one tag on every shown shader.
  const BULK_MAX = 150;
  function renderBulk() {
    const bar = $("#bulk");
    const some = list.length > 0 && list.length < shaders.length;
    bar.hidden = !some;
    if (!some) return;
    const ok = list.length <= BULK_MAX;
    $("#bulk-label").textContent = ok ? `Tag the ${list.length} shown shaders` : `Narrow the filter to ${BULK_MAX} shaders or fewer to tag them together. ${list.length} are shown.`;
    for (const el of bar.querySelectorAll("button, input")) el.disabled = !ok;
  }
  async function bulkApply(add) {
    const tag = cleanTag($("#bulk-tag").value);
    const note = $("#bulk-note");
    if (!tag) { note.textContent = "Type a tag first."; return; }
    const ids = list.map((s) => s.id);
    const patchFor = (r) => {
      const t = new Set(r.tags || []);
      if (add) { if (t.size < MAX_TAGS) t.add(tag); } else t.delete(tag);
      return { tags: [...t] };
    };
    note.textContent = "Saving";
    const ok = await store.saveMany(ids, patchFor, (n) => { note.textContent = `${n} of ${ids.length}`; });
    note.textContent = ok ? `${add ? "Added" : "Removed"} "${tag}" on ${ids.length} shaders.` : "Saving stopped. Try again.";
  }
  $("#bulk-add").addEventListener("click", () => bulkApply(true));
  $("#bulk-remove").addEventListener("click", () => bulkApply(false));

  function sortList(items) {
    const idx = (s) => s.index;
    const stars = (s) => ratings[s.id]?.stars || 0;
    if (sortMode === "name") return items.sort((a, b) => a.name.localeCompare(b.name));
    if (sortMode === "rating") return items.sort((a, b) => stars(b) - stars(a) || idx(a) - idx(b));
    if (sortMode === "unrated") return items.sort((a, b) => !!stars(a) - !!stars(b) || idx(a) - idx(b));
    if (sortMode === "library") return items.sort((a, b) => (b.libStars ?? -1) - (a.libStars ?? -1) || idx(a) - idx(b));
    if (sortMode === "reaction") return items.sort((a, b) => (b.v.reactive || 0) - (a.v.reactive || 0) || idx(a) - idx(b));
    if (sortMode === "shuffle") {
      if (!shuffleRank) {
        shuffleRank = shaders.map((s) => s.index);
        let seed = 7;
        for (let i = shuffleRank.length - 1; i > 0; i--) { seed = (seed * 1103515245 + 12345) & 0x7fffffff; const j = seed % (i + 1); [shuffleRank[i], shuffleRank[j]] = [shuffleRank[j], shuffleRank[i]]; }
        shuffleRank = Object.fromEntries(shuffleRank.map((v, i) => [v, i]));
      }
      return items.sort((a, b) => shuffleRank[a.index] - shuffleRank[b.index]);
    }
    return items.sort((a, b) => idx(a) - idx(b));
  }

  function refresh() {
    const failMap = new Map(shaders.map((s) => [s, failing(s)]));
    list = sortList(shaders.filter((s) => failMap.get(s).length === 0));
    updateFilterUi(failMap);
    renderActive();
    const grid = $("#grid");
    grid.replaceChildren(...list.map(cardFor));
    $("#count").textContent = `${list.length} of ${shaders.length} shaders`;
    renderBulk();
    if (!list.length) grid.append(h("p", { class: "empty", text: "No shader matches these filters. Remove a filter to see more." }));
    updateSummary();
    Preview.stop();
    schedulePick();
  }

  function starsEl(n) {
    return h("span", { class: "stars", "aria-label": n ? `${n} of 5 stars` : "Not rated" }, [1, 2, 3, 4, 5].map((i) => h("span", { class: i <= n ? "on" : "", text: "★" })));
  }

  function spriteFor(s) {
    const v = s.v;
    if (v.atlas === undefined) return "";
    const inAtlas = Math.min(PER_ATLAS, shaders.length - v.atlas * PER_ATLAS);
    const rows = Math.ceil(inAtlas / COLS);
    const col = v.cell % COLS, row = Math.floor(v.cell / COLS);
    return `background-image:url(atlas-${v.atlas}.jpg);background-size:${COLS * 100}% ${rows * 100}%;background-position:${(col / (COLS - 1)) * 100}% ${rows > 1 ? (row / (rows - 1)) * 100 : 0}%`;
  }

  function cardFor(s) {
    let c = cards.get(s.id);
    if (!c) {
      c = h("article", { class: "card", tabindex: "0", "data-id": s.id },
        h("div", { class: "thumb", style: spriteFor(s) },
          h("canvas", { hidden: true }),
          h("span", { class: `badge status s-${s.status}`, text: s.statusLabel, title: STATUS_HELP[s.status] }),
          s.musicLabel === "Music-driven" ? h("span", { class: "badge note", text: "Music", title: "Needs music to move" }) : null),
        h("div", { class: "meta" },
          h("h3", { class: "name", text: s.name, title: s.name }),
          h("div", { class: "sub" }, h("span", { class: "card-style", text: styleOf(s) }), h("span", { class: "rating" }, starsEl(0)))));
      c.addEventListener("click", () => openViewer(s));
      c.addEventListener("keydown", (e) => { if (e.key === "Enter") openViewer(s); });
      let timer = 0;
      c.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") timer = setTimeout(() => Preview.start(s, c), 280); });
      c.addEventListener("pointerleave", () => { clearTimeout(timer); Preview.stop(c); });
      cards.set(s.id, c);
    }
    paintRating(c, s);
    return c;
  }
  function paintRating(c, s) {
    c.querySelector(".rating").replaceChildren(starsEl(ratings[s.id]?.stars || 0));
    c.querySelector(".card-style").textContent = styleOf(s);
  }

  function updateSummary() {
    const counts = {};
    for (const s of shaders) counts[s.status] = (counts[s.status] || 0) + 1;
    const order = ["ok", "static", "flat", "blank", "error", "unknown"].filter((k) => counts[k]);
    $("#bar").replaceChildren(...order.map((k) => h("button", { type: "button", class: `s-${k}`, style: `flex:${counts[k]} 1 0`, title: `${STATUS[k]}: ${counts[k]}. ${STATUS_HELP[k]}`, "aria-label": `Filter by ${STATUS[k]}`, onclick: () => toggle("status", STATUS[k], true) })));
    $("#legend").replaceChildren(...order.map((k) => h("span", { title: STATUS_HELP[k] }, h("span", { class: `dot s-${k}` }), `${STATUS[k]} `, h("b", { text: counts[k] }))),
      h("span", {}, h("span", { class: "dot", style: "--c:var(--music)" }), "Music-driven ", h("b", { text: shaders.filter((s) => s.musicLabel === "Music-driven").length })));
    const rated = shaders.filter((s) => ratings[s.id]?.stars).length;
    $("#rated").textContent = `${rated} of ${shaders.length} rated`;
    $("#rated-meter").value = shaders.length ? rated / shaders.length : 0;
  }

  /* ------------------------------------------------------------ scenes: a shader with its input generators */

  // An effect reads one generator. A mask mixes two. The choices come from the settings.
  function loadSources(r, sc, s) {
    for (const g of [sc.a, sc.b]) if (g) r.disposeCompiled(g);
    sc.a = sc.b = null;
    sc.error = "";
    const take = (id) => {
      const g = id && byId.get(id);
      if (!g || g === s) return null;
      try { return r.compile(g); } catch (e) { sc.error = `${g.name} does not compile.`; return null; }
    };
    const set = store.settings;
    if (sc.type === "effect") sc.a = take(set.effectSource);
    else if (sc.type === "mask") { sc.a = take(set.maskA); sc.b = take(set.maskB); }
  }
  function buildScene(r, s) {
    const sc = { type: typeOf(s).toLowerCase(), main: r.compile(s), a: null, b: null, error: "" };
    try { loadSources(r, sc, s); } catch (e) { r.disposeCompiled(sc.main); throw e; }
    return sc;
  }
  function disposeScene(r, sc) {
    if (sc) for (const c of [sc.main, sc.a, sc.b]) if (c) r.disposeCompiled(c);
  }
  function resetScene(sc) {
    for (const c of [sc.main, sc.a, sc.b]) if (c) c.reset();
  }

  /* ------------------------------------------------------------ hover preview */

  // Touch screens have no hover: the card nearest the middle of the screen plays instead.
  const touch = matchMedia("(pointer: coarse)").matches;
  let pickTimer = 0;
  function schedulePick() {
    if (!touch) return;
    clearTimeout(pickTimer);
    pickTimer = setTimeout(() => {
      if (V.open) return;
      const box = $("#main").getBoundingClientRect();
      const top = Math.max(0, box.top), bottom = Math.min(innerHeight, box.bottom), mid = (top + bottom) / 2;
      let best = null, gap = Infinity;
      for (const c of $("#grid").children) {
        const b = c.getBoundingClientRect();
        if (b.bottom < top || b.top > bottom) continue;
        const d = Math.abs(b.top + b.height / 2 - mid);
        if (d < gap) { gap = d; best = c; }
      }
      if (best && best.dataset.id) Preview.start(byId.get(best.dataset.id), best);
    }, 250);
  }

  const Preview = {
    r: null, sc: null, raf: 0, card: null,
    start(s, card) {
      if (V.open || s.status === "error" || this.card === card) return;
      this.stop();
      try {
        if (!this.r || this.r.gl.isContextLost()) this.r = new ShaderLab.Renderer({ width: 320, height: 180 });
        this.sc = buildScene(this.r, s);
      } catch (e) { this.sc = null; return; }
      this.card = card;
      const cv = card.querySelector("canvas");
      cv.width = 320; cv.height = 180; cv.hidden = false;
      const ctx = cv.getContext("2d"), params = this.sc.main.defaults(), t0 = performance.now();
      let frame = 0;
      resetScene(this.sc);
      const loop = (now) => {
        this.r.scene(this.sc, { t: START_T + (now - t0) / 1000, dt: 1 / 60, frame: frame++, music: true, mouse: [0.5, 0.5], params });
        ctx.drawImage(this.r.canvas, 0, 0);
        this.raf = requestAnimationFrame(loop);
      };
      this.raf = requestAnimationFrame(loop);
    },
    stop() {
      cancelAnimationFrame(this.raf);
      if (this.sc) { disposeScene(this.r, this.sc); this.sc = null; }
      if (this.card) { this.card.querySelector("canvas").hidden = true; this.card = null; }
    },
  };

  /* ------------------------------------------------------------ viewer */

  const V = { open: false, idx: 0, shader: null, sc: null, c: null, r: null, playing: true, t: START_T, frame: 0, music: true, params: {}, mouse: [0.5, 0.5], raf: 0, last: 0, from: null };
  const meterKeys = [["bass", "bass"], ["mid", "mid"], ["highs", "highs"], ["level", "level"], ["kick", "kickEnv"]];

  function buildMeters() {
    $("#meters").replaceChildren(...meterKeys.map(([label, key]) => h("div", { class: "meter" }, label, h("span", {}, h("i", { "data-key": key })))));
  }
  function paintMeters() {
    const s = V.r.music.s;
    for (const i of document.querySelectorAll("#meters i")) i.style.transform = `scaleX(${Math.min(1, V.music ? s[i.dataset.key] : 0)})`;
  }

  function openViewer(s) {
    Preview.stop();
    V.open = true;
    V.from = cards.get(s.id);
    V.idx = Math.max(0, list.indexOf(s));
    $("#viewer").hidden = false;
    $("#viewer").scrollTop = 0;
    $("#viewer").focus();
    document.body.style.overflow = "hidden";
    show(s);
  }
  function closeViewer() {
    V.open = false;
    cancelAnimationFrame(V.raf);
    if (V.sc) { disposeScene(V.r, V.sc); V.sc = V.c = null; }
    $("#viewer").hidden = true;
    document.body.style.overflow = "";
    if (V.dirty) { V.dirty = false; refresh(); } else schedulePick();
    if (V.from) V.from.focus({ preventScroll: true });
  }
  function step(d) {
    if (!list.length) return;
    V.idx = (V.idx + d + list.length) % list.length;
    show(list[V.idx]);
  }
  function nextUnrated() {
    for (let i = 1; i <= list.length; i++) {
      const j = (V.idx + i) % list.length;
      if (!ratings[list[j].id]?.stars) { V.idx = j; show(list[j]); return; }
    }
  }

  function ensureRenderer() {
    const canvas = $("#vcanvas");
    if (V.r && !V.r.gl.isContextLost()) return true;
    try {
      let target = canvas;
      if (V.r) { target = canvas.cloneNode(false); canvas.replaceWith(target); }
      V.r = new ShaderLab.Renderer({ canvas: target, width: 960, height: 540 });
      V.r.setSize(...sizeFor($("#res").value));
      V.r.canvas.addEventListener("pointermove", (e) => {
        const b = V.r.canvas.getBoundingClientRect();
        V.mouse = [(e.clientX - b.left) / b.width, 1 - (e.clientY - b.top) / b.height];
        if (!V.playing) drawFrame();
      });
      return true;
    } catch (e) {
      stageMessage(String(e.message || e));
      return false;
    }
  }
  const sizeFor = (p) => [Math.round((Number(p) * 16) / 9), Number(p)];
  function stageMessage(text) {
    const m = $("#vmsg");
    m.hidden = !text;
    m.textContent = text || "";
  }

  function show(s) {
    V.shader = s;
    cancelAnimationFrame(V.raf);
    if (V.sc) { disposeScene(V.r, V.sc); V.sc = V.c = null; }
    renderSide(s);
    stageMessage("");
    if (!ensureRenderer()) return;
    try {
      V.sc = buildScene(V.r, s);
      V.c = V.sc.main;
    } catch (e) {
      stageMessage("This shader does not compile in WebGL2.");
      $("#params").previousElementSibling.textContent = "Compile log";
      $("#params").replaceChildren(h("pre", { class: "err", text: String(e.message || e) }));
      return;
    }
    V.params = V.c.defaults();
    for (const k of Object.keys(V.params)) if (Array.isArray(V.params[k])) V.params[k] = V.params[k].slice();
    V.t = START_T; V.frame = 0;
    resetScene(V.sc);
    buildParams();
    paintInputsNote();
    V.last = performance.now();
    V.raf = requestAnimationFrame(tick);
  }

  function drawFrame(dt = 1 / 60) {
    V.r.scene(V.sc, { t: V.t, dt, frame: V.frame++, music: V.music, mouse: V.mouse, params: V.params });
    paintMeters();
  }
  function tick(now) {
    const dt = Math.min(0.1, (now - V.last) / 1000);
    V.last = now;
    if (V.playing) { V.t += dt; drawFrame(dt); }
    V.raf = requestAnimationFrame(tick);
  }

  function rate(n) {
    const s = V.shader;
    const cur = ratings[s.id]?.stars || 0;
    store.save(s.id, { stars: cur === n ? 0 : n });
  }

  function renderSide(s) {
    const v = s.v;
    const flagText = { feedback: "Feedback buffer", multipass: "Several passes", "imported-image": "Reads an image file", shadertoy: "Shadertoy style", "broken-header": "Header did not parse" };
    const fact = (k, val) => [h("dt", { text: k }), h("dd", { text: val })];
    const facts = [];
    if (v.status) {
      facts.push(...fact("Result", STATUS[s.status]));
      if (v.mean !== undefined) {
        facts.push(...fact("Brightness", `${Math.round(v.mean * 100)}%`));
        facts.push(...fact("Motion", v.motion > 0.02 ? `moves (${(v.motion * 100).toFixed(1)}%)` : v.motion > 0.002 ? `slow (${(v.motion * 100).toFixed(2)}%)` : "none"));
        facts.push(...fact("Music", v.reactive > 0.01 ? `reacts (${(v.reactive * 100).toFixed(1)}%)` : "no reaction"));
        facts.push(...fact("Colour", s.look));
      }
    }
    facts.push(...fact("Code", `${s.lines} lines, ${s.fmt === "isf" ? "ISF" : "GLSL"}`));
    if (s.audio.length) facts.push(...fact("Music inputs", s.audio.join(", ")));
    const note = h("textarea", { id: "note", "aria-label": "Note", placeholder: "Note (optional)" });
    note.value = ratings[s.id]?.note || "";
    let t = 0;
    note.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => store.save(s.id, { note: note.value.trim() }), 500); });
    const dir = s.origin.slice(0, s.origin.lastIndexOf("/") + 1);
    $("#side").replaceChildren(...[
      h("div", { class: "v-head" }, h("div", {}, h("h2", { text: s.name }), h("p", { text: dir })), h("button", { class: "btn", type: "button", text: "Close", onclick: closeViewer })),
      h("div", { class: "tags" },
        h("span", { class: `tag status s-${s.status}`, text: STATUS[s.status], title: STATUS_HELP[s.status] }),
        s.musicLabel === "Music-driven" ? h("span", { class: "tag music", text: "Music-driven" }) : h("span", { class: "tag", text: "Ambient" }),
        h("span", { class: "tag", text: styleOf(s) }), h("span", { class: "tag", text: typeOf(s), title: TYPE_HELP[typeOf(s)] }), h("span", { class: "tag", text: s.group }),
        s.libStars !== undefined ? h("span", { class: "tag", text: `Library: ${s.libStars} stars` }) : null,
        s.featured ? h("span", { class: "tag", text: "Featured in library" }) : null,
        s.flags.filter((f) => flagText[f]).map((f) => h("span", { class: "tag", text: flagText[f] }))),
      s.desc ? h("p", { class: "desc", text: s.desc }) : null,
      s.credit ? h("p", { class: "credit", text: "Credit: " + s.credit }) : null,
      /^[0-9a-f]{24}$/.test(s.libId || "") ? h("p", { class: "credit" }, h("a", { href: "https://editor.isf.video/shaders/" + s.libId, target: "_blank", rel: "noopener", text: "Open in the ISF library" })) : null,
      h("div", { class: "rate" }, h("h3", { text: "Your rating" }),
        h("div", { class: "rate-stars", id: "rate-stars" }, [1, 2, 3, 4, 5].map((n) => h("button", { type: "button", "aria-label": `${n} star${n > 1 ? "s" : ""}`, text: "★", onclick: () => rate(n) }))),
        note, h("div", { class: "saved", id: "saved" })),
      inputsBox(s),
      tagEditor(s),
      h("div", {}, h("h3", { text: "Check" }), h("dl", { class: "facts" }, facts)),
      h("div", {}, h("h3", { text: "Settings" }), h("div", { class: "params", id: "params" })),
      s.also.length ? h("div", {}, h("h3", { text: "Same code also in" }), h("p", { class: "credit", text: s.also.join("\n"), style: "white-space:pre-wrap" })) : null,
      h("details", {}, h("summary", { text: "Show code" }), h("pre", { class: "code", text: s.src }))].filter(Boolean));
    paintStars();
  }
  function paintStars() {
    const s = V.shader;
    if (!s) return;
    const n = ratings[s.id]?.stars || 0;
    document.querySelectorAll("#rate-stars button").forEach((b, i) => b.classList.toggle("on", i < n));
    const saved = $("#saved");
    if (saved) saved.textContent = ratings[s.id] ? (store.shared ? "Saved to this page." : "Saved in this browser.") : "";
    paintTags();
  }

  // Effects and masks read generators. The choice stays for every effect and mask.
  function inputsBox(s) {
    const type = typeOf(s);
    if (type === "Generator") return null;
    const gens = shaders.filter((g) => g !== s && typeOf(g) === "Generator" && (g.status === "ok" || g.status === "static"));
    const bySource = new Map();
    for (const g of gens) bySource.set(g.source, [...(bySource.get(g.source) || []), g]);
    const pick = (key, label, help) => {
      const sel = h("select", { id: "src-" + key, class: "field", "aria-label": label },
        h("option", { value: "", text: "Built-in test picture" }),
        [...bySource].map(([source, items]) => h("optgroup", { label: source }, items.sort((a, b) => a.name.localeCompare(b.name)).map((g) => h("option", { value: g.id, text: g.name })))));
      sel.value = store.settings[key] && byId.has(store.settings[key]) ? store.settings[key] : "";
      sel.addEventListener("change", () => store.saveSettings({ [key]: sel.value }));
      return h("label", { class: "src-pick", for: sel.id }, h("span", { text: label }), sel, help ? h("small", { text: help }) : null);
    };
    return h("div", { class: "inputs" }, h("h3", { text: type === "Mask" ? "Mask sources" : "Effect input" }),
      type === "Mask" ? [pick("maskA", "Source A", "Shows where the mask is white."), pick("maskB", "Source B", "Shows where the mask is black.")] : pick("effectSource", "Generator", ""),
      h("p", { class: "credit", id: "inputs-note", text: "These choices stay for every " + type.toLowerCase() + "." }));
  }
  function paintInputsNote() {
    const note = $("#inputs-note");
    if (note && V.sc) note.textContent = V.sc.error || "These choices stay for every " + V.sc.type + ".";
  }
  // A new choice replaces only the generators. The shader keeps its time and settings.
  store.onSettings(() => {
    if (!V.open || !V.sc || V.sc.type === "generator") return;
    loadSources(V.r, V.sc, V.shader);
    for (const key of ["effectSource", "maskA", "maskB"]) { const el = $("#src-" + key); if (el) el.value = store.settings[key] || ""; }
    paintInputsNote();
    if (!V.playing) drawFrame();
  });

  // Tags and the style are the person's own. They live in the rating record.
  function tagEditor(s) {
    const input = h("input", { id: "tag-input", class: "field", list: "tag-suggest", maxlength: "24", placeholder: "Add a tag", "aria-label": "Add a tag" });
    const add = () => {
      const t = cleanTag(input.value);
      input.value = "";
      const cur = tagsOf(s);
      if (t && !cur.includes(t) && cur.length < MAX_TAGS) store.save(s.id, { tags: [...cur, t] });
    };
    input.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); } });
    const styles = [...new Set(shaders.map((x) => x.style))].sort();
    const pick = h("select", { id: "style-select", class: "field", "aria-label": "Style" }, h("option", { value: "", text: `Automatic (${s.style})` }), styles.map((x) => h("option", { value: x, text: x })));
    pick.addEventListener("change", () => store.save(s.id, { style: pick.value }));
    const kind = h("select", { id: "type-select", class: "field", "aria-label": "Type" }, h("option", { value: "", text: `Automatic (${s.autoType})` }), TYPES.map((x) => h("option", { value: x, text: x })));
    kind.addEventListener("change", () => store.save(s.id, { type: kind.value }));
    return h("div", { class: "tagbox" }, h("h3", { text: "Your tags" }), h("div", { class: "tags", id: "my-tags" }),
      h("div", { class: "tag-add" }, input, h("button", { class: "btn", type: "button", text: "Add", onclick: add })),
      h("label", { class: "style-pick", for: "style-select" }, h("span", { text: "Style" }), pick),
      h("label", { class: "style-pick", for: "type-select" }, h("span", { text: "Type" }), kind));
  }
  function paintTags() {
    const s = V.shader, box = $("#my-tags");
    if (!s || !box) return;
    const tags = tagsOf(s);
    box.replaceChildren(...(tags.length
      ? tags.map((t) => h("button", { class: "tag removable", type: "button", title: "Remove this tag", "aria-label": `Remove tag ${t}`, onclick: () => store.save(s.id, { tags: tagsOf(s).filter((x) => x !== t) }) }, t, h("i", { text: "×" })))
      : [h("span", { class: "credit", text: "No tags yet." })]));
    const pick = $("#style-select");
    if (pick) pick.value = ratings[s.id]?.style || "";
    const kind = $("#type-select");
    if (kind) kind.value = ratings[s.id]?.type || "";
  }

  function buildParams() {
    const root = $("#params");
    const rows = V.c.params.map((p) => {
      const out = h("output", {});
      const id = "p-" + p.name;
      let input, row;
      if (p.type === "float") {
        input = h("input", { type: "range", id, min: p.min, max: p.max, step: (p.max - p.min) / 400 || 0.01 });
        input.value = V.params[p.name];
        const show = () => { out.textContent = p.role && V.music ? "follows " + p.role : (+input.value).toFixed(3).replace(/\.?0+$/, ""); };
        input.addEventListener("input", () => { V.params[p.name] = Number(input.value); show(); if (!V.playing) drawFrame(); });
        show();
        row = h("div", { class: "param" + (p.role ? " follow" : ""), "data-role": p.role || "" }, h("label", { for: id, text: p.label }), out, input);
        row._sync = () => { input.disabled = !!(p.role && V.music); show(); };
        row._sync();
        return row;
      }
      if (p.type === "bool" || p.type === "event") {
        input = h("input", { type: "checkbox", id });
        input.checked = !!V.params[p.name];
        input.addEventListener("input", () => { V.params[p.name] = input.checked ? 1 : 0; if (!V.playing) drawFrame(); });
        return h("div", { class: "param" }, h("label", { for: id, text: p.label }), input);
      }
      if (p.type === "long") {
        const vals = p.values || [0, 1, 2, 3];
        input = h("select", { id }, vals.map((v, i) => h("option", { value: v, text: (p.labels && p.labels[i]) || v })));
        input.value = V.params[p.name];
        input.addEventListener("input", () => { V.params[p.name] = Number(input.value); if (!V.playing) drawFrame(); });
        return h("div", { class: "param" }, h("label", { for: id, text: p.label }), input);
      }
      if (p.type === "color") {
        const hex = (a) => "#" + a.slice(0, 3).map((x) => Math.round(Math.max(0, Math.min(1, x)) * 255).toString(16).padStart(2, "0")).join("");
        input = h("input", { type: "color", id });
        input.value = hex(V.params[p.name]);
        input.addEventListener("input", () => {
          const n = parseInt(input.value.slice(1), 16), a = V.params[p.name];
          V.params[p.name] = [(n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255, a[3] ?? 1];
          if (!V.playing) drawFrame();
        });
        return h("div", { class: "param" }, h("label", { for: id, text: p.label }), input);
      }
      if (p.type === "point2D") {
        const mk = (axis) => {
          const r = h("input", { type: "range", id: id + axis, min: 0, max: 1, step: 0.002, "aria-label": `${p.label} ${axis === 0 ? "X" : "Y"}` });
          r.value = V.params[p.name][axis];
          r.addEventListener("input", () => { V.params[p.name][axis] = Number(r.value); if (!V.playing) drawFrame(); });
          return r;
        };
        return h("div", { class: "param" }, h("label", { text: p.label }), h("span", {}), mk(0), mk(1));
      }
      return null;
    }).filter(Boolean);
    root.replaceChildren(...(rows.length ? rows : [h("p", { class: "credit", text: "This shader has no settings." })]));
    root._rows = rows;
  }

  /* ------------------------------------------------------------ viewer controls */

  function setPlaying(on) {
    V.playing = on;
    $("#play").textContent = on ? "Pause" : "Play";
    V.last = performance.now();
  }
  function setMusic(on) {
    V.music = on;
    const b = $("#music");
    b.setAttribute("aria-pressed", String(on));
    b.textContent = "Fake music: " + (on ? "on" : "off");
    (($("#params") || {})._rows || []).forEach((r) => r._sync && r._sync());
    if (V.c && !V.playing) drawFrame();
  }

  $("#play").addEventListener("click", () => setPlaying(!V.playing));
  $("#restart").addEventListener("click", () => { V.t = START_T; V.frame = 0; if (V.sc) resetScene(V.sc); });
  $("#music").addEventListener("click", () => setMusic(!V.music));
  $("#prev").addEventListener("click", () => step(-1));
  $("#next").addEventListener("click", () => step(1));
  $("#res").addEventListener("change", (e) => { if (V.r) { V.r.setSize(...sizeFor(e.target.value)); if (V.sc) { resetScene(V.sc); if (!V.playing) drawFrame(); } } });

  document.addEventListener("keydown", (e) => {
    const tag = e.target.tagName, type = e.target.type;
    const typing = tag === "TEXTAREA" || tag === "SELECT" || (tag === "INPUT" && !/^(range|checkbox|color|button)$/.test(type));
    const widgetKey = (tag === "INPUT" && /^(range|checkbox|color)$/.test(type) && /^(ArrowLeft|ArrowRight| )$/.test(e.key)) || (tag === "BUTTON" && (e.key === " " || e.key === "Enter"));
    if (!$("#sheet").hidden) { if (e.key === "Escape") $("#sheet").hidden = true; return; }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (!V.open) {
      if (e.key === "/" && !typing) { e.preventDefault(); $("#q").focus(); }
      return;
    }
    if (e.key === "Escape") { if (typing) e.target.blur(); else closeViewer(); return; }
    if (typing || widgetKey) return;
    if (e.key === "ArrowRight") step(1);
    else if (e.key === "ArrowLeft") step(-1);
    else if (/^[0-5]$/.test(e.key)) { e.preventDefault(); store.save(V.shader.id, { stars: Number(e.key) }); }
    else if (e.key === " ") { e.preventDefault(); setPlaying(!V.playing); }
    else if (e.key === "m" || e.key === "M") setMusic(!V.music);
    else if (e.key === "n" || e.key === "N") nextUnrated();
    else if (e.key === "t" || e.key === "T") { e.preventDefault(); const t = $("#tag-input"); if (t) t.focus(); }
  });

  /* ------------------------------------------------------------ export, verify, start */

  function openSheet() {
    const out = {};
    for (const s of shaders) if (ratings[s.id]) out[s.id] = { name: s.name, stars: ratings[s.id].stars || 0, note: ratings[s.id].note || "", tags: ratings[s.id].tags || [], style: ratings[s.id].style || "", type: ratings[s.id].type || "" };
    $("#sheet-text").value = JSON.stringify(out, null, 1);
    $("#sheet-note").textContent = `${Object.keys(out).length} rated shaders. ${store.shared ? "These also live in this page's database." : "They live in this browser only. Copy them to keep them."}`;
    $("#sheet").hidden = false;
  }
  $("#export").addEventListener("click", openSheet);
  $("#sheet-close").addEventListener("click", () => { $("#sheet").hidden = true; });
  $("#sheet-copy").addEventListener("click", async () => {
    const t = $("#sheet-text");
    try { await navigator.clipboard.writeText(t.value); $("#sheet-note").textContent = "Copied."; } catch (e) { t.select(); $("#sheet-note").textContent = "Copy was blocked. The text is selected: press Ctrl+C or Cmd+C."; }
  });

  let verifying = false;
  $("#verify").addEventListener("click", async () => {
    const btn = $("#verify"), note = $("#verify-note");
    if (verifying) { verifying = false; return; }
    verifying = true;
    btn.textContent = "Stop";
    Preview.stop();
    let r;
    try { r = new ShaderLab.Renderer({ width: 480, height: 270 }); } catch (e) { note.textContent = String(e.message); verifying = false; btn.textContent = "Verify here"; return; }
    const results = {};
    for (let i = 0; i < shaders.length && verifying; i++) {
      const s = shaders[i];
      if (r.gl.isContextLost()) r = new ShaderLab.Renderer({ width: 480, height: 270 });
      const res = ShaderLab.verifyOne(r, s);
      res.atlas = ver[s.id]?.atlas; res.cell = ver[s.id]?.cell;
      results[s.id] = res;
      if (i % 15 === 14) { note.textContent = `${i + 1} of ${shaders.length}`; await new Promise((ok) => setTimeout(ok, 0)); }
    }
    if (verifying) {
      ver = results; meta = { gpu: "this browser", date: new Date().toISOString() };
      shaders.forEach(enrich);
      cards.forEach((c, id) => { c.remove(); });
      cards.clear();
      buildFilters();
      refresh();
      note.textContent = "Checked in this browser.";
    } else note.textContent = "Stopped. Results were not applied.";
    verifying = false;
    btn.textContent = "Verify here";
  });

  $("#q").addEventListener("input", (e) => { filters.q = e.target.value.trim(); refresh(); });
  $("#sort").addEventListener("change", (e) => { sortMode = e.target.value; refresh(); });
  $("#toggle-filters").addEventListener("click", () => $("#filters").classList.toggle("open"));
  $("#main").addEventListener("click", () => $("#filters").classList.remove("open"));
  const onScroll = () => { if (touch) { Preview.stop(); schedulePick(); } };
  $("#main").addEventListener("scroll", onScroll, { passive: true });
  addEventListener("scroll", onScroll, { passive: true });

  let tagSig = null;
  const SUGGESTED = ["favorite", "maybe", "too busy", "loop"];
  // The tag filter and the tag suggestions follow the tags in use.
  function syncTags() {
    const used = new Set();
    for (const r of Object.values(ratings)) for (const t of r.tags || []) used.add(t);
    const sig = [...used].sort().join("\u0000");
    if (sig === tagSig) return false;
    tagSig = sig;
    buildFilters();
    $("#tag-suggest").replaceChildren(...[...new Set([...used, ...SUGGESTED])].sort().map((t) => h("option", { value: t })));
    return true;
  }

  store.onChange((ids) => {
    const rebuilt = syncTags();
    if (V.open && V.shader && V.sc && typeOf(V.shader).toLowerCase() !== V.sc.type) show(V.shader);
    if (ids) for (const id of ids) { const c = cards.get(id); if (c) paintRating(c, byId.get(id)); }
    else cards.forEach((c, id) => paintRating(c, byId.get(id)));
    paintStars();
    updateSummary();
    if (V.open) V.dirty = true; else refresh();
    if (rebuilt && V.open) V.dirty = true;
  });

  async function start() {
    buildMeters();
    const [sh, vr] = await Promise.all([
      fetch("shaders.json").then((r) => r.json()),
      fetch("verification.json").then((r) => r.json()).catch(() => ({})),
    ]);
    meta = vr._meta || {};
    delete vr._meta;
    ver = vr;
    shaders = sh;
    shaders.forEach((s, i) => {
      byId.set(s.id, s);
      s.index = i;
      s.hay = [s.name, s.credit, s.desc, s.cats.join(" "), s.style, s.group, s.source, s.origin].join(" ").toLowerCase();
      enrich(s);
    });
    const gpu = (meta.gpu || "").match(/Renderer: ([^,)]+)/);
    $("#lede").textContent = `${shaders.length} shaders from the Magic app and folders, the ISF library, Swift VJ and mmv-skills. Each one runs here on a fake 124 BPM groove, so music-driven shaders move. No sound plays.`;
    if (meta.date) $("#verify-note").textContent = `Checked ${new Date(meta.date).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}${gpu ? " on " + gpu[1] : ""}.`;
    if (!syncTags()) buildFilters();
    refresh();
    store.connect();
  }
  start().catch((e) => { $("#lede").textContent = "The shader list did not load: " + e.message; });
})();
