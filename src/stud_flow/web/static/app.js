"use strict";
{
  /* Tiga mode: server (URL /c/slug/konsep, data dari API), satu mata kuliah dalam satu berkas (URL #konsep),
     dan seluruh katalog dalam satu berkas (URL #slug atau #slug--konsep). */
  const FILE = window.STUD_DATA || null, SHELF = FILE?.courses ? FILE : null;
  const app = document.getElementById("app");
  const $ = (s, el = document) => el.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const rich = s => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  const ICON = { check: "M4 13l5 5L20 6", x: "M5 5l14 14M19 5L5 19", plus: "M12 5v14M5 12h14", minus: "M5 12h14", fit: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" };
  const icon = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[n]}"/></svg>`;
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const phone = matchMedia("(max-width: 899px)");
  let course = null, tree = null, timer = 0;

  /* ── Wajah: simpul yang hidup ── */
  const face = (mood = "idle") => {
    const eye = x => mood === "happy"
      ? `<path d="M${x - 8} 27q8-13 16 0" fill="none" stroke="#1a1b20" stroke-width="5" stroke-linecap="round"/>`
      : `<circle cx="${x}" cy="24" r="10" fill="#fff"/><circle cx="${x + (mood === "think" ? 3 : 0)}" cy="${mood === "think" ? 20 : 25}" r="4.8" fill="#1a1b20"/>`;
    const mouth = { happy: "M29 38q11 14 22 0", oops: "M33 45q7-8 14 0", think: "M35 43h10", idle: "M33 41q7 6 14 0" }[mood];
    return `<svg class="face" viewBox="0 0 80 62" aria-hidden="true"><rect class="body" y="2" width="80" height="60" rx="20"/><g class="lid">${eye(24)}${eye(56)}</g><path d="${mouth}" fill="none" stroke="#1a1b20" stroke-width="4.5" stroke-linecap="round"/></svg>`;
  };

  /* ── Alamat ── */
  const place = () => {
    if (SHELF) { const [slug, id] = decodeURIComponent(location.hash.slice(1)).split("--"); return { slug, id: id || "" }; }
    if (FILE) return { slug: FILE.slug, id: decodeURIComponent(location.hash.slice(1)) };
    const [, c, slug, id] = location.pathname.split("/");
    return c === "c" ? { slug, id: decodeURIComponent(id || "") } : {};
  };
  const home = SHELF ? "#" : "/", courseUrl = slug => SHELF ? "#" + slug : "/c/" + slug;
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
  function apply(glide) {
    const world = $(".world"), c = $(".canvas");
    if (!world) return;
    const W = c.clientWidth, H = c.clientHeight, m = 90;
    view.x = Math.min(W - m, Math.max(m - size.w * view.k, view.x));
    view.y = Math.min(H - m, Math.max(m - size.h * view.k, view.y));
    world.classList.toggle("glide", !!glide);
    world.style.transform = `translate(${view.x}px,${view.y}px) scale(${view.k})`;
    c.style.setProperty("--px", view.x + "px"); c.style.setProperty("--py", view.y + "px"); c.style.setProperty("--dot", 26 * view.k + "px");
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
    const path = (n, d, from) => lines.push(`<path d="${d}"/><path class="lit" pathLength="1" data-from="${esc(from?.id ?? "")}" style="--c:${n.ink}" d="${d}"/>`);
    if (small) {
      /* Bertingkat ke bawah: selalu muat selebar layar */
      const deep = n => 1 + Math.max(0, ...n.kids.map(deep));
      const step = Math.min(42, (C.clientWidth - 40 - w) / Math.max(1, Math.max(1, ...tree.roots.map(deep)) - 1));
      let y = h1.offsetHeight + 54;
      const put = (n, d) => {
        n.x = d * step; n.y = y + n.h / 2; y += n.h + 34;
        n.kids.forEach(k => put(k, d + 1));
        n.kids.forEach(k => { const x = n.x + Math.min(18, step / 2); path(k, `M${x} ${n.y + n.h / 2}V${k.y - 12}Q${x} ${k.y} ${x + 12} ${k.y}H${k.x + 4}`, n); });
      };
      tree.roots.forEach(r => { put(r, 0); y += 12; });
      h1.style.transform = "none";
      size = { w: C.clientWidth - 40, h: y };
    } else {
      const x0 = 250 + 84, H = Math.max(layoutWide(tree.roots, x0, w, 74, 26), h1.offsetHeight), mid = H / 2;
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
    const done = doneSet(), next = nextUp(), { id } = place();
    for (const a of app.querySelectorAll(".node")) {
      const n = tree.byId.get(a.dataset.id), isDone = done.has(n.id), isNext = n === next;
      a.className = `node ${isDone ? "done" : isNext ? "next" : n.ready ? "" : "wait"} ${n.id === id ? "sel" : ""} ${n.id === justDone ? "pop" : ""}`;
      a.innerHTML = `${isNext ? face() : ""}<b>${isDone ? icon("check") : ""}<span>${esc(n.name)}</span><span class="sr">${isDone ? "selesai" : isNext ? "berikutnya" : n.ready ? "" : "belum ditulis"}</span></b>`;
      n.id === id ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
    }
    app.querySelectorAll(".lit").forEach(p => p.classList.toggle("on", !p.dataset.from || done.has(p.dataset.from)));
    const count = tree.order.filter(n => done.has(n.id)).length;
    $(".world small").textContent = !tree.order.length ? "" : count === tree.order.length ? "Semua konsep selesai" : count ? `${count} dari ${tree.order.length} konsep selesai` : `${tree.order.length} konsep`;
  }

  const stateLine = () => {
    if (course.status === "done") return "";
    if (course.status === "failed") return `<div class="state"><span>Penulisan terhenti. ${esc(course.message)}</span>${FILE ? "" : '<button id="resume">Lanjutkan</button>'}</div>`;
    const ready = course.concepts.filter(c => c.ready).length;
    return `<div class="state" role="status">${course.status === "queued" ? "Menunggu giliran." : !course.concepts.length ? "Sedang memecah topik jadi konsep. Biasanya beberapa menit." : `${ready} dari ${course.concepts.length} materi sudah jadi. Yang garisnya putus-putus masih ditulis.`}</div>`;
  };

  function drawCourse() {
    tree = buildTree(course.concepts);
    app.innerHTML = `<div class="course"><section class="canvas" aria-label="Peta konsep">
      <div class="float tl">${FILE && !SHELF ? "" : `<a class="tool" href="${home}" data-go>STUD</a>`}</div>
      <div class="float tr">${FILE || course.status !== "done" ? "" : `<a class="tool" href="/api/courses/${course.slug}/export">Unduh</a>`}</div>
      <div class="world"><svg class="edges"></svg><h1>${esc(course.name)}<small></small></h1>${tree.order.map(n => `<a class="node" data-go data-id="${esc(n.id)}" href="${esc(href(n.id))}" style="--c:${n.ink}"><b>${esc(n.name)}</b></a>`).join("")}</div>
      <div class="float br"><button class="tool" data-z="1.3" aria-label="Perbesar">${icon("plus")}</button><button class="tool" data-z=".77" aria-label="Perkecil">${icon("minus")}</button><button class="tool" data-z="0" aria-label="Lihat semua">${icon("fit")}</button></div>
      ${stateLine()}</section><aside class="panel" aria-label="Materi"></aside></div>`;
    refresh();
    layCanvas();
    refresh();
    bindCanvas($(".canvas"));
    $("#resume")?.addEventListener("click", resume);
  }

  function bindCanvas(c) {
    const touch = new Map();
    let moved = 0, W = c.clientWidth, H = c.clientHeight;
    const at = e => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    c.addEventListener("pointerdown", e => { if (e.button || e.target.closest(".float, .state")) return; if (!touch.size) moved = 0; touch.set(e.pointerId, at(e)); });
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
      } else { view.x += b[0] - a[0]; view.y += b[1] - a[1]; apply(); }
    });
    const up = e => { touch.delete(e.pointerId); if (!touch.size) c.classList.remove("drag"); };
    addEventListener("pointerup", up); addEventListener("pointercancel", up);
    c.addEventListener("dragstart", e => e.preventDefault());
    c.addEventListener("click", e => { if (moved >= 7) { e.preventDefault(); e.stopPropagation(); moved = 0; } }, true);
    c.addEventListener("wheel", e => {
      e.preventDefault();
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
      c.inert = phone.matches && !!run;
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

  function openLesson(id) {
    const n = tree.byId.get(id), panel = $(".panel");
    if (run?.n.id === id && run.n.ready && $(".sheet")) return;
    panel.style.setProperty("--ink", n.ink);
    panel.innerHTML = `<div class="sheet" style="--c:${n.ink}"><div class="top"><button class="x" data-close aria-label="Kembali ke peta">${icon("x")}</button><div class="track" role="progressbar" aria-label="${esc(n.name)}" aria-valuemin="0" aria-valuemax="100"><i></i></div></div><div class="stage"></div><div class="foot"></div></div>`;
    run = { n, queue: [...n.cards], at: 0, ask: 0, hit: 0 };
    if (n.ready) return showCard();
    run.n = { ...n, ready: false };
    $(".stage").innerHTML = `<div class="card end">${face("think")}<h2 tabindex="-1">${esc(n.name)}</h2><p>${course.status === "failed" ? "Materi ini belum sempat ditulis." : "Materinya masih ditulis. Halaman ini terbuka sendiri kalau sudah jadi."}</p></div>`;
    $(".foot").innerHTML = '<button class="btn quiet" data-close>Kembali ke peta</button>';
  }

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
    chart: c => `<div class="chart">${c.series.map(s => `<div class="row"><span>${rich(s)}</span><b></b><div class="bar"><i></i></div></div>`).join("")}<div><label for="stop"></label><input id="stop" type="range" min="0" max="${c.stops.length - 1}" value="0"></div></div>`,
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
    Object.assign(run, { frame: 0, answered: !["choice", "order", "match"].includes(c.type), state: null });
    progress();
    const body = $(".stage");
    body.innerHTML = `<div class="card t-${c.type}"><h2 tabindex="-1">${rich(c.title)}</h2>${c.text ? `<p>${rich(c.text)}</p>` : ""}${c.type === "say" ? "" : `<div class="act">${DRAW[c.type](c)}</div>`}</div>`;
    body.scrollTop = 0;
    if (c.type === "flow") layFlow(c);
    if (c.type === "chart") { const s = $("#stop"); s.oninput = () => showStop(c, +s.value); showStop(c, 0); }
    if (c.frames.length) showFrame(0);
    foot();
    $("h2", body).focus({ preventScroll: true });
  }
  const progress = () => {
    const p = Math.round(run.at / run.queue.length * 100), t = $(".track");
    t.setAttribute("aria-valuenow", p); t.firstChild.style.width = Math.max(4, p) + "%";
  };
  function foot(tell) {
    const f = $(".foot"), c = run.card;
    f.className = "foot " + (tell ? tell.ok ? "ok" : "no" : "");
    f.innerHTML = `<div aria-live="polite">${tell ? `<div class="tell">${face(tell.ok ? "happy" : "oops")}<strong>${tell.ok ? shuffle(["Betul!", "Kena!", "Mantap!"])[0] : "Belum tepat"}</strong><p>${tell.html}</p></div>` : ""}</div>`
      + (c.type === "order" && !run.answered ? '<button class="btn" data-check disabled>Cek urutan</button>' : `<button class="btn" data-next ${run.answered ? "" : "disabled"}>${run.answered ? "Lanjut" : c.type === "match" ? "Pasangkan semuanya" : "Pilih satu"}</button>`);
    if (tell) $(".stage").scrollTop = 0;
  }
  function answer(ok, html) {
    run.answered = true; run.ask++;
    if (ok) run.hit++;
    else run.queue.push(run.queue[run.at]);  /* yang salah muncul lagi di akhir */
    foot({ ok, html });
    if (ok) burst($(".foot .face"), 9);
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
      const box = $(".cells"), old = [...box.children].map(e => ({ v: e.dataset.v, x: e.offsetLeft, y: e.offsetTop, used: false }));
      box.innerHTML = f.values.map((v, j) => `<div class="cell ${on.has(String(j)) ? "on" : ""}" data-v="${esc(v)}"><b>${rich(v) || "&nbsp;"}</b>${c.numbered ? `<small>${j}</small>` : ""}</div>`).join("");
      if (old.length) [...box.children].forEach((e, j) => {
        const was = old.filter(o => !o.used && o.v === e.dataset.v).sort((a, b) => Math.abs(old.indexOf(a) - j) - Math.abs(old.indexOf(b) - j))[0];
        if (!was) return e.classList.add("new");
        was.used = true;
        const dx = was.x - e.offsetLeft, dy = was.y - e.offsetTop;
        if ((dx || dy) && !calm.matches) e.animate([{ transform: `translate(${dx}px,${dy}px)` }, { transform: "none" }], { duration: 420, easing: "cubic-bezier(.3,.8,.3,1)" });
      });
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
    app.querySelectorAll("[data-frame]").forEach((b, j) => j === i ? b.setAttribute("aria-current", "step") : b.removeAttribute("aria-current"));
  }

  function showStop(c, i) {
    const s = c.stops[i], tops = c.stops.map(t => Math.max(...t.values, 1e-9)), max = Math.max(...tops);
    const top = c.series.length > 1 && max / Math.min(...tops) > 40 ? tops[i] : max;
    app.querySelectorAll(".chart .row").forEach((r, j) => { $("b", r).textContent = `${num(s.values[j])}${c.unit ? " " + c.unit : ""}`; $("i", r).style.width = s.values[j] / top * 100 + "%"; });
    $(".chart label").textContent = s.label;
    $("#stop").setAttribute("aria-valuetext", s.label);
  }

  /* Graf kecil: berlapis dari atas ke bawah, atau melingkar kalau alurnya kembali ke awal */
  function layFlow(c) {
    const box = $(".flow"), W = Math.min(box.parentElement.clientWidth, 500), pos = new Map();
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
      const N = c.nodes.length, ring = [c.nodes[0].id];
      while (ring.length < N) ring.push(out(ring.at(-1)).find(x => !ring.includes(x)) ?? c.nodes.find(n => !ring.includes(n.id)).id);
      nw = Math.min(124, W * .33);
      const rx = (W - nw) / 2 - 4, ry = Math.max(92, N * 25);
      H = ry * 2 + 64;
      ring.forEach((id, i) => { const a = i / N * 2 * Math.PI - Math.PI / 2; pos.set(id, [W / 2 + rx * Math.cos(a), H / 2 + ry * Math.sin(a)]); });
    } else {
      const rows = [];
      c.nodes.forEach(n => (rows[lv.get(n.id)] ||= []).push(n.id));
      const most = Math.max(...rows.map(r => r.length)), gap = rows.length > 5 ? 74 : 90;
      nw = Math.min(170, W / most - 12);
      H = (rows.length - 1) * gap + 56;
      rows.forEach((r, y) => {
        const pull = id => { const s = c.edges.filter(e => e.target === id && pos.has(e.source)).map(e => pos.get(e.source)[0]); return s.length ? s.reduce((a, b) => a + b) / s.length : W / 2; };
        if (y) r.sort((a, b) => pull(a) - pull(b));
        r.forEach((id, i) => pos.set(id, [W * (i + .5) / r.length, 28 + y * gap]));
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
      const skip = !loop && lv.get(e.target) - lv.get(e.source) > 1 && Math.abs(P[0] - Q[0]) < 30;
      const mid = [(P[0] + Q[0]) / 2 + (skip ? W * .36 : 0), (P[1] + Q[1]) / 2], a = rim(e.source, skip ? mid : Q), b = rim(e.target, skip ? mid : P);
      lines += `<path class="e" data-a="${esc(e.source)}" data-b="${esc(e.target)}" marker-end="url(#tip)" d="M${a}${skip ? `Q${mid} ` : "L"}${b}"/>`;
      if (e.label) labels += `<span class="l" style="left:${skip ? (a[0] + 2 * mid[0] + b[0]) / 4 : (a[0] + b[0]) / 2}px;top:${(a[1] + b[1]) / 2}px">${rich(e.label)}</span>`;
    }
    $("svg", box).insertAdjacentHTML("beforeend", lines);
    box.insertAdjacentHTML("beforeend", labels);
  }

  function burst(el, count) {
    if (calm.matches || !el) return;
    const r = el.getBoundingClientRect(), inks = [run.n.ink, "#fff", ...INKS];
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
    $(".stage").innerHTML = `<div class="card end">${face("happy")}<h2 tabindex="-1">${up ? `${esc(n.name)} selesai!` : "Semua konsep selesai!"}</h2>
      ${n.summary?.length ? `<ul>${n.summary.map(s => `<li>${icon("check")}<span>${rich(s)}</span></li>`).join("")}</ul>` : ""}
      ${refs.length ? `<details><summary>Sumber materi ini</summary><ul>${refs.map(r => `<li>${/^https?:\/\//.test(r.url) ? `<a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}${r.locator ? `, ${esc(r.locator)}` : ""}</li>`).join("")}</ul></details>` : ""}</div>`;
    const f = $(".foot");
    f.className = "foot";
    f.innerHTML = `<div class="pair">${up ? `<a class="btn" data-go href="${esc(href(up.id))}">Lanjut ke ${esc(up.name)}</a>` : ""}<button class="btn ${up ? "quiet" : ""}" data-close>Lihat peta</button></div>`;
    if (!phone.matches) { refresh(run.fresh); run.fresh = null; }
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
    if (phone.matches) { const up = nextUp(); frame((fresh && up?.id) || id, true); }
    app.querySelector(`.node[data-id="${CSS.escape(id || "")}"]`)?.focus({ preventScroll: true });
  }

  app.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b || b.disabled) return;
    if ("close" in b.dataset) go(href(""));
    if (!run?.card) return;
    if (b.dataset.pick) pick(b);
    else if (b.dataset.seq) sequence(b);
    else if (b.dataset.pair) pair(b);
    else if (b.dataset.frame) showFrame(+b.dataset.frame);
    else if ("check" in b.dataset) check();
    else if ("next" in b.dataset) next();
  });
  addEventListener("keydown", e => {
    if (!run || e.ctrlKey || e.metaKey || e.altKey) return;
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
    return `<svg viewBox="0 -2 ${W} ${H + 4}" style="width:min(100%,${W * 1.35}px)" aria-hidden="true">${t.order.flatMap(n => n.kids.map(k => `<path d="${curve(n.x + 34, n.y, k.x, k.y)}" fill="none" stroke="${done.has(n.id) ? n.ink : "#4a4d58"}" stroke-width="2.5"/>`)).join("")}${t.order.map(n => `<rect x="${n.x}" y="${n.y - 6}" width="34" height="12" rx="4.5" fill="${done.has(n.id) ? n.ink : "#292b32"}" stroke="${ready.has(n.id) ? n.ink : "#4a4d58"}" stroke-width="2"/>`).join("")}</svg>`;
  }
  async function drawHome() {
    const [list, config] = SHELF ? [SHELF.rows, {}] : await Promise.all([api("/api/courses"), api("/api/config")]);
    const state = c => {
      if (c.status === "failed") return "Terhenti, bisa dilanjutkan";
      if (c.status === "queued") return "Menunggu giliran";
      if (c.status === "running") return c.total ? `Sedang ditulis, ${c.ready} dari ${c.total} siap` : "Sedang dipecah jadi konsep";
      const d = c.ready_ids.filter(x => doneSet(c.slug).has(x)).length;
      return d ? `${d} dari ${c.total} konsep selesai` : `${c.total} konsep`;
    };
    const form = config.can_create ? `<form id="new"><div class="main"><input id="name" aria-label="Topik" required minlength="3" maxlength="120" autocomplete="off" placeholder="Misalnya: cara kerja jantung"><button class="btn">Buat peta</button></div>
        <details><summary>Atur lebih detail</summary><div class="more"><label><span>Yang perlu dibahas, dan untuk siapa</span><textarea id="desc" rows="1" maxlength="2000"></textarea></label>
        <label><span>Bahasa</span><select id="lang"><option>Bahasa Indonesia</option><option>English</option></select></label>
        <label><span>Jumlah konsep</span><select id="max"><option value="6">Paling banyak 6</option><option value="12">Paling banyak 12</option><option value="0">Sebanyak perlunya</option></select></label></div></details>
        ${config.needs_token ? '<label class="token"><span>Token admin</span><input id="token" type="password" autocomplete="current-password" required></label>' : ""}
        <p class="err" id="err" role="alert" hidden></p></form>` : "";
    /* Di server publik katalog yang utama; membuat peta hanya untuk pemegang token */
    app.innerHTML = `<div class="home"><div class="hello">${face("think")}<h1>Mau belajar apa?</h1></div>${config.needs_token ? "" : form}
      <section class="shelf"><div class="find"><h2>Katalog</h2>${list.length > 5 ? '<input id="find" type="search" aria-label="Cari di katalog" placeholder="Cari topik atau konsep">' : ""}</div><div id="rows"></div></section>${config.needs_token ? `<details class="admin"><summary>Buat peta baru (khusus admin)</summary>${form}</details>` : ""}</div>`;
    const shelf = q => {
      const hit = list.filter(c => `${c.name} ${c.description} ${c.subject} ${c.names.join(" ")}`.toLowerCase().includes(q));
      const groups = Map.groupBy ? Map.groupBy(hit, c => c.subject) : hit.reduce((m, c) => m.set(c.subject, [...(m.get(c.subject) || []), c]), new Map());
      $("#rows").innerHTML = [...groups].sort(([a], [b]) => (a === "Lainnya") - (b === "Lainnya") || a.localeCompare(b)).map(([subject, all]) => `<section class="group"><h3>${esc(subject)}</h3><div class="trees">${all.map(c => `<a data-go href="${courseUrl(esc(c.slug))}"><div><h4>${esc(c.name)}</h4><p>${state(c)}</p></div>${mini(c)}</a>`).join("")}</div></section>`).join("")
        || `<p class="none">${q ? "Tidak ada yang cocok. Coba kata lain." : "Belum ada materi."}</p>`;
    };
    shelf("");
    $("#find")?.addEventListener("input", e => shelf(e.target.value.trim().toLowerCase()));
    $("#new")?.addEventListener("submit", async e => {
      e.preventDefault();
      const v = id => document.getElementById(id)?.value.trim() || "", err = $("#err"), b = $(".btn", e.target);
      b.disabled = true; err.hidden = true;
      try {
        const { slug } = await api("/api/courses", { course_name: v("name"), course_description: v("desc"), course_language: v("lang"), max_concepts: +v("max") }, v("token"));
        go("/c/" + slug);
      } catch (x) { err.textContent = x.message; err.hidden = false; b.disabled = false; }
    });
    if (list.some(c => ["queued", "running"].includes(c.status))) timer = setTimeout(() => {
      if (!document.activeElement?.closest("#new") && !$("#name")?.value && !$("#find")?.value) draw();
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
    try { await api(`/api/courses/${course.slug}/resume`, {}, token); course = null; draw(); } catch (e) { alert(e.message); }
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
      drawCourse(); show(false);
    }, 5000);
  }
  /* Samakan panel dengan alamat */
  function show(glide) {
    const { id } = place(), n = tree.byId.get(id);
    document.title = n ? `${n.name} · ${course.name}` : course.name;
    if (n) { openLesson(id); $(".course").classList.add("open"); $(".canvas").inert = phone.matches; refresh(); if (!phone.matches) frame(id, glide); }
    else if (run) closeLesson();
    if (!n && !glide) frame(nextUp()?.id, false);
    poll();
  }
  async function draw() {
    clearTimeout(timer);
    const { slug } = place();
    try {
      if (!slug) { course = run = null; document.title = "STUD"; return await drawHome(); }
      if (course?.slug === slug && $(".course")) return show(true);
      run = null;
      course = SHELF ? SHELF.courses.find(c => c.slug === slug) : FILE || await api("/api/courses/" + slug);
      if (!course) throw Object.assign(new Error(), { status: 404 });
      drawCourse();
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
    go(a.getAttribute("href"));
  });
  addEventListener("popstate", draw);
  Promise.race([document.fonts.load("600 16px Rubik"), new Promise(r => setTimeout(r, 1500))]).finally(draw);
}
