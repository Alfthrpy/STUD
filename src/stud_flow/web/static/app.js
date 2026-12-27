"use strict";
{
  /* Dua mode: server (URL /c/slug/konsep, data dari API) dan berkas tunggal (window.STUD_DATA, URL #konsep). */
  const FILE = window.STUD_DATA || null;
  const app = document.getElementById("app");
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const INTRO = "pengantar";
  const ICON = { next: "M3 12h17M13 5l7 7-7 7", back: "M21 12H4M11 5l-7 7 7 7", check: "M4 13l5 5L20 6" };
  const icon = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[n]}"/></svg>`;
  let course = null, timer = 0, slideAt = -1;

  /* ── Alamat ── */
  const place = () => {
    if (FILE) return { slug: FILE.slug, id: decodeURIComponent(location.hash.slice(1)) };
    const [, c, slug, id] = location.pathname.split("/");
    return c === "c" ? { slug, id: decodeURIComponent(id || "") } : {};
  };
  const href = id => FILE ? "#" + (id || "") : `/c/${course.slug}${id ? "/" + id : ""}`;
  const go = url => { history.pushState(null, "", url); return draw(true); };

  /* ── Sudah dibaca (di browser ini saja) ── */
  const key = () => "stud-read-" + course.slug;
  const readSet = () => { try { return new Set(JSON.parse(localStorage.getItem(key()) || "[]")); } catch { return new Set(); } };
  const setRead = (id, on) => {
    const s = readSet(); on ? s.add(id) : s.delete(id);
    try { localStorage.setItem(key(), JSON.stringify([...s])); } catch { /* mode privat */ }
  };

  /* ── Pohon dari graf ──
     Induk = prasyarat yang paling dekat ke akar, supaya pohon tetap pendek; prasyarat lain jadi cabang
     putus-putus. `order` adalah urutan belajar: prasyarat selalu mendahului, dan cabang yang sama berdekatan. */
  function buildTree(concepts) {
    const byId = new Map(concepts.map(c => [c.id, { ...c, kids: [] }]));
    const depth = new Map();
    const level = (id, path = new Set()) => {
      if (depth.has(id)) return depth.get(id);
      if (path.has(id)) return 0;
      path.add(id);
      const d = 1 + Math.max(0, ...byId.get(id).depends_on.filter(x => byId.has(x)).map(x => level(x, path)));
      path.delete(id);
      depth.set(id, d);
      return d;
    };
    const near = new Map();
    const steps = id => {
      if (!near.has(id)) {
        const deps = byId.get(id).deps;
        near.set(id, deps.length ? 1 + Math.min(...deps.map(steps)) : 1);
      }
      return near.get(id);
    };
    for (const n of byId.values()) n.deps = n.depends_on.filter(x => byId.has(x) && level(x) < level(n.id));
    const roots = [];
    for (const n of byId.values()) {
      const parent = [...n.deps].sort((a, b) => steps(a) - steps(b))[0];
      n.parent = parent || null;
      n.also = n.deps.filter(x => x !== parent);
      (parent ? byId.get(parent).kids : roots).push(n);
    }
    const size = n => (n.size = 1 + n.kids.reduce((s, k) => s + size(k), 0));
    roots.forEach(size);
    const order = [], seen = new Set();
    const walk = n => {
      if (seen.has(n.id)) return;
      seen.add(n.id);
      n.deps.forEach(x => walk(byId.get(x)));
      order.push(n);
      n.kids.forEach(walk);
    };
    roots.forEach(walk);
    return { roots, byId, order };
  }

  /* ── Tinta: satu warna per cabang, makin dalam makin terang ── */
  const INKS = ["#f0492b", "#f7b91c", "#3f8fe0", "#e77fae", "#1f9a78", "#a98be8", "#c98a3c"];
  const DARK = "#26102a", PALE = "#fff6ee";
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const hex = a => "#" + a.map(v => Math.round(v).toString(16).padStart(2, "0")).join("");
  const lum = h => rgb(h).map(v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4).reduce((s, v, i) => s + v * [.2126, .7152, .0722][i], 0);
  const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + .05) / (y + .05); };
  function paint(tree) {
    let k = 0;
    const give = (n, ink, d) => {
      n.color = hex(rgb(ink).map(v => v + (255 - v) * Math.min(.42, d * .13)));
      n.on = contrast(n.color, DARK) >= contrast(n.color, PALE) ? DARK : PALE;
      n.kids.forEach(c => give(c, ink, d + 1));
    };
    /* Kalau hanya ada satu akar, warna dibagi di percabangan pertama */
    if (tree.roots.length === 1 && tree.roots[0].kids.length > 1) {
      const top = tree.roots[0];
      give(top, INKS[k++], 0);
      top.kids.forEach(c => give(c, INKS[k++ % INKS.length], 0));
    } else tree.roots.forEach(n => give(n, INKS[k++ % INKS.length], 0));
    return tree;
  }
  const inkVars = n => `--c:${n.color};--on:${n.on}`;

  /* ── Geometri pita: batang setinggi layar, terbelah menurut jumlah daun ── */
  const depthOf = n => 1 + Math.max(0, ...n.kids.map(depthOf));
  const leavesOf = n => n.kids.length ? n.kids.reduce((s, k) => s + leavesOf(k), 0) : 1;
  function ribbons({ roots }, W, H, rootW, minLeaf, scale = 1) {
    const cols = Math.max(...roots.map(depthOf)), colW = (W - rootW) / cols;
    const bend = Math.min(90 * scale, colW * .36);
    const gapAt = d => [34, 20, 12][d] * scale || 8 * scale;
    let gaps = 0, total = 0;
    const count = (list, d) => { gaps += gapAt(d) * (list.length - 1); list.forEach(n => (n.kids.length ? count(n.kids, d + 1) : total++)); };
    count(roots, 0);
    const u = Math.max(minLeaf, (H - gaps) / total);
    H = Math.max(H, u * total + gaps);
    const place = (list, top, d) => {  /* kembalikan tinggi yang dipakai */
      let y = top;
      list.forEach((n, i) => {
        if (i) y += gapAt(d);
        const used = n.kids.length ? place(n.kids, y, d + 1) : u;
        n.t = leavesOf(n) * u;
        n.y = y + used / 2 - n.t / 2;
        n.x = rootW + d * colW;
        n.w = n.kids.length ? colW : W - n.x;
        y += used;
      });
      return y - top;
    };
    place(roots, 0, 0);
    const out = [];
    const trace = (list, from, height, x) => {
      const sum = list.reduce((s, n) => s + n.t, 0);
      let y = from;
      for (const n of list) {
        const h = height * n.t / sum, m = x + bend / 2, a = x - .6, b = x + bend, e = n.x + n.w + .6;
        out.push([n, `M${a} ${y}C${m} ${y} ${m} ${n.y} ${b} ${n.y}H${e}V${n.y + n.t}H${b}C${m} ${n.y + n.t} ${m} ${y + h} ${a} ${y + h}Z`]);
        trace(n.kids, n.y, n.t, n.x + n.w);
        y += h;
      }
    };
    trace(roots, 0, H, rootW);
    return { H, bend, paths: out };
  }

  /* Huruf dibesarkan, dan dilebarkan atau dirapatkan, sampai pas di kotaknya */
  function fit(el, w, h, max, min = 15) {
    let best = [min, 62, 0];
    el.style.width = w + "px";
    for (const wide of [125, 105, 88, 74, 62]) {
      el.style.fontStretch = wide + "%";
      let lo = min, hi = max;
      while (hi - lo > .75) {
        const mid = (lo + hi) / 2;
        el.style.fontSize = mid + "px";
        el.scrollWidth <= w + 1 && el.offsetHeight <= h ? lo = mid : hi = mid;
      }
      const score = lo * (wide / 100) ** .45;
      if (score > best[2]) best = [lo, wide, score];
    }
    el.style.fontSize = best[0] + "px";
    el.style.fontStretch = best[1] + "%";
    el.style.width = "";
    return best[0];
  }

  /* ── Kepingan ── */
  const bar = (up, extra = "") => `<header class="bar">${FILE ? "" : '<a class="brand" href="/" data-go>STUD</a>'}${up}<div class="gap"></div>${extra}</header>`;
  const stateLine = () => {
    if (course.status === "done") return "";
    const ready = course.concepts.filter(c => c.ready).length;
    if (course.status === "failed") return `<div class="state"><span>Penulisan terhenti. ${esc(course.message)}</span>${FILE ? "" : '<button id="resume">Lanjutkan</button>'}</div>`;
    return `<div class="state" role="status">${course.status === "queued" ? "Menunggu giliran." : !course.concepts.length ? "Sedang memecah mata kuliah menjadi konsep. Biasanya beberapa menit."
      : `${ready} dari ${course.concepts.length} konsep sudah ditulis. Cabang yang berwarna penuh sudah bisa dibaca.`}</div>`;
  };
  const mark = (n, read) => read.has(n.id) ? `${icon("check")}<span class="sr">sudah dibaca</span>` : n.ready ? "" : '<span class="sr">belum ditulis</span>';
  const blocks = (list, read, now) => list.map(n => `<div class="block ${n.ready ? "" : "wait"}" style="${inkVars(n)}"><a data-go data-id="${esc(n.id)}" href="${esc(href(n.id))}" ${n.id === now ? 'aria-current="page"' : ""}><span class="name">${esc(n.name)}</span>${mark(n, read)}</a>${n.kids.length ? `<div class="kids">${blocks(n.kids, read, now)}</div>` : ""}</div>`).join("");
  const observe = (el, fn) => {
    let w = el.clientWidth;
    drawTree.ro?.disconnect();
    drawTree.ro = new ResizeObserver(() => { if (el.isConnected && el.clientWidth !== w) { w = el.clientWidth; fn(); } });
    drawTree.ro.observe(el);
  };

  /* ── Halaman pohon ── */
  function drawTree() {
    const tree = paint(buildTree(course.concepts)), read = readSet();
    const done = tree.order.filter(n => read.has(n.id)).length;
    const start = tree.order.find(n => n.ready && !read.has(n.id));
    const trunk = `<section class="trunk"><div class="fit"><h1>${esc(course.name)}</h1></div><div>
      ${tree.order.length ? `<p>${done ? `${done} dari ${tree.order.length} konsep sudah dibaca` : `${tree.order.length} konsep`}</p>` : ""}
      ${start ? `<a data-go data-id="${esc(start.id)}" href="${esc(href(start.id))}">${done ? "Lanjut ke" : "Mulai dari"} ${esc(start.name)} ${icon("next")}</a>` : ""}</div></section>`;
    app.innerHTML = bar("", (course.intro.length ? `<a data-go href="${esc(href(INTRO))}">Pengantar</a>` : "")
      + (FILE || course.status !== "done" ? "" : `<a class="wide" href="/api/courses/${course.slug}/export">Unduh</a>`))
      + stateLine() + '<div class="tree" id="tree"></div>';
    const el = document.getElementById("tree");
    const lay = () => layoutTree(el, tree, trunk, read);
    lay();
    observe(el, lay);
    document.getElementById("resume")?.addEventListener("click", resume);
  }

  function layoutTree(el, tree, trunk, read) {
    const W = el.clientWidth, { roots, order, byId } = tree;
    const rootW = Math.max(260, W * .27), cols = roots.length ? Math.max(...roots.map(depthOf)) : 1;
    if (W < 820 || (W - rootW) / cols < 165) {
      el.className = "tree stack";
      el.style.height = "";
      el.style.background = "";
      el.innerHTML = trunk.replace('class="trunk"', 'class="trunk" style="background:var(--trunk)"') + blocks(roots, read);
      const box = el.querySelector(".trunk .fit"), h = el.querySelector("h1");
      fit(h, box.clientWidth, 320, Math.min(110, W * .2), 30);
      return;
    }
    el.className = "tree";
    const view = Math.max(520, innerHeight - el.getBoundingClientRect().top - scrollY);
    const g = roots.length ? ribbons(tree, W, view, rootW, 58) : { H: view, paths: [] };
    el.style.height = g.H + "px";
    el.innerHTML = `<svg aria-hidden="true"><rect width="${rootW}" height="${g.H}" style="fill:var(--trunk)"/>${g.paths.map(([n, d]) => `<path data-id="${esc(n.id)}" d="${d}" style="fill:${n.ready ? n.color : `color-mix(in oklab, ${n.color} 24%, var(--bg))`}"/>`).join("")}</svg>${trunk}
      ${order.map(n => `<a class="band" data-go data-id="${esc(n.id)}" href="${esc(href(n.id))}" style="left:${n.x + g.bend * .6}px;top:${n.y}px;width:${n.w - g.bend * .6}px;height:${n.t}px;color:${n.ready ? n.on : "var(--ink)"}"><span class="name">${esc(n.name)}</span></a>`).join("")}`;
    const t = el.querySelector(".trunk"), box = t.querySelector(".fit");
    t.style.width = rootW + "px";
    /* Batang tetap terbaca walau pohonnya lebih tinggi dari layar */
    if (g.H > view + 40) t.style.bottom = g.H - view + "px";
    fit(t.querySelector("h1"), box.clientWidth, box.clientHeight, 120, 26);

    const els = new Map([...el.querySelectorAll(".band")].map(e => [e.dataset.id, e]));
    for (const n of order) {
      const e = els.get(n.id), name = e.firstElementChild, inner = n.w - g.bend * .6 - 22 - (read.has(n.id) ? 36 : 0);
      const roomy = !n.kids.length && inner > 470;
      const w = roomy ? Math.min(330, inner * .4) : inner;
      const size = fit(name, w, n.t - 14, Math.min(76, 24 + n.t * .16));
      name.style.maxWidth = w + "px";
      if (roomy && n.core_truth) {
        name.style.width = w + "px";
        name.insertAdjacentHTML("afterend", `<span class="truth" style="-webkit-line-clamp:${Math.max(1, Math.floor((n.t - 10) / 21.2))}">${esc(n.core_truth)}</span>`);
      }
      e.insertAdjacentHTML("beforeend", mark(n, read));
    }
    /* Sorot satu konsep bersama prasyarat dan lanjutannya */
    const paths = [...el.querySelectorAll("path[data-id]")];
    const focus = id => {
      el.classList.toggle("focus", !!id);
      const on = new Set(id ? [id, ...byId.get(id).deps, ...order.filter(n => n.deps.includes(id)).map(n => n.id)] : []);
      [...els.values(), ...paths].forEach(e => e.classList.toggle("on", on.has(e.dataset.id)));
    };
    els.forEach((e, id) => {
      e.onpointerenter = ev => ev.pointerType === "mouse" && focus(id);
      e.onpointerleave = e.onblur = () => focus(null);
      e.onfocus = () => e.matches(":focus-visible") && focus(id);
    });
  }

  /* Pita yang diklik melebar menjadi pembuka halaman materi */
  async function expand(a) {
    const n = a.dataset.id && course && !matchMedia("(prefers-reduced-motion: reduce)").matches && a.closest(".tree, .next");
    if (!n) return;
    const r = a.getBoundingClientRect(), c = paint(buildTree(course.concepts)).byId.get(a.dataset.id);
    const d = document.createElement("div");
    d.className = "expand";
    d.style.background = c.color;
    document.body.append(d);
    const top = document.querySelector(".bar")?.offsetHeight || 0;
    const box = (x, y, w, h) => ({ left: x + "px", top: y + "px", width: w + "px", height: h + "px" });
    await d.animate([box(r.left, r.top, r.width, r.height), box(0, top, innerWidth, innerHeight - top)], { duration: 340, easing: "cubic-bezier(.2,.9,.2,1)", fill: "forwards" }).finished.catch(() => {});
    return () => d.animate([{ clipPath: "inset(0)" }, { clipPath: "inset(0 0 100% 0)" }], { duration: 300, easing: "cubic-bezier(.3,0,.1,1)", fill: "forwards" }).finished.finally(() => d.remove());
  }

  /* ── Halaman materi ── */
  /* Susunan dipilih dari isi: tabel selebar halaman, langkah di kolom kanan, gambar/kode di samping teks,
     bagian risiko jadi satu bidang gelap, sisanya judul di margin dan teks di kolom baca. */
  const kindOf = s => s.comparison ? "table-k" : s.type === "disasters" && !s.code && !s.mermaid && !s.image ? "flood" : s.steps.length ? "steps-k" : s.code || s.mermaid || s.image ? "media" : "prose";
  const points = s => s.body.length ? `<ul class="points">${s.body.map(b => `<li>${b}</li>`).join("")}</ul>` : "";
  const table = c => `<div class="table"><table><thead><tr>${c.columns.map(x => `<th scope="col">${x}</th>`).join("")}</tr></thead><tbody>${c.rows.map(r => `<tr>${r.map((x, i) => i ? `<td>${x}</td>` : `<th scope="row">${x}</th>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  function figure(s) {
    let out = "";
    if (s.code) out += `<figure class="fig"><pre tabindex="0"><code>${esc(s.code)}</code></pre></figure>`;
    if (s.mermaid) out += `<figure class="fig" data-mermaid="${esc(s.mermaid)}"><div class="canvas"></div>${s.mermaid_caption ? `<figcaption>${esc(s.mermaid_caption)}</figcaption>` : ""}</figure>`;
    else if (s.image) out += `<figure class="fig"><img src="${esc(s.image.url)}" alt="${esc(s.image.caption)}" loading="lazy"><figcaption>${esc([s.image.caption, s.image.credit].filter(Boolean).join(". "))}</figcaption></figure>`;
    return out;
  }
  function sources(s, refs) {
    const used = refs.filter(r => s.sources.includes(r.id));
    if (!used.length) return "";
    return `<p>Sumber: ${[...new Set(used.map(r => {
      const t = esc(r.title + (r.locator ? ` (${r.locator})` : ""));
      return /^https?:\/\//.test(r.url) ? `<a href="${esc(r.url)}" target="_blank" rel="noopener">${t}</a>` : t;
    }))].join("; ")}</p>`;
  }
  function section(s, refs) {
    const kind = kindOf(s), src = sources(s, refs);
    const tinted = kind === "media" && !s.code ? " tinted" : "";
    return `<section class="sec ${kind}${tinted}"><div class="in"><h2>${s.title}</h2>
      <div class="txt">${s.explanation ? `<p class="lead">${s.explanation}</p>` : ""}${s.steps.length ? `<ol class="steps">${s.steps.map(x => `<li><span>${x}</span></li>`).join("")}</ol>` : ""}${points(s)}</div>
      ${s.comparison ? table(s.comparison) : ""}${figure(s)}
      ${s.example ? `<aside class="ex"><h3>Contoh</h3><p>${s.example}</p></aside>` : ""}
      ${src || s.note ? `<div class="foot">${src}${s.note ? `<details><summary>Catatan pengajar</summary><p>${s.note}</p></details>` : ""}</div>` : ""}</div></section>`;
  }
  const quizHtml = q => q.length ? `<section class="sec quiz"><div class="in"><h2>Uji pemahamanmu</h2><div class="qs">${q.map((x, i) => `<fieldset data-q="${i}"><legend>${x.question}</legend>${x.options.map((o, j) => `<button class="opt" data-o="${j}"><b>${"ABCDEF"[j]}</b><span>${o}</span></button>`).join("")}<p class="why" role="status"></p></fieldset>`).join("")}</div></div></section>` : "";

  function drawLesson(id) {
    const tree = paint(buildTree(course.concepts)), read = readSet();
    const intro = id === INTRO, c = tree.byId.get(id);
    if (!intro && !c) return notice("Konsep tidak ditemukan", "Mungkin namanya berubah.", href(""), "Kembali ke pohon");
    const i = tree.order.findIndex(n => n.id === id), next = tree.order.slice(i + 1).find(n => n.ready);
    const needs = intro ? [] : c.deps.map(x => tree.byId.get(x));
    const list = intro ? course.intro : c.sections;
    const title = intro ? course.name : c.name;
    const plain = !intro && !list.length ? `<section class="sec prose"><div class="in"><h2>Materi ini belum ditulis</h2><div class="txt"><p class="lead">${esc(c.why)}</p></div></div></section>` : "";
    app.innerHTML = `<div style="${intro ? "--c:var(--trunk);--on:var(--on-trunk)" : inkVars(c)}">` + bar(`<a class="up" data-go href="${esc(href(""))}">${icon("back")}<span>${esc(intro ? "Pohon konsep" : course.name)}</span></a>`,
      list.length ? '<button id="present" class="wide">Presentasi</button>' : "")
      + `<header class="open"><h1>${esc(title)}</h1><div class="under"><p class="truth">${esc(intro ? course.description : c.core_truth || c.description)}</p>
      ${needs.length ? `<p class="needs">Lebih mudah kalau sudah paham ${needs.map(n => `<a data-go href="${esc(href(n.id))}">${esc(n.name)}</a>`).join(", ")}</p>` : ""}</div></header>
      <div class="body"><nav class="rail" aria-label="Konsep">${blocks(tree.roots, read, id)}</nav>
      <article class="lesson" ${intro ? 'style="--c:#f7b91c;--on:#26102a"' : ""}>${plain}${list.map(s => section(s, intro ? [] : c.references)).join("")}${intro ? "" : quizHtml(c.quiz)}
      ${!intro && list.length ? `<div class="after"><button id="mark" aria-pressed="${read.has(id)}"></button></div>` : ""}</article></div>
      <a class="next" data-go data-next ${next ? `data-id="${esc(next.id)}"` : ""} href="${esc(href(next?.id || ""))}" style="${next ? inkVars(next) : "--c:var(--trunk);--on:var(--on-trunk)"}"><p>${next ? "Lanjut ke" : "Selesai. Kembali ke"} ${icon("next")}</p><strong>${esc(next ? next.name : "Pohon konsep")}</strong></a></div>`;

    const size = () => {
      const h = app.querySelector(".open h1"), s = app.querySelector(".next strong");
      const w = h.parentElement.clientWidth - 2 * parseFloat(getComputedStyle(h.parentElement).paddingLeft);
      fit(h, w, innerHeight * .4, Math.min(260, w * .3), 34);
      fit(s, w, innerHeight * .26, Math.min(150, w * .2), 30);
    };
    size();
    observe(app.querySelector(".open"), size);
    const m = app.querySelector("#mark");
    const label = () => { const on = readSet().has(id); m.innerHTML = on ? `${icon("check")} Sudah dibaca` : "Tandai sudah dibaca"; m.setAttribute("aria-pressed", on); };
    if (m) { label(); m.onclick = () => { setRead(id, !readSet().has(id)); label(); }; }
    if (!intro && list.length) app.querySelector("[data-next]").addEventListener("click", () => setRead(id, true));
    app.querySelector("#present")?.addEventListener("click", () => present(0));
    app.querySelectorAll(".quiz fieldset").forEach(f => f.addEventListener("click", e => {
      const b = e.target.closest(".opt"); if (!b || b.disabled) return;
      const q = c.quiz[f.dataset.q], right = +b.dataset.o === q.answer;
      f.querySelectorAll(".opt").forEach(o => { o.disabled = true; if (+o.dataset.o === q.answer) o.classList.add("right"); });
      if (!right) b.classList.add("wrong");
      f.querySelector(".why").innerHTML = `<b>${right ? "Benar." : "Belum tepat."}</b> ${q.explanation}`;
    }));
    const now = app.querySelector(".rail [aria-current]"), rail = app.querySelector(".rail");
    if (now && now.offsetTop > rail.clientHeight * .7) rail.scrollTop = now.offsetTop - rail.clientHeight / 2;
    diagrams();
  }

  /* ── Mermaid: dimuat hanya bila perlu; diagram lebar mengambil selebar halaman ── */
  let mermaidReady;
  const loadMermaid = () => mermaidReady ||= new Promise((ok, no) => {
    const s = document.createElement("script");
    s.src = "https://cdn.jsdelivr.net/npm/mermaid@11.12.0/dist/mermaid.min.js";
    s.onload = () => ok(window.mermaid);
    s.onerror = () => { mermaidReady = null; no(new Error("mermaid")); };
    document.head.append(s);
  });
  async function diagrams() {
    const figs = [...app.querySelectorAll("[data-mermaid]")];
    if (!figs.length) return;
    const dark = matchMedia("(prefers-color-scheme: dark)").matches;
    const lesson = getComputedStyle(app.querySelector(".lesson"));
    const c = lesson.getPropertyValue("--c").trim(), on = lesson.getPropertyValue("--on").trim(), ink = dark ? "#f6eef6" : DARK;
    let m;
    try {
      [m] = await Promise.all([loadMermaid(), document.fonts.load("600 16px Archivo")]);
      m.initialize({
        startOnLoad: false, securityLevel: "strict", theme: "base", flowchart: { curve: "basis" },
        themeVariables: { darkMode: dark, background: "transparent", primaryColor: c, primaryTextColor: on, primaryBorderColor: c, secondaryColor: dark ? "#44204b" : "#ffffff",
          tertiaryColor: dark ? "#2a1530" : "#ffffff", secondaryTextColor: ink, tertiaryTextColor: ink, lineColor: ink, textColor: ink, titleColor: ink, edgeLabelBackground: dark ? "#160a19" : "#ffffff",
          noteBkgColor: dark ? "#44204b" : "#ffffff", noteTextColor: ink, actorTextColor: on, signalTextColor: ink, fontFamily: "Archivo, Arial, sans-serif", fontSize: "17px" },
      });
    } catch { figs.forEach(f => f.remove()); return; }
    for (const [i, f] of figs.entries()) {
      const id = `m${Date.now()}${i}`;
      try {
        const { svg } = await m.render(id, f.dataset.mermaid);
        if (!f.isConnected) return;
        const box = f.querySelector(".canvas");
        box.innerHTML = svg;
        const el = box.querySelector("svg"), v = el.viewBox.baseVal;
        el.style.maxWidth = Math.min(v.width * 1.25, 1240) + "px";
        el.style.minWidth = Math.min(v.width * .75, 900) + "px";  /* tetap terbaca di HP; kotaknya bisa digeser */
        if (v.height > 700 && v.width < 500) el.style.maxHeight = "700px";
        if (v.width / v.height > 1.6 || v.width > 760) f.closest(".media")?.classList.replace("media", "wide");
      } catch {
        document.getElementById("d" + id)?.remove();
        f.remove();  /* teks tetap lengkap tanpa diagram */
      }
    }
  }

  /* ── Mode presentasi ── */
  function present(n) {
    const slides = [...app.querySelectorAll(".open, .lesson > .sec")];
    if (n >= slides.length) n = slides.length - 1;
    slides.forEach((s, i) => s.classList.toggle("now", i === n));
    slideAt = n;
    document.body.classList.toggle("present", n >= 0);
    let nav = document.querySelector(".present-nav");
    if (n < 0) { nav?.remove(); return; }
    if (!nav) {
      nav = document.createElement("div");
      nav.className = "present-nav";
      nav.innerHTML = `<button data-s="-1" aria-label="Sebelumnya">${icon("back")}</button><span></span><button data-s="1" aria-label="Berikutnya">${icon("next")}</button><button data-s="0">Tutup</button>`;
      nav.onclick = e => { const b = e.target.closest("button"); if (b) present(b.dataset.s === "0" ? -1 : Math.max(0, slideAt + +b.dataset.s)); };
      document.body.append(nav);
    }
    nav.querySelector("span").textContent = `${n + 1} / ${slides.length}`;
    scrollTo(0, 0);
  }
  addEventListener("keydown", e => {
    if (slideAt < 0 || e.target.closest?.(".opt, input, textarea")) return;
    if (["ArrowRight", "PageDown"].includes(e.key)) { e.preventDefault(); present(slideAt + 1); }
    if (["ArrowLeft", "PageUp"].includes(e.key)) { e.preventDefault(); present(Math.max(0, slideAt - 1)); }
    if (e.key === "Escape") present(-1);
  });

  /* ── Halaman utama ── */
  async function drawHome() {
    const [list, config] = await Promise.all([api("/api/courses"), api("/api/config")]);
    const state = c => c.status === "failed" ? "Terhenti, bisa dilanjutkan" : c.status === "queued" ? "Menunggu giliran" : c.status === "running" ? (c.total ? `Sedang ditulis, ${c.ready} dari ${c.total} konsep siap` : "Sedang dipecah menjadi konsep") : `${c.total} konsep`;
    const form = `<form id="new"><label class="big" for="name">Mau belajar</label><input id="name" required minlength="3" maxlength="120" autocomplete="off" placeholder="apa?">
      <div class="rest ${config.needs_token ? "tok" : ""}"><label>Yang perlu dibahas<textarea id="desc" rows="1" maxlength="2000" placeholder="Boleh dikosongkan"></textarea></label>
      <label>Bahasa<select id="lang"><option>Bahasa Indonesia</option><option>English</option></select></label>
      <label>Jumlah konsep<select id="max"><option value="6">Paling banyak 6</option><option value="12">Paling banyak 12</option><option value="0">Sebanyak perlunya</option></select></label>
      ${config.needs_token ? '<label>Token admin<input id="token" type="password" autocomplete="current-password" required></label>' : ""}
      <button class="go">Buat pohonnya</button></div><p class="err" id="err" role="alert" hidden></p></form>`;
    app.innerHTML = bar("") + `<section class="ask">${config.can_create ? form : '<h1 class="big">Mau belajar apa?</h1>'}</section>
      <nav class="wood" aria-label="Pohon yang sudah ada">${list.map((c, i) => `<a data-go href="/c/${esc(c.slug)}"><div class="cap"><h2>${esc(c.name)}</h2><p>${state(c)}</p></div><div class="mini" data-i="${i}"></div></a>`).join("") || '<p class="none">Belum ada pohon. Ketik topik di atas untuk membuat yang pertama.</p>'}</nav>`;
    const minis = () => app.querySelectorAll(".mini").forEach(el => {
      const c = list[el.dataset.i], w = el.clientWidth, h = el.clientHeight;
      if (!c.edges.length) return;
      const ready = new Set(c.ready_ids), tree = paint(buildTree(c.edges.map(([id, depends_on]) => ({ id, depends_on }))));
      const g = ribbons(tree, w, h, 0, 1, .55);
      el.innerHTML = `<svg viewBox="0 0 ${w} ${g.H}" preserveAspectRatio="none" aria-hidden="true">${g.paths.map(([n, d]) => `<path d="${d}" style="fill:${ready.has(n.id) ? n.color : `color-mix(in oklab, ${n.color} 24%, var(--bg))`}"/>`).join("")}</svg>`;
    });
    minis();
    observe(app.querySelector(".wood"), minis);
    document.getElementById("new")?.addEventListener("submit", async e => {
      e.preventDefault();
      const v = id => document.getElementById(id)?.value.trim() || "", err = document.getElementById("err"), b = e.target.querySelector(".go");
      b.disabled = true; err.hidden = true;
      try {
        const { slug } = await api("/api/courses", { course_name: v("name"), course_description: v("desc"), course_language: v("lang"), max_concepts: +v("max") }, v("token"));
        go("/c/" + slug);
      } catch (x) { err.textContent = x.message; err.hidden = false; b.disabled = false; }
    });
    if (list.some(c => ["queued", "running"].includes(c.status))) timer = setTimeout(() => {
      if (!document.activeElement?.closest("#new") && !document.getElementById("name")?.value) draw();
    }, 8000);
  }

  /* ── Data ── */
  async function api(url, body, token) {
    const r = await fetch(url, body ? { method: "POST", headers: { "Content-Type": "application/json", ...(token ? { "X-Admin-Token": token } : {}) }, body: JSON.stringify(body) } : {});
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw Object.assign(new Error(typeof data.detail === "string" ? data.detail : "Isian belum sesuai. Periksa lagi formulirnya."), { status: r.status });
    return data;
  }
  async function resume() {
    const { needs_token } = await api("/api/config");
    const token = needs_token ? prompt("Token admin") : "";
    if (needs_token && !token) return;
    try { await api(`/api/courses/${course.slug}/resume`, {}, token); draw(); } catch (e) { alert(e.message); }
  }
  const notice = (title, text, url, label) => { app.innerHTML = `<div class="notice"><h1>${esc(title)}</h1><p>${esc(text)}</p><p style="margin-top:20px"><a data-go href="${esc(url)}">${esc(label)}</a></p></div>`; };

  function poll() {
    if (FILE || !["queued", "running"].includes(course.status)) return;
    timer = setTimeout(async () => {
      const { id } = place(), old = course;
      try { course = await api("/api/courses/" + old.slug); } catch { return poll(); }
      const ready = c => c.concepts.find(x => x.id === id)?.ready;
      const same = id ? !!ready(old) === !!ready(course) || slideAt >= 0 : old.updated_at === course.updated_at;
      if (same) return poll();
      const y = scrollY; render(); scrollTo(0, y);
    }, 5000);
  }
  function render() {
    clearTimeout(timer);
    drawTree.ro?.disconnect();
    const { id } = place();
    const name = id === INTRO ? "Pengantar" : course.concepts.find(c => c.id === id)?.name;
    document.title = name ? `${name} · ${course.name}` : course.name;
    id ? drawLesson(id) : drawTree();
    poll();
  }
  async function draw(moved = false) {
    clearTimeout(timer);
    present(-1);
    const { slug } = place();
    try {
      if (!slug) { course = null; document.title = "STUD"; await drawHome(); }
      else {
        if (FILE) course = FILE;
        else if (!moved || course?.slug !== slug || course.status !== "done") course = await api("/api/courses/" + slug);
        render();
      }
    } catch (e) {
      notice(e.status === 404 ? "Pohon ini tidak ada" : "Tidak bisa memuat", e.status === 404 ? "Periksa lagi alamatnya." : e.message, FILE ? "#" : "/", "Ke halaman utama");
    }
    if (moved) { scrollTo(0, 0); app.focus({ preventScroll: true }); }
  }

  document.addEventListener("click", async e => {
    const c = e.target.closest(".concept-link");
    const a = c ? { href: href(c.dataset.concept) } : e.target.closest("a[data-go]");
    if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    if (c) return go(a.href);
    const reveal = await expand(a);
    await go(a.getAttribute("href"));
    reveal?.();
  });
  addEventListener("popstate", () => draw(true));
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => course && slideAt < 0 && render());
  document.fonts.load("800 40px Archivo").finally(() => draw());
}
