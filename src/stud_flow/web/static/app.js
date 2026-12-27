"use strict";
{
  /* Tiga mode: server (URL /c/slug/konsep, data dari API), satu mata kuliah dalam satu berkas (URL #konsep),
     dan seluruh katalog dalam satu berkas (URL #slug atau #slug--konsep). */
  const FILE = window.STUD_DATA || null, SHELF = FILE?.courses ? FILE : null;
  const app = document.getElementById("app");
  const $ = (s, el = document) => el.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const rich = s => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  const ICON = { check: "M4 13l5 5L20 6", x: "M5 5l14 14M19 5L5 19", plus: "M12 5v14M5 12h14", minus: "M5 12h14", fit: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5", book: "M12 6v14M12 6c-2-2-5-2-9-2v14c4 0 7 0 9 2 2-2 5-2 9-2V4c-4 0-7 0-9 2z" };
  const icon = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[n]}"/></svg>`;
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const phone = matchMedia("(max-width: 899px)");
  let course = null, tree = null, timer = 0;

  /* ── Maskot: simpul yang hidup, dengan tunas di kepala ──
     Bagian yang bergerak diberi kelas (m-…) dan dianimasikan di CSS per suasana hati. */
  const face = (mood = "idle") => {
    const D = "#1a1b20", closed = mood === "happy", look = { think: [3, -5], read: [0, 6], oops: [0, 2] }[mood] || [0, 1];
    const eye = x => closed ? `<path d="M${x - 11} 58q11-17 22 0" fill="none" stroke="${D}" stroke-width="6.5"/>`
      : `<ellipse cx="${x}" cy="56" rx="12.5" ry="14" fill="#fff"/><g transform="translate(${look})"><g class="pupil"><circle cx="${x}" cy="56" r="7" fill="${D}"/><circle cx="${x + 2.6}" cy="53" r="2.4" fill="#fff"/></g></g>`;
    const mouth = {
      happy: `<path d="M45 68h30q-1 19-15 19T45 68z" fill="${D}" stroke="${D}" stroke-width="3"/><path d="M52 82q8-8 16 0-8 8-16 0z" fill="#ff7b6b"/>`,
      wave: `<path d="M48 70h24q-1 14-12 14T48 70z" fill="${D}" stroke="${D}" stroke-width="3"/><path d="M54 80q6-5 12 0-6 5-12 0z" fill="#ff7b6b"/>`,
      oops: `<path d="M50 80q10-10 20 0" fill="none" stroke="${D}" stroke-width="5"/>`,
      think: `<path d="M53 77q7-4 13 1" fill="none" stroke="${D}" stroke-width="5"/>`,
    }[mood] || `<path d="M50 73q10 9 20 0" fill="none" stroke="${D}" stroke-width="5"/>`;
    const brow = { oops: "M29 38l16-5M91 38l-16-5", think: "M31 37l17 2M71 32q10-6 18 0" }[mood];
    const up = ["M17 66Q3 58 6 40", "M103 66q14-8 11-26"], down = ["M17 68Q5 74 8 86", "M103 68q12 6 9 18"];
    const [L, R] = { happy: up, wave: [down[0], up[1]], oops: ["M17 66Q2 48 24 38", "M103 66q15-18-7-28"], think: [down[0], "M104 72q4 20-26 15"], read: ["M17 70q4 22 26 22", "M103 70q-4 22-26 22"] }[mood] || down;
    const book = mood === "read" ? '<g class="m-book"><path d="M60 88q-14-8-29-4v20q15-4 29 4 14-8 29-4V84q-15-4-29 4z" fill="#f3f3f5"/><path d="M60 88v20" stroke="#b4b7c2" stroke-width="3"/><path class="m-page" d="M60 88q10-6 24-4v20q-14-2-24 4z" fill="#fff"/></g>' : "";
    return `<svg class="face m-${mood}" viewBox="0 0 120 118" aria-hidden="true" stroke-linecap="round" stroke-linejoin="round"><ellipse class="m-shadow" cx="60" cy="112" rx="32" ry="4.5"/><g class="m-all"><path class="m-limb" d="M46 90v17h-6M74 90v17h6"/><g class="m-torso">
      <g class="m-sprout"><path d="M60 34C59 22 62 16 70 11" fill="none" class="m-stem"/><path d="M60 25c-3-12-14-15-21-12 1 9 10 16 21 12z" fill="#5ee0b5"/><circle cx="71" cy="10" r="7.5" fill="#5cc0ff"/></g>
      <rect class="m-side" x="14" y="37" width="92" height="62" rx="27"/><rect class="m-skin" x="14" y="30" width="92" height="62" rx="27"/><path d="M27 48q5-10 16-11" fill="none" stroke="#fff" stroke-opacity=".55" stroke-width="5"/>
      <ellipse class="m-cheek" cx="27" cy="72" rx="7" ry="4.2"/><ellipse class="m-cheek" cx="93" cy="72" rx="7" ry="4.2"/>
      <g class="m-lid">${eye(42)}${eye(78)}</g>${brow ? `<path d="${brow}" fill="none" stroke="${D}" stroke-width="5"/>` : ""}${mouth}</g>
      <path class="m-limb m-l" d="${L}"/><path class="m-limb m-r" d="${R}"/>${book}</g></svg>`;
  };
  /* Mata mengikuti penunjuk */
  let gaze = 0;
  addEventListener("pointermove", e => {
    if (gaze || calm.matches || e.pointerType === "touch") return;
    gaze = requestAnimationFrame(() => {
      gaze = 0;
      for (const p of document.querySelectorAll(".pupil")) {
        const b = p.closest("svg").getBoundingClientRect(), dx = e.clientX - b.left - b.width / 2, dy = e.clientY - b.top - b.height / 2, d = Math.hypot(dx, dy) || 1, m = Math.min(4.5, d / 40);
        p.style.transform = `translate(${dx / d * m}px,${dy / d * m}px)`;
      }
    });
  }, { passive: true });
  /* Loncatan melengkung dengan ancang-ancang dan pendaratan; `from` relatif terhadap posisi akhir */
  const hop = (el, [dx, dy], { delay = 0, high = 70, ms = 720 } = {}) => {
    if (calm.matches) return Promise.resolve();
    const at = (x, y, sx = 1, sy = 1) => `translate(${x}px,${y}px) scale(${sx},${sy})`, keys = [{ transform: at(dx, dy), offset: 0 }, { transform: at(dx, dy + 5, 1.16, .8), offset: .16 }];
    for (let i = 1; i <= 10; i++) { const t = i / 10, s = 1 + .13 * Math.sin(Math.PI * t); keys.push({ transform: at(dx * (1 - t), dy * (1 - t) - high * 4 * t * (1 - t), 2 - s, s), offset: .16 + .62 * t }); }
    keys.push({ transform: at(0, 4, 1.18, .78), offset: .86 }, { transform: at(0, -3, .96, 1.05), offset: .94 }, { transform: at(0, 0), offset: 1 });
    return el.animate(keys, { duration: ms, delay, fill: "backwards" }).finished.catch(() => {});
  };

  /* ── Alamat ── */
  const place = () => {
    if (SHELF) { const [slug, id] = decodeURIComponent(location.hash.slice(1)).split("--"); return slug === "cara-kerja" ? { page: slug } : { slug, id: id || "" }; }
    if (FILE) return { slug: FILE.slug, id: decodeURIComponent(location.hash.slice(1)) };
    const [, c, slug, id] = location.pathname.split("/");
    if (c === "cara-kerja") return { page: c };
    return c === "c" ? { slug, id: decodeURIComponent(id || "") } : {};
  };
  const home = SHELF ? "#" : "/", how = SHELF ? "#cara-kerja" : "/cara-kerja", courseUrl = slug => SHELF ? "#" + slug : "/c/" + slug;
  const href = id => SHELF ? `#${course.slug}${id ? "--" + id : ""}` : FILE ? "#" + encodeURIComponent(id || "") : `/c/${course.slug}${id ? "/" + encodeURIComponent(id) : ""}`;
  /* Di berkas tunggal, perubahan hash sendiri yang memicu popstate */
  const go = url => { if (FILE) return void (location.hash = url.slice(1)); history.pushState(null, "", url); return draw(); };

  /* ── Konsep yang sudah selesai (di browser ini saja) ── */
  const key = slug => "stud-read-" + slug;
  const doneSet = (slug = course.slug) => { try { return new Set(JSON.parse(localStorage.getItem(key(slug)) || "[]")); } catch { return new Set(); } };
  const setDone = id => { try { localStorage.setItem(key(course.slug), JSON.stringify([...doneSet().add(id)])); } catch { /* mode privat */ } };

  /* ── Pohon dari graf ──
     Induk = prasyarat yang paling dekat ke akar, supaya pohon tetap pendek.
     `order` adalah urutan belajar: prasyarat selalu mendahului, dan cabang yang sama berdekatan. */
  const INKS = ["#5cc0ff", "#ffc93c", "#ff93c9", "#5ee0b5", "#b9a2ff", "#ff9f5a"];
  function buildTree(concepts) {
    const byId = new Map(concepts.map(c => [c.id, { ...c, kids: [] }]));
    const depth = new Map(), near = new Map();
    const level = (id, path = new Set()) => {
      if (depth.has(id)) return depth.get(id);
      if (path.has(id)) return 0;
      path.add(id);
      const d = Math.max(-1, ...byId.get(id).depends_on.filter(x => byId.has(x)).map(x => level(x, path))) + 1;
      path.delete(id);
      depth.set(id, d);
      return d;
    };
    for (const id of byId.keys()) level(id);
    for (const n of byId.values()) n.deps = n.depends_on.filter(x => byId.has(x) && level(x) < level(n.id));
    const steps = id => {
      if (!near.has(id)) { const d = byId.get(id).deps; near.set(id, d.length ? 1 + Math.min(...d.map(steps)) : 1); }
      return near.get(id);
    };
    const roots = [];
    for (const n of byId.values()) {
      const parent = byId.get([...n.deps].sort((a, b) => steps(a) - steps(b))[0]);
      n.parent = parent || null;
      (parent ? parent.kids : roots).push(n);
    }
    const order = [], seen = new Set();
    const walk = n => {
      if (seen.has(n.id)) return;
      seen.add(n.id);
      n.deps.forEach(x => walk(byId.get(x)));
      order.push(n);
      n.kids.forEach(walk);
    };
    roots.forEach(walk);
    /* Satu tinta per cabang; kalau akarnya cuma satu, dibagi di percabangan pertama */
    let k = 0;
    const paint = (n, ink) => { n.ink = ink; n.kids.forEach(c => paint(c, ink)); };
    for (const r of roots) {
      if (roots.length === 1 && r.kids.length > 1) { r.ink = INKS[k++]; r.kids.forEach(c => paint(c, INKS[k++ % INKS.length])); }
      else paint(r, INKS[k++ % INKS.length]);
    }
    return { roots, byId, order };
  }

  /* Mendatar: kolom = kedalaman. `n.h` tinggi simpul; mengisi x dan y (tengah). */
  function layoutWide(roots, x0, w, gapX, gapY) {
    let y = 0;
    const put = (n, x) => {
      n.x = x;
      if (!n.kids.length) { n.y = y + n.h / 2; y += n.h + gapY; return; }
      n.kids.forEach(c => put(c, x + w + gapX));
      n.y = Math.max((n.kids[0].y + n.kids.at(-1).y) / 2, n.h / 2);
      y = Math.max(y, n.y + n.h / 2 + gapY);
    };
    roots.forEach(r => { put(r, x0); y += gapY * .6; });
    return y - gapY * 1.6;
  }
  const curve = (x1, y1, x2, y2) => { const m = (x1 + x2) / 2; return `M${x1} ${y1}C${m} ${y1} ${m} ${y2} ${x2} ${y2}`; };

  /* ── Kanvas ── */
  const view = { x: 0, y: 0, k: 1 };
  let size = { w: 0, h: 0 };
  const shown = { x: 0, y: 0, k: 1 }, speed = { x: 0, y: 0, k: 0 };
  let raf = 0;
  function paint() {
    const world = $(".world"), c = $(".canvas");
    if (!world) return;
    world.style.transform = `translate(${shown.x}px,${shown.y}px) scale(${shown.k})`;
    c.style.setProperty("--px", shown.x + "px"); c.style.setProperty("--py", shown.y + "px"); c.style.setProperty("--dot", 26 * shown.k + "px");
  }
  /* Hentikan kamera di tempatnya sekarang, misalnya saat kanvas dipegang */
  const halt = () => { if (raf) { cancelAnimationFrame(raf); raf = 0; Object.assign(view, shown); } speed.x = speed.y = speed.k = 0; };
  /* `view` adalah tujuan kamera, `shown` posisinya sekarang; `glide` = kejar dengan pegas */
  function apply(glide) {
    const c = $(".canvas");
    if (!c) return;
    const W = c.clientWidth, H = c.clientHeight, m = 90;
    view.x = Math.min(W - m, Math.max(m - size.w * view.k, view.x));
    view.y = Math.min(H - m, Math.max(m - size.h * view.k, view.y));
    if (!glide || calm.matches) { cancelAnimationFrame(raf); raf = 0; speed.x = speed.y = speed.k = 0; Object.assign(shown, view); return paint(); }
    if (raf) return;
    let last = performance.now();
    const step = now => {
      let busy = false;
      for (let left = Math.min(.05, (now - last) / 1000); left > 0; left -= .008) {
        const dt = Math.min(left, .008);
        for (const a of ["x", "y", "k"]) { speed[a] += ((view[a] - shown[a]) * 90 - speed[a] * 18) * dt; shown[a] += speed[a] * dt; }
      }
      last = now;
      for (const [a, e] of [["x", .3], ["y", .3], ["k", .0005]]) busy ||= Math.abs(view[a] - shown[a]) > e || Math.abs(speed[a]) > e * 20;
      if (!busy) { Object.assign(shown, view); speed.x = speed.y = speed.k = 0; }
      raf = busy && c.isConnected ? requestAnimationFrame(step) : 0;
      paint();
    };
    raf = requestAnimationFrame(step);
  }
  function zoom(f, px, py, glide) {
    const k = Math.min(1.8, Math.max(.3, view.k * f)), r = k / view.k;
    view.x = px - (px - view.x) * r; view.y = py - (py - view.y) * r; view.k = k;
    apply(glide);
  }
  /* Tampilkan semuanya; kalau jadi terlalu kecil, dekati konsep `id` saja */
  function frame(id, glide, whole) {
    const c = $(".canvas"), W = c.clientWidth, H = c.clientHeight, pad = phone.matches ? 20 : 60, top = 76;
    const all = Math.min((W - pad * 2) / size.w, (H - top - 60) / size.h, 1.15), n = tree.byId.get(id);
    if (phone.matches && !whole) {
      view.k = Math.min(1, (W - pad * 2) / size.w); view.x = pad;
      view.y = n && (n.y * view.k + top > H * .66) ? Math.max(H * .45 - n.y * view.k, H - 90 - size.h * view.k) : top;
    } else if (whole || all >= .72 || !n) {
      view.k = Math.max(.3, all); view.x = (W - size.w * view.k) / 2; view.y = Math.max(top, (H - size.h * view.k) / 2);
    } else {
      view.k = .9; view.x = W * .42 - (n.x + n.w / 2) * view.k; view.y = H / 2 - n.y * view.k;
    }
    apply(glide);
  }
  const nextUp = () => { const d = doneSet(); return tree.order.find(n => n.ready && !d.has(n.id)); };

  function layCanvas() {
    const small = phone.matches, world = $(".world"), h1 = $("h1", world), C = $(".canvas");
    const w = small ? Math.min(250, C.clientWidth - 150) : 196;
    h1.style.width = (small ? C.clientWidth - 40 : 250) + "px";
    const els = new Map([...world.querySelectorAll(".node")].map(a => [a.dataset.id, a]));
    for (const n of tree.order) { const a = els.get(n.id); a.style.width = w + "px"; n.w = w; n.h = a.offsetHeight; }
    const lines = [];
    const path = (n, d, from) => lines.push(`<path class="base" pathLength="1" style="--i:${tree.order.indexOf(n)}" d="${d}"/><path class="lit" pathLength="1" data-from="${esc(from?.id ?? "")}" style="--c:${n.ink}" d="${d}"/>`);
    if (small) {
      /* Bertingkat ke bawah: selalu muat selebar layar */
      const deep = n => 1 + Math.max(0, ...n.kids.map(deep));
      const step = Math.min(42, (C.clientWidth - 40 - w) / Math.max(1, Math.max(1, ...tree.roots.map(deep)) - 1));
      let y = h1.offsetHeight + 54;
      const put = (n, d) => {
        n.x = d * step; n.y = y + n.h / 2; y += n.h + 46;
        n.kids.forEach(k => put(k, d + 1));
        n.kids.forEach(k => { const x = n.x + Math.min(18, step / 2); path(k, `M${x} ${n.y + n.h / 2}V${k.y - 12}Q${x} ${k.y} ${x + 12} ${k.y}H${k.x + 4}`, n); });
      };
      tree.roots.forEach(r => { put(r, 0); y += 12; });
      h1.style.transform = "none";
      size = { w: C.clientWidth - 40, h: y };
    } else {
      const x0 = 250 + 84, H = Math.max(layoutWide(tree.roots, x0, w, 74, 42), h1.offsetHeight), mid = H / 2;
      tree.roots.forEach(r => path(r, curve(262, mid, r.x, r.y), null));
      for (const n of tree.order) for (const k of n.kids) path(k, curve(n.x + w, n.y, k.x, k.y), n);
      h1.style.transform = `translateY(${mid - h1.offsetHeight / 2}px)`;
      size = { w: Math.max(250, ...tree.order.map(n => n.x + w)), h: H };
    }
    for (const n of tree.order) { const a = els.get(n.id); a.style.left = n.x + "px"; a.style.top = n.y - n.h / 2 + "px"; }
    $(".edges", world).innerHTML = lines.join("");
  }

  /* Status tiap simpul; `justDone` memicu lompatan kecil dan cabang yang menyala */
  function refresh(justDone) {
    const done = doneSet(), next = nextUp(), { id } = place(), stood = tree.byId.get($(".node.next")?.dataset.id);
    for (const a of app.querySelectorAll(".node")) {
      const n = tree.byId.get(a.dataset.id), isDone = done.has(n.id), isNext = n === next;
      a.className = `node ${isDone ? "done" : isNext ? "next" : n.ready ? "" : "wait"} ${n.id === id ? "sel" : ""} ${n.id === justDone ? "pop" : ""}`;
      a.innerHTML = `${isNext ? face() : ""}<b>${isDone ? icon("check") : ""}<span>${esc(n.name)}</span><span class="sr">${isDone ? "selesai" : isNext ? "berikutnya" : n.ready ? "" : "belum ditulis"}</span></b>`;
      n.id === id ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
    }
    app.querySelectorAll(".lit").forEach(p => p.classList.toggle("on", !p.dataset.from || done.has(p.dataset.from)));
    if (justDone && next && stood && stood !== next) {
      const a = $(".node.next"), to = n => [n.x, n.y - n.h / 2], [x1, y1] = to(stood), [x2, y2] = to(next);
      a.classList.add("fly");
      $("b", a).animate([{ background: "var(--up)", color: "var(--text)" }, {}], { duration: 260, delay: calm.matches ? 0 : 1130, fill: "backwards" });
      hop($(".face", a), [x1 - x2, y1 - y2], { delay: 520, high: 60 + Math.hypot(x1 - x2, y1 - y2) * .22, ms: 860 }).then(() => a.classList.remove("fly"));
    }
    const count = tree.order.filter(n => done.has(n.id)).length;
    $(".world small").textContent = !tree.order.length ? "" : count === tree.order.length ? "Semua konsep selesai" : count ? `${count} dari ${tree.order.length} konsep selesai` : `${tree.order.length} konsep`;
  }

  const stateLine = () => {
    const say = (text, more = "") => `<div class="state" role="status"><span>${text}</span>${more}</div>`;
    if (course.status === "done" || course.status === "rejected") return "";
    if (course.status === "failed") return say(`Penulisan terhenti. ${esc(course.message)}`, me.admin ? '<button id="resume">Lanjutkan</button>' : "");
    const ready = course.concepts.filter(c => c.ready).length;
    return course.concepts.length ? say(`${ready} dari ${course.concepts.length} materi sudah jadi. Yang garisnya putus-putus masih ditulis.`) : "";
  };
  /* Belum ada pohonnya: maskot yang menemani */
  const waiting = () => {
    if (course.concepts.length) return "";
    const [mood, text] = {
      rejected: ["oops", course.message || "Coba topik lain."], failed: ["oops", "Prosesnya terhenti sebelum sempat jadi. Jatahmu tidak terpakai."],
      queued: ["idle", "Menunggu giliran. Masih ada peta lain yang sedang ditulis."],
    }[course.status] || ["read", "Lagi memecah topik ini jadi konsep. Seluruh materinya siap sekitar 10 sampai 20 menit lagi. Boleh ditinggal, alamat ini tetap sama."];
    return `<div class="brew">${face(mood)}<p role="status">${esc(text)}</p></div>`;
  };

  function drawCourse(grow) {
    tree = buildTree(course.concepts);
    app.innerHTML = `<div class="course"><section class="canvas" aria-label="Peta konsep">
      <div class="float tl">${FILE && !SHELF ? "" : `<a class="tool" href="${home}" data-go>STUD</a>`}</div>
      <div class="float tr">${FILE || course.status !== "done" ? "" : `<a class="tool" href="/api/courses/${course.slug}/export">Unduh</a>`}${me.admin && !FILE && course.status === "done" ? '<button class="tool" id="hide">Sembunyikan</button>' : ""}</div>
      <div class="world ${grow ? "grow" : ""}"><svg class="edges"></svg><h1>${esc(course.name)}<small></small></h1>${tree.order.map(n => `<a class="node" data-go data-id="${esc(n.id)}" href="${esc(href(n.id))}" style="--c:${n.ink};--i:${tree.order.indexOf(n)}"><b>${esc(n.name)}</b></a>`).join("")}</div>
      <div class="float br"><button class="tool" data-z="1.3" aria-label="Perbesar">${icon("plus")}</button><button class="tool" data-z=".77" aria-label="Perkecil">${icon("minus")}</button><button class="tool" data-z="0" aria-label="Lihat semua">${icon("fit")}</button></div>
      ${stateLine()}${waiting()}</section><aside class="panel" aria-label="Materi"></aside></div>`;
    refresh();
    layCanvas();
    refresh();
    bindCanvas($(".canvas"));
    $("#resume")?.addEventListener("click", () => adminDo("resume"));
    $("#hide")?.addEventListener("click", () => confirm("Tarik peta ini dari katalog?") && adminDo("hide", home));
    const world = $(".world");
    setTimeout(() => world.classList.remove("grow"), 1100 + tree.order.length * 75);
  }

  function bindCanvas(c) {
    const touch = new Map();
    let moved = 0, fling = [0, 0], when = 0, W = c.clientWidth, H = c.clientHeight;
    const at = e => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    c.addEventListener("pointerdown", e => { if (e.button || e.target.closest(".float, .state")) return; if (!touch.size) moved = 0; halt(); fling = [0, 0]; when = e.timeStamp; touch.set(e.pointerId, at(e)); });
    addEventListener("pointermove", c._move = e => {
      if (!c.isConnected) return removeEventListener("pointermove", c._move);
      const a = touch.get(e.pointerId);
      if (!a) return;
      const b = at(e), other = [...touch].find(([id]) => id !== e.pointerId)?.[1];
      moved += Math.hypot(b[0] - a[0], b[1] - a[1]);
      touch.set(e.pointerId, b);
      if (moved < 7) return;
      c.classList.add("drag");
      if (other) {
        const d = p => Math.hypot(p[0] - other[0], p[1] - other[1]) || 1;
        view.x += (b[0] - a[0]) / 2; view.y += (b[1] - a[1]) / 2;
        zoom(d(b) / d(a), (b[0] + other[0]) / 2, (b[1] + other[1]) / 2);
      } else {
        const dt = Math.max(1, e.timeStamp - when), mix = Math.min(1, dt / 60);
        fling = [0, 1].map(i => fling[i] * (1 - mix) + (b[i] - a[i]) / dt * mix);
        view.x += b[0] - a[0]; view.y += b[1] - a[1]; apply();
      }
      when = e.timeStamp;
    });
    const up = e => {
      if (!touch.delete(e.pointerId) || touch.size) return;
      c.classList.remove("drag");
      if (moved < 7 || e.timeStamp - when > 60 || Math.hypot(...fling) < .25) return;
      /* Dilempar: kamera meluncur ke tujuan yang diperkirakan dari kecepatan jari */
      const m = Math.min(1, 1.6 / Math.hypot(...fling)), [vx, vy] = fling.map(v => v * m);
      speed.x = vx * 1000; speed.y = vy * 1000; view.x += vx * 170; view.y += vy * 170; apply(true);
    };
    addEventListener("pointerup", up); addEventListener("pointercancel", up);
    c.addEventListener("dragstart", e => e.preventDefault());
    c.addEventListener("click", e => { if (moved >= 7) { e.preventDefault(); e.stopPropagation(); moved = 0; } }, true);
    c.addEventListener("wheel", e => {
      e.preventDefault(); halt();
      if (e.ctrlKey || e.metaKey) return zoom(Math.exp(-e.deltaY * .01), ...at(e));
      view.x -= e.shiftKey ? e.deltaY : e.deltaX; view.y -= e.shiftKey ? 0 : e.deltaY; apply();
    }, { passive: false });
    c.addEventListener("click", e => {
      const b = e.target.closest("[data-z]");
      if (b) +b.dataset.z ? zoom(+b.dataset.z, c.clientWidth / 2, c.clientHeight / 2, true) : frame(null, true, true);
    });
    c.addEventListener("focusin", e => {  /* Tab ke simpul di luar layar */
      const a = e.target.closest(".node");
      if (!a?.matches(":focus-visible")) return;
      const r = a.getBoundingClientRect(), q = c.getBoundingClientRect(), n = tree.byId.get(a.dataset.id);
      if (r.left < q.left || r.right > q.right || r.top < q.top + 60 || r.bottom > q.bottom) { view.x = c.clientWidth / 2 - (n.x + n.w / 2) * view.k; view.y = c.clientHeight / 2 - n.y * view.k; apply(true); }
    });
    let wait = 0, small = phone.matches;
    new ResizeObserver((_, ro) => {
      if (!c.isConnected) return ro.disconnect();
      if (c.clientWidth === W && c.clientHeight === H) return;
      c.inert = !!run;
      const wide = c.clientWidth !== W;
      W = c.clientWidth; H = c.clientHeight;
      clearTimeout(wait);
      wait = setTimeout(() => {
        if (small !== phone.matches || (small && wide)) { small = phone.matches; layCanvas(); refresh(); }
        frame(place().id || nextUp()?.id, true);
      }, 60);
    }).observe(c);
  }

  /* ── Materi: satu kartu per layar ── */
  const shuffle = a => { a = [...a]; for (let i = a.length - 1; i > 0; i--) { const j = Math.random() * (i + 1) | 0; [a[i], a[j]] = [a[j], a[i]]; } return a; };
  const num = v => v.toLocaleString("id-ID", { maximumFractionDigits: 2 });
  let run = null;  /* { n, queue, at, first, right, card, frame, state } */

  function openLesson(id, glide) {
    const n = tree.byId.get(id), panel = $(".panel"), from = app.querySelector(`.node[data-id="${CSS.escape(id)}"]`)?.getBoundingClientRect();
    if (run?.n.id === id && run.n.ready && $(".sheet")) return;
    panel.style.setProperty("--ink", n.ink);
    const terms = n.ready && n.terms || [];
    panel.innerHTML = `<div class="sheet ${terms.length ? "" : "bare"}" style="--c:${n.ink}"><div class="top"><button class="x" data-close aria-label="Kembali ke peta">${icon("x")}</button><div class="track" role="progressbar" aria-label="${esc(n.name)}" aria-valuemin="0" aria-valuemax="100"><i></i></div>${terms.length ? `<button class="x books" data-book aria-label="Glosarium">${icon("book")}</button>` : ""}</div><div class="stage"></div>${terms.length ? `<section class="side gl" aria-label="Glosarium">${glossary(terms)}</section>` : ""}<div class="foot"></div>${terms.length ? `<dialog class="book gl">${glossary(terms)}<button class="btn" data-shut>Tutup</button></dialog>` : ""}</div>`;
    run = { n, queue: [...(n.why ? [{ type: "intro", title: n.name, text: n.description }] : []), ...n.cards], at: 0, ask: 0, hit: 0 };
    if (glide && from && !phone.matches && !calm.matches && !$(".course").classList.contains("open")) {  /* simpulnya membesar jadi halaman */
      const at = `at ${from.left + from.width / 2}px ${from.top + from.height / 2}px`;
      panel.animate([{ clipPath: `circle(30px ${at})` }, { clipPath: `circle(${Math.hypot(innerWidth, innerHeight)}px ${at})` }], { duration: 520, easing: "cubic-bezier(.5, 0, .2, 1)" });
    }
    if (n.ready) return showCard();
    run.n = { ...n, ready: false };
    $(".stage").innerHTML = `<div class="card in end">${face("read")}<h2 tabindex="-1">${esc(n.name)}</h2><p>${course.status === "failed" ? "Materi ini belum sempat ditulis." : "Materinya masih ditulis. Halaman ini terbuka sendiri kalau sudah jadi."}</p></div>`;
    $(".foot").innerHTML = '<button class="btn quiet" data-close>Kembali ke peta</button>';
  }

  /* Kartu pembuka: simpulnya sendiri yang jadi panggung */
  const ART = {
    why: '<svg viewBox="0 0 56 56" aria-hidden="true"><rect class="a-drop" x="17" y="4" width="22" height="13" rx="4"/><rect class="a-drop two" x="11" y="20" width="34" height="13" rx="4"/><rect class="hot" x="4" y="36" width="48" height="15" rx="5"/></svg>',
    uses: '<svg viewBox="0 0 56 56" aria-hidden="true"><g class="a-spin"><circle class="teeth" cx="28" cy="28" r="21"/><circle class="hot" cx="28" cy="28" r="17"/><circle class="hole" cx="28" cy="28" r="7"/></g></svg>',
    pitfall: '<svg viewBox="0 0 56 56" aria-hidden="true"><g class="a-split"><path class="hot" d="M9 14h20l-6 10 7 7-8 12H9a5 5 0 0 1-5-5V19a5 5 0 0 1 5-5z"/><path class="hot right" d="M35 14h12a5 5 0 0 1 5 5v19a5 5 0 0 1-5 5H28l8-12-7-7z"/></g></svg>',
  };
  function cover(n) {
    const done = doneSet(), near = (list, side) => list.length ? `<ul class="${side}">${list.slice(0, 3).map(x => `<li>${done.has(x.id) ? icon("check") : ""}${esc(x.name)}</li>`).join("")}</ul>` : "";
    const before = n.depends_on.map(id => tree.byId.get(id)).filter(Boolean), after = tree.order.filter(x => x.depends_on.includes(n.id));
    return `<div class="card in t-intro"><div class="spot"><svg class="ties" aria-hidden="true"></svg>${near(before, "from")}<div class="core">${face("wave")}<h2 tabindex="-1">${rich(n.name)}</h2></div>${near(after, "to")}</div>
      <p class="lead">${rich(n.description)}</p>
      <ul class="three">${[["why", "Kenapa wajib paham"], ["uses", "Kepakai di mana"], ["pitfall", "Kalau salah paham"]].filter(([k]) => n[k]).map(([k, t]) => `<li class="${k}">${ART[k]}<div><h3>${t}</h3><p>${rich(n[k])}</p></div></li>`).join("")}</ul></div>`;
  }
  function laySpot() {
    const box = $(".spot"), core = $(".core", box), svg = $(".ties", box);
    if (phone.matches) return;
    const mid = core.offsetTop + core.offsetHeight / 2;
    svg.innerHTML = [...box.querySelectorAll(".from li, .to li")].map((e, i) => {
      const y = e.offsetTop + e.offsetHeight / 2, left = e.parentElement.className === "from";
      return `<path pathLength="1" style="--i:${i}" d="${left ? curve(e.offsetLeft + e.offsetWidth, y, core.offsetLeft, mid) : curve(core.offsetLeft + core.offsetWidth, mid, e.offsetLeft, y)}"/>`;
    }).join("");
  }

  /* Glosarium: istilah di kartu bisa disentuh, dan daftarnya menyala mengikuti kartu */
  const patterns = terms => terms.map(t => new RegExp(`(?<![\\p{L}\\p{N}])(?:${[t.term, ...(t.also || [])].sort((a, b) => b.length - a.length).map(x => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})(?![\\p{L}\\p{N}])`, "iu"));
  function gloss() {
    const terms = run?.n.terms || [], card = $(".stage .card");
    if (!terms.length || !card) return;
    const find = run.find ||= patterns(terms), used = new Set([...app.querySelectorAll(".stage .term, .foot .term")].map(e => +e.dataset.term - 1));
    for (const p of app.querySelectorAll(".stage .card > p, .stage .three p, .stage .note, .foot .tell p")) {
      const walk = document.createTreeWalker(p, NodeFilter.SHOW_TEXT), nodes = [];
      while (walk.nextNode()) if (!walk.currentNode.parentElement.closest(".term, code")) nodes.push(walk.currentNode);
      for (let t of nodes) for (;;) {
        /* Yang paling awal didahulukan; kalau sama, yang paling panjang */
        const hit = find.map((r, i) => ({ i, m: used.has(i) ? null : r.exec(t.data) })).filter(h => h.m).sort((a, b) => a.m.index - b.m.index || b.m[0].length - a.m[0].length)[0];
        if (!hit) break;
        const word = t.splitText(hit.m.index), rest = word.splitText(hit.m[0].length), b = document.createElement("button");
        b.className = "term"; b.dataset.term = hit.i + 1; b.textContent = word.data;
        word.replaceWith(b); used.add(hit.i); t = rest;
      }
    }
    const text = card.textContent;
    app.querySelectorAll(".gl [data-t]").forEach(e => e.classList.toggle("on", find[+e.dataset.t].test(text)));
    const side = $(".side"), lit = $(".side .on");
    if (side && side.scrollHeight > side.clientHeight) side.scrollTo({ top: lit ? lit.offsetTop - side.offsetTop - 60 : 0, behavior: "smooth" });
  }
  function define(b) {
    const i = b.dataset.term - 1, t = run.n.terms[i], row = $(`.side [data-t="${i}"]`);
    if (row?.offsetParent) { row.scrollIntoView({ block: "nearest" }); row.classList.remove("ping"); void row.offsetWidth; row.classList.add("ping"); return; }
    $(".tip")?.remove();
    const tip = document.createElement("div"), r = b.getBoundingClientRect();
    tip.className = "tip"; tip.setAttribute("role", "status"); tip.style.setProperty("--ink", run.n.ink);
    tip.innerHTML = `<b>${esc(t.term)}</b>${rich(t.meaning)}`;
    document.body.append(tip);
    const w = tip.offsetWidth, h = tip.offsetHeight, up = r.top - h - 12 > 8;
    tip.style.left = Math.max(12, Math.min(innerWidth - w - 12, r.left + r.width / 2 - w / 2)) + "px";
    tip.style.top = (up ? r.top - h - 12 : r.bottom + 12) + "px";
    setTimeout(() => ["pointerdown", "keydown", "wheel"].forEach(k => addEventListener(k, () => tip.remove(), { once: true, capture: true })));
  }
  const glossary = terms => `<h3>Glosarium</h3><dl>${terms.map((t, i) => `<div data-t="${i}"><dt>${esc(t.term)}</dt><dd>${rich(t.meaning)}</dd></div>`).join("")}</dl>`;
  addEventListener("resize", () => { if (run?.card?.type === "flow") { layFlow(run.card); if (run.card.frames.length) showFrame(run.frame); } if (run?.card?.type === "intro") laySpot(); });

  const pips = c => c.frames.length > 1 ? `<div class="pips">${c.frames.map((_, i) => `<button data-frame="${i}" aria-label="Langkah ${i + 1}"><i></i></button>`).join("")}</div>` : "";
  const DRAW = {
    say: () => "",
    choice: c => `<div class="opts">${c.options.map((o, i) => `<button class="opt" data-pick="${i}"><span>${rich(o)}</span></button>`).join("")}</div>`,
    order: c => {
      let mix = shuffle(c.items);
      while (mix.every((x, i) => x === c.items[i])) mix = shuffle(c.items);
      run.state = { mix, seq: [] };
      return `<div class="opts">${mix.map((o, i) => `<button class="opt" data-seq="${i}"><span class="num"></span><span>${rich(o)}</span></button>`).join("")}</div>`;
    },
    match: c => {
      const L = shuffle(c.pairs.map((_, i) => i)), R = shuffle(L);
      run.state = { left: c.pairs.length, held: null, slip: false };
      return `<div class="match">${L.map((l, i) => `<button class="opt" data-side="l" data-pair="${l}">${rich(c.pairs[l].left)}</button><button class="opt" data-side="r" data-pair="${R[i]}">${rich(c.pairs[R[i]].right)}</button>`).join("")}</div>`;
    },
    cells: c => `<div class="cells"></div><p class="note" aria-live="polite"></p>${pips(c)}`,
    flow: c => `<div class="flow"></div>${c.frames.length ? `<p class="note" aria-live="polite"></p>${pips(c)}` : ""}`,
    code: c => `<div class="code" tabindex="0"><ol>${c.code.replace(/^\n+|\s+$/g, "").split("\n").map(l => `<li>${paintCode(l, /[;{}]\s*$/m.test(c.code))}</li>`).join("")}</ol></div>${c.frames.length ? `<p class="note" aria-live="polite"></p>${pips(c)}` : ""}`,
    chart: c => c.series.length === 1 ? `<div class="chart cols"><p class="ser">${rich(c.series[0])}</p><div class="plot" aria-hidden="true">${c.stops.map((s, i) => `<button class="col" tabindex="-1" data-stop="${i}" title="${esc(s.label)}: ${num(s.values[0])} ${esc(c.unit)}"><b></b><i></i><span>${esc(s.label)}</span></button>`).join("")}</div><div><label for="stop"></label><input id="stop" type="range" min="0" max="${c.stops.length - 1}" value="0"></div></div>`
      : `<div class="chart">${c.series.map(s => `<div class="row"><span>${rich(s)}</span><b></b><div class="bar"><i></i></div></div>`).join("")}<div><label for="stop"></label><input id="stop" type="range" min="0" max="${c.stops.length - 1}" value="0"></div></div>`,
    compare: c => `<div class="tablewrap" tabindex="0"><table class="tbl"><thead><tr>${c.columns.map(x => `<th scope="col">${rich(x)}</th>`).join("")}</tr></thead><tbody>${c.rows.map(r => `<tr>${r.map((x, i) => i ? `<td>${rich(x)}</td>` : `<th scope="row">${rich(x)}</th>`).join("")}</tr>`).join("")}</tbody></table></div>`,
    image: c => `<figure class="pic"><img src="${esc(c.image_url)}" alt="${esc(c.title)}" referrerpolicy="no-referrer"><figcaption>${esc(c.image_credit)}</figcaption></figure>`,
  };
  const paintCode = (l, slashes) => {
    const re = slashes ? /("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')|(\/\/.*)$|[^"'/]+|./g : /("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')|(#.*)$|[^"'#]+|./g;
    return [...l.matchAll(re)].map(([t, str, note]) => note ? `<span class="c">${esc(t)}</span>` : str ? `<span class="s">${esc(t)}</span>` : esc(t)).join("");
  };

  function showCard() {
    const raw = run.queue[run.at];
    if (!raw) return finish();
    const c = run.card = { frames: [], options: [], pairs: [], items: [], ...raw };
    if (!["cells", "flow", "code"].includes(c.type)) c.frames = [];
    Object.assign(run, { frame: 0, answered: !["choice", "order", "match"].includes(c.type), state: null });
    progress();
    const body = $(".stage"), old = $(".card", body);
    if (old && !calm.matches) {  /* kartu lama terlempar ke kiri */
      const b = old.getBoundingClientRect(), g = document.createElement("div");
      g.className = "ghost"; g.setAttribute("aria-hidden", "true"); g.inert = true;
      g.style.cssText = `left:${b.left}px;top:${b.top}px;width:${b.width}px;--ink:${run.n.ink}`;
      old.querySelectorAll("[id]").forEach(e => e.removeAttribute("id"));
      g.append(old); document.body.append(g);
      g.animate([{}, { transform: "translateX(-90px) rotate(-3deg)", opacity: 0 }], { duration: 200, easing: "ease-in" }).onfinish = () => g.remove();
    }
    if (c.type === "intro") body.innerHTML = cover(run.n);
    else body.innerHTML = `<div class="card in t-${c.type}"><h2 tabindex="-1">${rich(c.title)}</h2>${c.text ? `<p>${rich(c.text)}</p>` : ""}${c.type === "say" ? "" : `<div class="act">${DRAW[c.type](c)}</div>`}</div>`;
    body.scrollTop = 0;
    if (c.type === "intro") laySpot();
    if (c.type === "flow") layFlow(c);
    if (c.type === "chart") { const s = $("#stop"); s.oninput = () => showStop(c, +s.value); void s.offsetWidth; showStop(c, 0); }
    if (c.frames.length) showFrame(0);
    foot();
    gloss();
    $("h2", body).focus({ preventScroll: true });
    const card = $(".card", body);
    setTimeout(() => card.classList.remove("in"), 1100);
  }
  const progress = () => {
    const p = Math.round(run.at / run.queue.length * 100), t = $(".track");
    t.setAttribute("aria-valuenow", p); t.firstChild.style.width = Math.max(4, p) + "%";
  };
  function foot(tell) {
    const f = $(".foot"), c = run.card;
    f.className = "foot " + (tell ? tell.ok ? "ok" : "no" : "");
    f.innerHTML = `<div aria-live="polite">${tell ? `<div class="tell">${face(tell.ok ? "happy" : "oops")}<strong>${tell.ok ? run.streak > 2 ? `${run.streak} beruntun!` : shuffle(["Betul!", "Kena!", "Mantap!"])[0] : "Belum tepat"}</strong><p>${tell.html}</p></div>` : ""}</div>`
      + (c.type === "order" && !run.answered ? '<button class="btn" data-check disabled>Cek urutan</button>' : `<button class="btn" data-next ${run.answered ? "" : "disabled"}>${c.type === "intro" ? "Mulai" : run.answered ? "Lanjut" : c.type === "match" ? "Pasangkan semuanya" : "Pilih satu"}</button>`);
    if (tell) { $(".stage").scrollTop = 0; gloss(); }
  }
  function answer(ok, html) {
    run.answered = true; run.ask++;
    run.streak = ok ? (run.streak || 0) + 1 : 0;
    if (ok) run.hit++;
    else run.queue.push(run.queue[run.at]);  /* yang salah muncul lagi di akhir */
    foot({ ok, html });
    if (ok) { burst($(".foot .face"), 9 + Math.min(run.streak, 5) * 3); $(".track").classList.remove("glow"); void $(".track").offsetWidth; $(".track").classList.add("glow"); }
    navigator.vibrate?.(ok ? 14 : [20, 50, 20]);
    $("[data-next]").focus({ preventScroll: true });
  }
  function next() {
    if (!run.answered) return;
    if (run.frame < run.card.frames.length - 1) return showFrame(run.frame + 1);
    run.at++;
    showCard();
  }

  function showFrame(i) {
    const c = run.card, f = { values: [], active: [], note: "", ...c.frames[i] }, on = new Set(f.active);
    run.frame = i;
    if (c.type === "cells") {
      const box = $(".cells"), old = [...box.querySelectorAll(".cell:not(.gone)")].map(e => ({ v: e.dataset.v, x: e.offsetLeft, y: e.offsetTop, used: false }));
      box.innerHTML = f.values.map((v, j) => `<div class="cell ${on.has(String(j)) ? "on" : ""}" data-v="${esc(v)}"><b>${rich(v) || "&nbsp;"}</b>${c.numbered ? `<small>${j}</small>` : ""}</div>`).join("");
      const lost = [];
      if (old.length) [...box.children].forEach((e, j) => {
        const was = old.filter(o => !o.used && o.v === e.dataset.v).sort((a, b) => Math.abs(old.indexOf(a) - j) - Math.abs(old.indexOf(b) - j))[0];
        if (!was) return e.classList.add("new");
        was.used = true;
        const dx = was.x - e.offsetLeft, dy = was.y - e.offsetTop;
        if ((dx || dy) && !calm.matches) e.animate([{ transform: `translate(${dx}px,${dy}px)` }, { transform: "none" }], { duration: 460, easing: "cubic-bezier(.3,1.3,.5,1)" });
      });
      if (!calm.matches) for (const o of old) if (!o.used) {  /* yang dihapus terangkat lalu hilang */
        const g = document.createElement("div");
        g.className = "cell gone"; g.setAttribute("aria-hidden", "true"); g.innerHTML = `<b>${rich(o.v) || "&nbsp;"}</b>`; g.style.cssText = `left:${o.x}px;top:${o.y}px`;
        lost.push(g);
        g.animate([{}, { transform: "translateY(-46px) rotate(9deg)", opacity: 0 }], { duration: 380, easing: "ease-in", fill: "forwards" }).onfinish = () => g.remove();
      }
      box.append(...lost);
    }
    if (c.type === "flow") {
      app.querySelectorAll(".flow .n").forEach(e => e.classList.toggle("on", on.has(e.dataset.n)));
      app.querySelectorAll(".flow path.e").forEach(e => { const hot = on.has(e.dataset.a) && on.has(e.dataset.b); e.classList.toggle("on", hot); e.setAttribute("marker-end", `url(#${hot ? "hot" : "tip"})`); });
    }
    if (c.type === "code") {
      $(".code").classList.toggle("has", on.size > 0);
      app.querySelectorAll(".code li").forEach((e, j) => e.classList.toggle("on", on.has(String(j + 1))));
      $(".code li.on")?.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
    $(".note").innerHTML = rich(f.note);
    gloss();
    app.querySelectorAll("[data-frame]").forEach((b, j) => j === i ? b.setAttribute("aria-current", "step") : b.removeAttribute("aria-current"));
  }

  /* Angka berputar ke nilai barunya */
  function count(el, to, unit) {
    const from = +(el.dataset.v ?? 0), t0 = performance.now(), whole = Number.isInteger(to), run = el.dataset.run = String(t0);
    const step = now => {
      if (el.dataset.run !== run) return;
      const t = calm.matches ? 1 : Math.min(1, (now - t0) / 420), v = from + (to - from) * (1 - (1 - t) ** 3);
      el.dataset.v = v; el.textContent = num(t < 1 && whole ? Math.round(v) : v) + unit;
      if (t < 1) requestAnimationFrame(step);
    };
    step(t0);
  }
  function showStop(c, i) {
    const s = c.stops[i], tops = c.stops.map(t => Math.max(...t.values, 1e-9)), max = Math.max(...tops);
    const top = c.series.length > 1 && max / Math.min(...tops) > 40 ? tops[i] : max;
    app.querySelectorAll(".chart .col").forEach((b, j) => {
      const v = c.stops[j].values[0];
      b.classList.toggle("on", j === i); b.classList.toggle("past", j < i);
      $("i", b).style.height = v / max * 100 + "%";
      $("b", b).textContent = j === i ? num(v) + (c.unit ? " " + c.unit : "") : "";
    });
    app.querySelectorAll(".chart .row").forEach((r, j) => { count($("b", r), s.values[j], c.unit ? " " + c.unit : ""); $("i", r).style.width = s.values[j] / top * 100 + "%"; });
    $(".chart label").textContent = s.label;
    $("#stop").setAttribute("aria-valuetext", c.series.length === 1 ? `${s.label}: ${num(s.values[0])} ${c.unit}` : s.label);
  }

  /* Graf kecil: berlapis dari atas ke bawah, atau melingkar kalau alurnya kembali ke awal */
  function layFlow(c) {
    const box = $(".flow"), room = box.parentElement.clientWidth, pos = new Map();
    let W = Math.min(room, phone.matches ? 500 : 900), flat = false, snake = 0;
    const out = id => c.edges.filter(e => e.source === id).map(e => e.target);
    const lv = new Map(), path = new Set();
    let loop = false;
    const deep = id => {
      if (path.has(id)) { loop = true; return 0; }
      if (lv.has(id)) return lv.get(id);
      path.add(id);
      const d = Math.max(-1, ...c.edges.filter(e => e.target === id).map(e => deep(e.source))) + 1;
      path.delete(id); lv.set(id, d);
      return d;
    };
    c.nodes.forEach(n => deep(n.id));
    let H, nw = 128;
    if (loop) {
      W = Math.min(room, 860);
      const N = c.nodes.length, ring = [c.nodes[0].id];
      while (ring.length < N) ring.push(out(ring.at(-1)).find(x => !ring.includes(x)) ?? c.nodes.find(n => !ring.includes(n.id)).id);
      nw = Math.min(124, W * .33);
      const rx = (W - nw) / 2 - 4, ry = Math.max(92, N * (phone.matches ? 25 : 20));
      H = ry * 2 + 64;
      ring.forEach((id, i) => { const a = i / N * 2 * Math.PI - Math.PI / 2; pos.set(id, [W / 2 + rx * Math.cos(a), H / 2 + ry * Math.sin(a)]); });
    } else {
      const rows = [];
      c.nodes.forEach(n => (rows[lv.get(n.id)] ||= []).push(n.id));
      const most = Math.max(...rows.map(r => r.length)), gap = rows.length > 5 ? 74 : 90;
      const word = Math.max(0, ...c.edges.flatMap(e => (e.label || "").split(" ")).map(w => w.length));  /* jarak antar simpul mengikuti kata terpanjang di garis */
      const far = word ? Math.min(156, Math.max(88, word * 9.6 + 42)) : 46, many = rows.length;
      const slim = Math.min(200, Math.min(room, 1080) / many - far);
      flat = !phone.matches && many > 1 && most < 4 && slim >= 96;
      if (!flat && !phone.matches && most === 1 && many > 4) snake = Math.min(4, Math.max(2, Math.floor((room + far) / (160 + far))));
      nw = flat ? slim : snake ? Math.min(200, (Math.min(room, 1080) + far) / snake - far) : Math.min(170, W / most - 12);
      const step = flat ? Math.min(290, (Math.min(room, 1080) - nw) / (many - 1)) : 0;
      if (flat) W = step * (many - 1) + nw;
      if (snake) W = (nw + far) * snake - far;
      H = flat ? most * 104 + 24 : snake ? (Math.ceil(many / snake) - 1) * 132 + 76 : (many - 1) * gap + 56;
      rows.forEach((r, y) => {
        const pull = id => { const s = c.edges.filter(e => e.target === id && pos.has(e.source)).map(e => pos.get(e.source)[+flat]); return s.length ? s.reduce((a, b) => a + b) / s.length : (flat ? H : W) / 2; };
        if (y) r.sort((a, b) => pull(a) - pull(b));
        r.forEach((id, i) => pos.set(id, snake ? [nw / 2 + (nw + far) * ((y / snake | 0) % 2 ? snake - 1 - y % snake : y % snake), 38 + (y / snake | 0) * 132] : flat ? [nw / 2 + y * step, 12 + (H - 24) * (i + .5) / r.length] : [W * (i + .5) / r.length, 28 + y * gap]));
      });
    }
    box.style.cssText = `width:${W}px;height:${H}px`;
    box.innerHTML = `<svg><defs>${["tip", "hot"].map(k => `<marker id="${k}" class="${k}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="4.4" markerHeight="4.4" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z"/></marker>`).join("")}</defs></svg>`
      + c.nodes.map(n => `<div class="n" data-n="${esc(n.id)}" style="left:${pos.get(n.id)[0]}px;top:${pos.get(n.id)[1]}px;max-width:${nw}px;${nw < 100 ? "font-size:13.5px;padding:5px 6px" : ""}">${rich(n.label)}</div>`).join("");
    const half = new Map([...box.querySelectorAll(".n")].map(e => [e.dataset.n, [e.offsetWidth / 2 + 5, e.offsetHeight / 2 + 6]]));
    /* Titik di tepi kotak ke arah titik lain */
    const rim = (id, [tx, ty]) => { const [x, y] = pos.get(id), [w, h] = half.get(id), dx = tx - x, dy = ty - y, s = Math.min(w / Math.abs(dx || 1e-6), h / Math.abs(dy || 1e-6), 1); return [x + dx * s, y + dy * s]; };
    let lines = "", labels = "";
    for (const e of c.edges) {
      if (e.source === e.target) continue;
      const P = pos.get(e.source), Q = pos.get(e.target);
      const skip = !loop && !snake && lv.get(e.target) - lv.get(e.source) > 1 && Math.abs(P[+flat] - Q[+flat]) < 30;
      const mid = [(P[0] + Q[0]) / 2 + (skip && !flat ? W * .36 : 0), (P[1] + Q[1]) / 2 + (skip && flat ? Math.min(150, H - P[1] + 40) : 0)], a = rim(e.source, skip ? mid : Q), b = rim(e.target, skip ? mid : P);
      lines += `<path class="e" data-a="${esc(e.source)}" data-b="${esc(e.target)}" marker-end="url(#tip)" d="M${a}${skip ? `Q${mid} ` : "L"}${b}"/>`;
      if (e.label) labels += `<span class="l" style="left:${skip ? (a[0] + 2 * mid[0] + b[0]) / 4 : (a[0] + b[0]) / 2}px;top:${skip ? (a[1] + 2 * mid[1] + b[1]) / 4 : (a[1] + b[1]) / 2}px${flat || snake ? `;max-width:${Math.abs(b[0] - a[0]) < 40 ? 160 : Math.max(70, Math.abs(b[0] - a[0]) - 22)}px` : ""}">${rich(e.label)}</span>`;
    }
    $("svg", box).insertAdjacentHTML("beforeend", lines);
    box.insertAdjacentHTML("beforeend", labels);
  }

  function burst(el, count) {
    if (calm.matches || !el?.isConnected) return;
    const r = el.getBoundingClientRect(), inks = [run?.n.ink || INKS[1], "#fff", ...INKS];
    for (let i = 0; i < count; i++) {
      const b = document.createElement("i"), a = Math.PI * (1.08 + .84 * Math.random()), d = 70 + Math.random() * (count > 12 ? 230 : 90);
      b.className = "bit";
      b.style.cssText = `left:${r.left + r.width / 2}px;top:${r.top + r.height / 2}px;background:${inks[i % (count > 12 ? inks.length : 2)]}`;
      document.body.append(b);
      const x = Math.cos(a) * d, y = Math.sin(a) * d;
      b.animate([{ transform: "scale(.4)" }, { transform: `translate(${x}px,${y}px) rotate(${x}deg)`, offset: .45, easing: "ease-in" }, { transform: `translate(${x * 1.3}px,${y + 260}px) rotate(${x * 3}deg)`, opacity: 0 }], { duration: 900 + Math.random() * 500, easing: "cubic-bezier(.1,.8,.4,1)" }).onfinish = () => b.remove();
    }
  }

  function finish() {
    const { n } = run, first = !doneSet().has(n.id);
    progress();
    setDone(n.id);
    run.card = null;
    run.fresh = first ? n.id : null;
    const up = nextUp(), refs = n.references || [];
    $(".stage").innerHTML = `<div class="card in end">${face("happy")}<h2 tabindex="-1">${up ? `${esc(n.name)} selesai!` : "Semua konsep selesai!"}</h2>
      ${n.summary?.length ? `<ul>${n.summary.map(s => `<li>${icon("check")}<span>${rich(s)}</span></li>`).join("")}</ul>` : ""}
      ${refs.length ? `<details><summary>Sumber materi ini</summary><ul>${refs.map(r => `<li>${/^https?:\/\//.test(r.url) ? `<a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}${r.locator ? `, ${esc(r.locator)}` : ""}</li>`).join("")}</ul></details>` : ""}</div>`;
    const f = $(".foot");
    f.className = "foot";
    f.innerHTML = `<div class="pair">${up ? `<a class="btn" data-go href="${esc(href(up.id))}">Lanjut ke ${esc(up.name)}</a>` : ""}<button class="btn ${up ? "quiet" : ""}" data-close>Lihat peta</button></div>`;
    $(".stage h2").focus({ preventScroll: true });
    burst($(".stage .face"), 34);
  }

  function pick(b) {
    const c = run.card, i = +b.dataset.pick, ok = i === c.answer_index;
    app.querySelectorAll("[data-pick]").forEach((o, j) => { o.disabled = true; o.classList.add(j === c.answer_index ? "right" : j === i ? "wrong" : "dim"); });
    answer(ok, rich(c.why || (ok ? "" : `Jawabannya: ${c.options[c.answer_index]}`)));
  }
  function sequence(b) {
    const s = run.state, i = +b.dataset.seq;
    s.seq = s.seq.includes(i) ? s.seq.filter(x => x !== i) : [...s.seq, i];
    app.querySelectorAll("[data-seq]").forEach((o, j) => { const p = s.seq.indexOf(j); o.classList.toggle("held", p >= 0); $(".num", o).textContent = p >= 0 ? p + 1 : ""; });
    $("[data-check]").disabled = s.seq.length < s.mix.length;
  }
  function check() {
    const c = run.card, s = run.state, ok = s.seq.every((x, i) => s.mix[x] === c.items[i]);
    $(".opts").innerHTML = c.items.map((t, i) => `<div class="opt ${s.mix[s.seq[i]] === t ? "right" : ""}"><span class="num">${i + 1}</span><span>${rich(t)}</span></div>`).join("");
    answer(ok, (ok ? "" : "Urutan yang benar ada di atas. ") + rich(c.why));
  }
  function pair(b) {
    const s = run.state, h = s.held;
    if (!h || h.dataset.side === b.dataset.side) { h?.classList.remove("held"); s.held = h === b ? null : b; if (s.held) b.classList.add("held"); return; }
    h.classList.remove("held"); s.held = null;
    if (h.dataset.pair === b.dataset.pair) {
      for (const x of [h, b]) { x.disabled = true; x.classList.remove("wrong"); x.classList.add("right"); }
      if (!--s.left) answer(true, rich(run.card.why) || (s.slip ? "Semua sudah ketemu pasangannya." : "Semua langsung ketemu pasangannya."));
    } else {
      s.slip = true;
      for (const x of [h, b]) { x.classList.add("wrong"); setTimeout(() => x.classList.remove("wrong"), 450); }
    }
  }
  function closeLesson() {
    const fresh = run?.fresh, id = run?.n.id;
    run = null;
    $(".course").classList.remove("open");
    $(".canvas").inert = false;
    refresh(fresh);
    const up = nextUp(); frame((fresh && up?.id) || id, true);
    app.querySelector(`.node[data-id="${CSS.escape(id || "")}"]`)?.focus({ preventScroll: true });
  }

  app.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b || b.disabled) return;
    $(".card.in")?.classList.remove("in");
    if (b.dataset.term) return define(b);
    if ("book" in b.dataset) return $(".book").showModal();
    if ("shut" in b.dataset) return $(".book").close();
    if ("close" in b.dataset) go(href(""));
    if (!run?.card) return;
    if (b.dataset.pick) pick(b);
    else if (b.dataset.seq) sequence(b);
    else if (b.dataset.pair) pair(b);
    else if (b.dataset.stop) { const s = $("#stop"); s.value = b.dataset.stop; showStop(run.card, +s.value); s.focus({ preventScroll: true }); }
    else if (b.dataset.frame) showFrame(+b.dataset.frame);
    else if ("check" in b.dataset) check();
    else if ("next" in b.dataset) next();
  });
  addEventListener("keydown", e => {
    if (!run || $(".book")?.open || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Escape") return void go(href(""));
    if (!run.card || e.target.closest?.("input, textarea, select, summary, .canvas")) return;
    if (/^[1-9]$/.test(e.key)) $(`[data-pick="${e.key - 1}"]:not([disabled]), [data-seq="${e.key - 1}"]`)?.click();
    if (e.key === "ArrowRight" || (e.key === "Enter" && !e.target.closest("button, a"))) { e.preventDefault(); next(); }
    if (e.key === "ArrowLeft" && run.frame > 0) showFrame(run.frame - 1);
  });

  /* ── Halaman utama ── */
  function mini(c) {
    if (!c.edges.length) return "";
    const t = buildTree(c.edges.map(([id, depends_on]) => ({ id, depends_on }))), done = doneSet(c.slug), ready = new Set(c.ready_ids);
    t.order.forEach(n => (n.h = 12));
    const H = Math.max(12, layoutWide(t.roots, 4, 34, 26, 9)), W = Math.max(...t.order.map(n => n.x + 38));
    return `<svg viewBox="0 -2 ${W} ${H + 4}" style="width:min(100%,${W * 1.35}px)" aria-hidden="true">${t.order.flatMap(n => n.kids.map(k => `<path pathLength="1" style="--i:${t.order.indexOf(k)}" d="${curve(n.x + 34, n.y, k.x, k.y)}" fill="none" stroke="${done.has(n.id) ? n.ink : "#4a4d58"}" stroke-width="2.5"/>`)).join("")}${t.order.map((n, i) => `<rect style="--i:${i}" x="${n.x}" y="${n.y - 6}" width="34" height="12" rx="4.5" fill="${done.has(n.id) ? n.ink : "#292b32"}" stroke="${ready.has(n.id) ? n.ink : "#4a4d58"}" stroke-width="2"/>`).join("")}</svg>`;
  }
  /* ── Situs: beranda dan cara kerja ── */
  let onScroll = null;
  addEventListener("scroll", () => onScroll?.(), { passive: true });
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const mailto = () => `mailto:${esc(me.contact)}?subject=${encodeURIComponent("Minta peta baru di STUD")}`;
  const nav = here => `<nav class="nav"><a href="${home}" data-go class="brand">${face()}<b>STUD</b></a><a href="${here === "home" ? "#katalog" : home}" ${here === "home" ? "data-jump" : "data-go"}>Katalog</a><a href="${how}" data-go ${here === "how" ? 'aria-current="page"' : ""}>Cara kerja</a></nav>`;
  const footer = () => `<footer class="end-note"><p>Materi di sini ditulis AI dan diperiksa AI. Masih bisa keliru, jadi cek lagi untuk hal yang penting.</p><p>${me.contact ? `<a href="${mailto()}">${esc(me.contact)}</a>` : ""}${FILE || me.admin ? "" : '<button data-login>Masuk admin</button>'}</p></footer>`;

  /* Panggung di beranda: peta kecil yang dijelajahi maskot */
  function stage(el) {
    const w = 158, N = [["Cahaya", 0, 124, 0], ["Warna", 56, 256, 0], ["Hamburan", 112, 388, 0], ["Langit biru", 168, 520, 0]], W = 326, H = 560, route = [0, 1, 2, 3];
    const E = [[0, 1], [1, 2], [2, 3]], line = ([a, b]) => { const [, x, y] = N[a], [, u, v] = N[b]; return `M${x + 28} ${y + 28}V${v - 14}Q${x + 28} ${v} ${x + 42} ${v}H${u + 4}`; };
    el.innerHTML = `<div class="board" style="width:${W}px;height:${H}px"><svg class="edges">${E.map((e, i) => `<path class="base" pathLength="1" style="--i:${i + 1}" d="${line(e)}"/><path class="lit" pathLength="1" data-to="${e[1]}" style="--c:${INKS[N[e[1]][3]]}" d="${line(e)}"/>`).join("")}</svg>${N.map(([t, x, y, c], i) => `<div class="node" style="left:${x}px;top:${y - 29}px;width:${w}px;--c:${INKS[c]};--i:${i}"><b>${t}</b></div>`).join("")}<div class="hero-m">${face()}</div></div>`;
    const board = el.firstChild, m = $(".hero-m", el), nodes = [...board.querySelectorAll(".node")];
    const fit = () => { const k = Math.min(1.12, el.clientWidth / W); board.style.transform = `scale(${k})`; el.style.height = H * k + "px"; };
    fit();
    new ResizeObserver((_, ro) => el.isConnected ? fit() : ro.disconnect()).observe(el);
    let at = [0, 0];
    const stand = i => [N[i][1] + w / 2 - 46, N[i][2] - 29 - 84];
    const move = async (i, o) => { const to = stand(i), d = [at[0] - to[0], at[1] - to[1]]; at = to; m.style.left = to[0] + "px"; m.style.top = to[1] + "px"; await hop(m, d, o); };
    const light = i => { nodes[i].classList.add("done", "pop"); setTimeout(() => nodes[i].classList.remove("pop"), 600); };
    if (calm.matches) { route.forEach(i => nodes[i].classList.add("done")); board.querySelectorAll(".lit").forEach(p => route.includes(+p.dataset.to) && p.classList.add("on")); at = stand(route.at(-1)); move(route.at(-1)); return; }
    (async () => {
      board.classList.add("grow");
      at = [stand(0)[0], -160];
      await move(0, { delay: 500, high: 0, ms: 900 });
      board.classList.remove("grow");
      for (let lap = 0; el.isConnected; lap++) {
        light(0);
        for (const i of route.slice(1)) {
          m.innerHTML = face("wave"); await wait(650);
          board.querySelector(`.lit[data-to="${i}"]`).classList.add("on"); await wait(500);
          m.innerHTML = face(); await move(i, { high: 58, ms: 820 });
          light(i);
        }
        m.innerHTML = face("happy");
        if (!lap) burst(m, 22);
        await wait(3200);
        while (document.hidden && el.isConnected) await wait(500);
        board.querySelectorAll(".lit.on").forEach(p => p.classList.remove("on"));
        nodes.forEach(n => n.classList.remove("done"));
        m.innerHTML = face(); await move(0, { high: 90, ms: 1000 });
      }
    })();
  }

  const mine = { get: () => { try { return JSON.parse(localStorage.getItem("stud-mine") || "[]"); } catch { return []; } }, add: x => { try { localStorage.setItem("stud-mine", JSON.stringify([x, ...mine.get()].slice(0, 12))); } catch { /* mode privat */ } } };

  async function drawHome() {
    const list = SHELF ? SHELF.rows : await api("/api/courses");
    const state = c => {
      if (c.status === "failed") return "Terhenti, bisa dilanjutkan";
      if (c.status === "queued") return "Menunggu giliran";
      if (c.status === "running") return c.total ? `Sedang ditulis, ${c.ready} dari ${c.total} siap` : "Sedang dipecah jadi konsep";
      const d = c.ready_ids.filter(x => doneSet(c.slug).has(x)).length;
      return d ? `${d} dari ${c.total} konsep selesai` : `${c.total} konsep`;
    };
    const ask = me.contact ? `<a class="btn quiet" href="${mailto()}">Minta lewat email</a>` : "";
    const form = !FILE && (me.admin || me.left > 0) ? `<form id="new"><div class="main"><input id="name" aria-label="Topik yang mau dipelajari" required minlength="3" maxlength="120" autocomplete="off" placeholder="Misalnya: cara kerja jantung"><button class="btn">Buat peta</button></div>
        <p class="err" id="err" role="alert" hidden></p>
        ${me.admin ? "" : `<p class="left"><span class="chips" aria-hidden="true">${[...Array(me.quota)].map((_, i) => `<i class="${i < me.left ? "on" : ""}"></i>`).join("")}</span>Sisa ${me.left} dari ${me.quota} peta gratis buatmu</p>`}
        <details><summary>Atur lebih detail</summary><div class="more"><label><span>Yang perlu dibahas, dan untuk siapa</span><textarea id="desc" rows="1" maxlength="600"></textarea></label>
        <label><span>Bahasa</span><select id="lang"><option>Bahasa Indonesia</option><option>English</option></select></label>
        ${me.admin ? '<label><span>Jumlah konsep</span><select id="max"><option value="6">Paling banyak 6</option><option value="12">Paling banyak 12</option><option value="0">Sebanyak perlunya</option></select></label>' : ""}</div></details></form>`
      : FILE ? "" : `<div class="out"><div><b>${me.quota ? "Jatah petamu sudah habis" : "Mau topik lain?"}</b><p>${me.quota ? "Yang di katalog tetap bebas dimainkan. Kalau butuh topik lain, minta saja." : "Peta baru dibuatkan lewat permintaan."}</p></div>${ask}</div>`;
    const first = list.find(c => c.status === "done"), hidden = mine.get().filter(x => !FILE && !list.some(c => c.slug === x.slug));
    app.innerHTML = `<div class="site">${nav("home")}
      <header class="hero split"><div class="pitch"><h1>Topik apa pun, jadi peta yang bisa dimainkan</h1>
        <p class="lead">Mulai dari konsep paling dasar, lalu naik satu simpul demi satu simpul. Isinya kartu pendek yang dicoba, bukan bacaan panjang.</p>
        ${form}${FILE && first ? `<a class="btn" data-go href="${courseUrl(esc(first.slug))}">Main peta ${esc(first.name)}</a>` : ""}</div><div class="scene" aria-hidden="true"></div></header>
      <section class="shelf" id="katalog"><div class="find"><h2>Katalog</h2>${list.length > 5 ? '<input id="find" type="search" aria-label="Cari di katalog" placeholder="Cari topik atau konsep">' : ""}</div>
        ${hidden.length ? `<p class="mine">Yang kamu minta: ${hidden.map(x => `<a data-go href="${courseUrl(esc(x.slug))}">${esc(x.name)}</a>`).join(", ")}</p>` : ""}<div id="rows"></div></section>
      <section class="tease">${face("read")}<div><h2>Lahir dari skripsi S1</h2><p>Di balik tiap peta ada beberapa agen AI yang berbagi tugas: ada yang memecah konsep, ada yang menulis, ada yang menguji hasilnya.</p><a class="btn quiet" data-go href="${how}">Lihat cara kerjanya</a></div></section>
      ${footer()}</div>`;
    stage($(".scene"));
    const shelf = q => {
      const hit = list.filter(c => `${c.name} ${c.description} ${c.subject} ${c.names.join(" ")}`.toLowerCase().includes(q)), groups = new Map();
      const guest = "Buatan pengunjung", kind = c => c.by_visitor ? guest : c.subject, rank = s => (s === "Lainnya") + 2 * (s === guest);
      for (const c of hit) groups.set(kind(c), [...(groups.get(kind(c)) || []), c]);
      $("#rows").innerHTML = [...groups].sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b)).map(([subject, all]) => `<section class="group"><h3>${esc(subject)}${subject === guest ? "<small>Belum dibaca ulang manusia</small>" : ""}</h3><div class="trees">${all.map(c => `<a data-go href="${courseUrl(esc(c.slug))}"><div><h4>${esc(c.name)}</h4><p>${state(c)}</p></div>${mini(c)}</a>`).join("")}</div></section>`).join("")
        || `<p class="none">${q ? "Tidak ada yang cocok. Coba kata lain." : "Belum ada materi."}</p>`;
      watch("#rows a");
    };
    shelf("");
    $("#find")?.addEventListener("input", e => shelf(e.target.value.trim().toLowerCase()));
    $("#new")?.addEventListener("submit", async e => {
      e.preventDefault();
      const v = id => document.getElementById(id)?.value.trim() || "", err = $("#err"), b = $(".btn", e.target);
      b.disabled = true; err.hidden = true;
      try {
        const { slug } = await api("/api/courses", { course_name: v("name"), course_description: v("desc"), course_language: v("lang"), max_concepts: +v("max") || 0 });
        mine.add({ slug, name: v("name") });
        go("/c/" + slug);
        scrollTo(0, 0);
      } catch (x) { err.innerHTML = esc(x.message) + (x.status === 429 && me.contact ? ` <a href="${mailto()}">Minta lewat email</a>` : ""); err.hidden = false; b.disabled = false; }
    });
  }
  /* Beri kelas `in` selama elemen terlihat; animasinya di CSS */
  function watch(sel, away) {
    const io = new IntersectionObserver(all => all.forEach(e => { if (e.isIntersecting) { e.target.classList.add("in"); if (!away) io.unobserve(e.target); } else if (away) e.target.classList.remove("in"); }), { threshold: away ? .35 : .2 });
    app.querySelectorAll(sel).forEach(e => io.observe(e));
  }

  const STEPS = [
    ["Kamu menulis topiknya", "Topik disaring dulu. Yang bukan bahan belajar berhenti di sini.",
      '<div class="s-ask"><span>kenapa langit biru</span><em></em></div>'],
    ["Dipecah sampai ke dasarnya", "Empat agen bergiliran: membongkar asumsi, menarik konsep inti, menyusun mana yang harus dipahami lebih dulu, lalu memeriksa ulang seluruh pohonnya.",
      `<svg class="s-split" viewBox="0 0 330 170">${[[74, 85, 128, 35], [74, 85, 128, 135], [202, 35, 256, 35], [202, 135, 256, 105], [202, 135, 256, 155]].map((p, i) => `<path pathLength="1" style="--i:${i + 1}" d="${curve(...p)}"/>`).join("")}${[[0, 85, 1], [128, 35, 0], [128, 135, 2], [256, 35, 0], [256, 105, 2], [256, 155, 2]].map(([x, y, c], i) => `<rect x="${x}" y="${y - 15}" width="74" height="30" rx="10" style="--i:${i};fill:${INKS[c]}"/>`).join("")}</svg>`],
    ["Tiap konsep diberi alasan", "Sebelum ada materi, rangkanya harus menjawab tiga hal. Agen penilai memberi skor, dan rangka yang lemah dikembalikan.",
      '<ul class="s-frame"><li>Kenapa konsep ini ada?</li><li>Dipakai untuk apa?</li><li>Apa yang rusak kalau diabaikan?</li></ul>'],
    ["Rujukan dicari, kartu ditulis", "Penulis mencari di Wikipedia, makalah di OpenAlex, dan buku berlisensi terbuka. Jadinya kartu pendek: soal, urutan, diagram, grafik yang bisa digeser.",
      '<div class="s-src"><span>Wikipedia</span><span>OpenAlex</span><span>Buku terbuka</span><b></b></div>'],
    ["Diuji reviewer yang tidak tahu kuncinya", "Agen reviewer mengerjakan setiap soal dari nol. Jawabannya dibandingkan dengan kunci penulis. Kalau berbeda, kartunya dibuang dan ditulis ulang.",
      `<div class="s-test"><div class="bad"><p>Warna yang paling mudah dihamburkan?</p><i>Biru <u>reviewer</u></i><i>Merah <s>kunci</s></i></div><div class="good"><p>Warna yang paling mudah dihamburkan?</p><i>Biru <u>reviewer</u> <s>kunci</s></i><i>Merah</i></div></div>`],
  ];
  const BASIS = [
    ["First Principles Thinking", "Materi dibongkar sampai ke logika paling dasar. Pertanyaan ujinya: apa yang terjadi kalau konsep ini tidak pernah ada?"],
    ["Cognitive Load Theory", "Memori kerja terbatas. Karena itu satu layar berisi satu gagasan."],
    ["Dual Coding Theory", "Penjelasan kata dan gambar yang datang bersamaan lebih mudah dipahami. Karena itu banyak kartu yang bergerak."],
    ["Prinsip Pareto", "Dahulukan sebagian kecil konsep yang membuka sebagian besar pemahaman."],
  ];
  function drawHow() {
    app.innerHTML = `<div class="site how">${nav("how")}
      <header class="hero"><h1>Dari satu kalimat jadi satu peta</h1><p class="lead">Satu AI yang menulis semuanya sekaligus gampang ngawur. Di sini pekerjaannya dibagi ke beberapa agen yang saling memeriksa.</p></header>
      <ol class="path"><li class="rail" aria-hidden="true"><i></i><span class="walker">${face()}</span></li>${STEPS.map(([t, p, art], i) => `<li class="step" style="--c:${INKS[i]}"><div><h2>${t}</h2><p>${p}</p></div><div class="art" aria-hidden="true">${art}</div></li>`).join("")}</ol>
      <section class="study"><h2>Penelitian di baliknya</h2>
        <p class="title">Perancangan Arsitektur Agentic AI Berbasis Multi-Agent untuk Generasi Media Edukasi yang Konsisten dan Adaptif</p>
        <p>Itu judul skripsi S1 di Universitas Islam Negeri Sunan Gunung Djati Bandung yang melahirkan STUD. Pertanyaannya: bisakah beberapa agen AI yang berbagi peran, dari perencana, penulis, sampai penilai, menghasilkan media belajar yang lebih terarah daripada satu model yang bekerja sendirian?</p>
        <p>Fondasinya disusun lewat revisi demi revisi bersama dosen pembimbing. Dari bimbingan itulah datang aturan yang masih dipegang sampai sekarang: pohonnya harus menggambarkan keilmuannya, dan tiap konsep harus menjawab kenapa ia ada, apa gunanya, dan apa bahayanya kalau diabaikan. Terima kasih untuk dosen pembimbing terbaik.</p>
        <dl>${BASIS.map(([t, p]) => `<div><dt>${t}</dt><dd>${p}</dd></div>`).join("")}</dl>
        <h3>Yang berubah sejak skripsi</h3><p>Slide panjang diganti kartu interaktif, pencarian rujukan diperluas ke Wikipedia dan OpenAlex, dan reviewer yang mengerjakan soal tanpa melihat kunci ditambahkan. Bagian ini belum ikut diuji di skripsi.</p></section>
      <section class="tease">${face("wave")}<div><h2>Coba langsung</h2><p>Peta di katalog bebas dimainkan, tanpa daftar akun.</p><a class="btn" data-go href="${home}">Pilih peta</a></div></section>
      ${footer()}</div>`;
    watch(".step .art", true);
    const path = $(".path"), walker = $(".walker");
    let was = 0;
    onScroll = () => {
      const r = path.getBoundingClientRect(), p = Math.min(1, Math.max(0, (innerHeight * .55 - r.top) / r.height));
      path.style.setProperty("--p", p);
      walker.classList.toggle("walk", p > 0 && p < 1);
      const step = Math.floor(p * STEPS.length);
      if (step !== was && step < STEPS.length) { was = step; if (!calm.matches) walker.firstChild.animate([{ transform: "none" }, { transform: "translateY(-26px) scale(.94,1.08)" }, { transform: "scale(1.12,.86)", offset: .8 }, { transform: "none" }], { duration: 460, easing: "ease-out" }); }
    };
    onScroll();
  }
  app.addEventListener("click", e => {
    if (e.target.closest("[data-login]")) login();
    if (e.target.closest("[data-jump]")) { e.preventDefault(); $("#katalog").scrollIntoView({ behavior: calm.matches ? "auto" : "smooth" }); }
  });

  /* ── Data ── */
  /* Token admin hanya disimpan selama tab ini terbuka */
  const adminKey = { get: () => { try { return sessionStorage.getItem("stud-admin") || ""; } catch { return ""; } }, set: v => { try { v ? sessionStorage.setItem("stud-admin", v) : sessionStorage.removeItem("stud-admin"); } catch { /* mode privat */ } } };
  let me = { admin: false, quota: 0, left: 0, contact: "" };
  async function api(url, body) {
    const token = adminKey.get(), headers = { ...(body ? { "Content-Type": "application/json" } : {}), ...(token ? { "X-Admin-Token": token } : {}) };
    const r = await fetch(url, body ? { method: "POST", headers, body: JSON.stringify(body) } : { headers });
    const data = await r.json().catch(() => ({}));
    if (r.status === 401) adminKey.set("");
    if (!r.ok) throw Object.assign(new Error(typeof data.detail === "string" ? data.detail : "Isian belum sesuai. Periksa lagi formulirnya."), { status: r.status });
    return data;
  }
  const whoami = async () => { if (!FILE) me = await api("/api/config"); return me; };
  async function login() {
    const token = prompt("Token admin");
    if (!token) return;
    adminKey.set(token);
    try { await whoami(); } catch (e) { alert(e.message); await whoami(); }
    draw();
  }
  async function adminDo(what, then) {
    try { await api(`/api/courses/${course.slug}/${what}`, {}); course = null; then ? go(then) : draw(); } catch (e) { alert(e.message); }
  }
  function notice(title, text, url, label) {
    app.innerHTML = `<div class="notice"><h1>${esc(title)}</h1><p>${esc(text)}</p><a class="btn" data-go href="${esc(url)}">${esc(label)}</a></div>`;
  }
  function poll() {
    clearTimeout(timer);
    if (FILE || !["queued", "running"].includes(course.status)) return;
    timer = setTimeout(async () => {
      const old = course;
      let now;
      try { now = await api("/api/courses/" + old.slug); } catch { return poll(); }
      if (course !== old) return;
      if (now.updated_at === old.updated_at || run?.n.ready) return poll();  /* jangan ganggu yang sedang belajar */
      course = now; run = null;
      drawCourse(!old.concepts.length); show(false);
    }, 5000);
  }
  /* Samakan panel dengan alamat */
  function show(glide) {
    const { id } = place(), n = tree.byId.get(id);
    document.title = n ? `${n.name} · ${course.name}` : course.name;
    if (n) { openLesson(id, glide); $(".course").classList.add("open"); $(".canvas").inert = true; refresh(); if (!phone.matches) frame(id, glide); }
    else if (run) closeLesson();
    if (!n && !glide) frame(nextUp()?.id, false);
    poll();
  }
  async function draw() {
    clearTimeout(timer);
    const { slug, page } = place();
    onScroll = null;
    try {
      if (!slug) { course = run = null; document.title = page ? "Cara kerja STUD" : "STUD"; await whoami(); page ? drawHow() : await drawHome(); return; }
      if (course?.slug === slug && $(".course")) return show(true);
      run = null;
      if (!FILE) await whoami();
      course = SHELF ? SHELF.courses.find(c => c.slug === slug) : FILE || await api("/api/courses/" + slug);
      if (!course) throw Object.assign(new Error(), { status: 404 });
      scrollTo(0, 0);
      drawCourse(true);
      show(false);
    } catch (e) {
      course = null;
      notice(e.status === 404 ? "Peta ini tidak ada" : "Tidak bisa memuat", e.status === 404 ? "Periksa lagi alamatnya." : e.message, FILE ? "#" : "/", "Ke halaman utama");
    }
  }
  document.addEventListener("click", e => {
    const a = e.target.closest("a[data-go]");
    if (!a || e.defaultPrevented || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    const to = a.getAttribute("href"), leaves = !run && !course;
    Promise.resolve(go(to)).then(() => { if (leaves) scrollTo(0, 0); });
  });
  addEventListener("popstate", draw);
  Promise.race([document.fonts.load("600 16px Rubik"), new Promise(r => setTimeout(r, 1500))]).finally(draw);
}
