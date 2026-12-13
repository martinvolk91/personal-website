"use strict";
// Review UI for the car catalogue. No build step: plain DOM + fetch.

const PER_PAGE = 24;
const STATUS_LABEL = { pending: "pending", accepted: "accepted", rejected: "rejected" };
const COLOUR_CSS = {
  WEI: "#f5f5f2", GEL: "#e2c25a", ORA: "#ef8a24", ROT: "#c62828", VIO: "#7b3fa0", BLA: "#2456b4",
  GRU: "#2e7d32", GRA: "#9ea2a8", BRA: "#7a4a26", SCH: "#151515",
  BUN: "linear-gradient(135deg,#c62828 0 33%,#e2c25a 33% 66%,#2456b4 66%)",
};

const S = {
  meta: null, progress: {}, cls: null, cards: [], list: [], page: 0, focus: 0,
  status: "all", flagged: false, view: "", boxes: true, modal: false, raw: false,
};
const $ = (sel) => document.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const pct = (v) => `${(v * 100).toFixed(2)}%`;
const conf = (v) => (v == null ? "" : Number(v).toFixed(2));

// ---- server --------------------------------------------------------------
async function getJSON(url) {
  const r = await fetch(url);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.status);
  return j;
}
let queue = Promise.resolve(); // keep actions in order, one at a time
function post(url, body) {
  const p = queue.then(async () => {
    const r = await fetch(url, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.status);
    return j;
  });
  queue = p.catch(() => {});
  return p;
}
let toastTimer;
function toast(msg, err = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = err ? "err" : "";
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.hidden = true), err ? 6000 : 2200);
}

// ---- state <-> URL hash ------------------------------------------------------
function readHash() {
  const h = new URLSearchParams(location.hash.slice(1));
  S.cls = h.get("c") || S.cls;
  S.page = Math.max(0, (parseInt(h.get("p"), 10) || 1) - 1);
  S.status = h.get("s") || "all";
  S.flagged = h.get("f") === "1";
  S.view = h.get("v") || "";
}
function writeHash() {
  const h = new URLSearchParams({ c: S.cls, p: S.page + 1, s: S.status });
  if (S.flagged) h.set("f", "1");
  if (S.view) h.set("v", S.view);
  history.replaceState(null, "", "#" + h);
}

// ---- data ----------------------------------------------------------------
async function loadClass(keepPage = false) {
  const data = await getJSON(`/api/cards?class_id=${encodeURIComponent(S.cls)}`);
  S.cards = data.cards;
  applyFilter(keepPage);
}
function applyFilter(keepPage = false) {
  S.list = S.cards.filter((c) =>
    (S.status === "all" || c.review.status === S.status) &&
    (!S.flagged || c.flags.length) &&
    (!S.view || c.review.view === S.view));
  const pages = Math.max(1, Math.ceil(S.list.length / PER_PAGE));
  if (!keepPage) S.page = 0;
  S.page = Math.min(S.page, pages - 1);
  S.focus = 0;
  writeHash();
  render();
}
const pageCards = () => S.list.slice(S.page * PER_PAGE, (S.page + 1) * PER_PAGE);
const focused = () => pageCards()[S.focus];

function replaceCard(c) {
  for (const arr of [S.cards, S.list]) {
    const i = arr.findIndex((x) => x.id === c.id);
    if (i >= 0) arr[i] = c;
  }
  const i = pageCards().findIndex((x) => x.id === c.id);
  const old = document.querySelector(`.card[data-i="${i}"]`);
  if (i >= 0 && old) old.replaceWith(cardEl(c, i));
  if (S.modal && focused() && focused().id === c.id) renderModal();
}

// ---- rendering -------------------------------------------------------------
function frameStyle(c, boxW, boxH) {
  // Fit the image aspect into a boxW x boxH area (percent or px), centred.
  const a = c.w && c.h ? c.w / c.h : 1.5, A = boxW / boxH;
  const fw = a >= A ? 1 : a / A, fh = a >= A ? A / a : 1;
  return { fw, fh, css: `left:${pct((1 - fw) / 2)};top:${pct((1 - fh) / 2)};width:${pct(fw)};height:${pct(fh)}` };
}
function boxesHtml(c) {
  if (!c.w || !c.h) return "";
  const one = (b, cls) => `<i class="bx ${cls}" style="left:${pct(b[0] / c.w)};top:${pct(b[1] / c.h)};` +
    `width:${pct((b[2] - b[0]) / c.w)};height:${pct((b[3] - b[1]) / c.h)}"></i>`;
  return [...c.plates.map((b) => one(b, "plate")), ...c.faces.map((b) => one(b, "face")),
    ...(c.car_box ? [one(c.car_box, "car")] : [])].join("");
}
const colourName = (code) => (S.meta && S.meta.colours[code]) || "";
function swatch(code) {
  const name = colourName(code);
  return `<span class="sw" style="background:${COLOUR_CSS[code] || "transparent"}"` +
    `${name ? ` title="${esc(code)} = ${esc(name)}"` : ""}></span>`;
}
function cardEl(c, i) {
  const el = document.createElement("div");
  el.className = `card st-${c.review.status}${i === S.focus ? " focus" : ""}`;
  el.dataset.i = i;
  const r = c.review, p = c.proposed;
  const fr = frameStyle(c, 3, 2);
  const moved = c.class_id !== c.orig_class_id ? ` <span class="moved">(was ${esc(c.orig_class_id)})</span>` : "";
  el.innerHTML = `
    <div class="pic">${c.has_blurred
      ? `<div class="frame" style="${fr.css}"><img src="/thumb/${encodeURIComponent(c.id)}" loading="lazy" alt="">${boxesHtml(c)}</div>`
      : `<div class="noimg">no blurred image</div>`}
      <span class="num">${i + 1}</span>
      ${r.status !== "pending" ? `<span class="badge">${STATUS_LABEL[r.status]}${r.blur_ok === false ? " · blur problem" : ""}</span>` : ""}
    </div>
    <div class="info">
      <div class="l1">
        <b class="${r.view !== p.view ? "chg" : ""}">${esc(r.view || "–")}</b><small>${conf(p.view_conf)}</small>
        ${swatch(r.colour)}<b class="${r.colour !== p.colour ? "chg" : ""}">${esc(r.colour || "–")}</b><span class="cname">${esc(colourName(r.colour))}</span><small>${conf(p.colour_conf)}</small>
      </div>
      <div class="flags">${c.flags.map((f) => `<span class="flag">${esc(f)}</span>`).join("")}</div>
      <div class="id" title="${esc(c.id)}">${esc(c.id)}${moved}${r.note ? " · " + esc(r.note) : ""}</div>
    </div>`;
  el.addEventListener("click", () => { setFocus(i); openModal(); });
  return el;
}
function renderHeader() {
  const ids = S.meta.classes.map((c) => c.id);
  for (const k of Object.keys(S.progress)) if (!ids.includes(k)) ids.push(k);
  $("#tabs").innerHTML = ids.map((id) => {
    const p = S.progress[id] || { accepted: 0, rejected: 0, pending: 0 };
    return `<button class="tab${id === S.cls ? " active" : ""}" data-c="${esc(id)}">${esc(id)}<span class="n">` +
      `<span class="acc" title="accepted">${p.accepted}</span>/<span class="rej" title="rejected">${p.rejected}</span>/` +
      `<span class="pen" title="pending">${p.pending}</span></span></button>`;
  }).join("");
  const p = S.progress[S.cls];
  if (!p) { $("#stats").textContent = ""; return; }
  const part = (k, n, label = k, title = "") =>
    `<span class="${n ? "" : "zero"}"${title ? ` title="${esc(title)}"` : ""}>${label} <b>${n}</b></span>`;
  $("#stats").innerHTML =
    `<span>${esc(S.cls)}: <b class="acc">${p.accepted}</b> accepted (${p.exportable} exportable), ` +
    `<b class="rej">${p.rejected}</b> rejected, <b>${p.pending}</b> pending (${p.pending_flagged} flagged) of ${p.total}</span>` +
    `<span>| accepted per view: ${S.meta.views.map((v) => part(v, p.views[v] || 0)).join(" · ")}</span>` +
    `<span>| per colour: ${Object.keys(S.meta.colours).map((k) =>
      part(k, p.colours[k] || 0, swatch(k) + k, `${k} = ${colourName(k)}`)).join(" · ")}</span>`;
}
function render() {
  renderHeader();
  const cards = pageCards();
  const grid = $("#grid");
  grid.replaceChildren(...cards.map(cardEl));
  if (!cards.length) grid.innerHTML = `<p>No images match this filter.</p>`;
  const pages = Math.max(1, Math.ceil(S.list.length / PER_PAGE));
  $("#pageinfo").textContent = `Page ${S.page + 1} / ${pages} · ${S.list.length} images`;
  $("#f-status").value = S.status;
  $("#f-flagged").checked = S.flagged;
  $("#f-view").value = S.view;
  if (S.modal) cards.length ? renderModal() : closeModal();
}
function setFocus(i) {
  const n = pageCards().length;
  if (!n) return;
  const next = Math.max(0, Math.min(n - 1, i));
  if (next !== S.focus) S.raw = false; // always start a card on the blurred image
  S.focus = next;
  document.querySelectorAll(".card.focus").forEach((e) => e.classList.remove("focus"));
  const el = document.querySelector(`.card[data-i="${S.focus}"]`);
  if (el) { el.classList.add("focus"); el.scrollIntoView({ block: "nearest" }); }
  if (S.modal) renderModal();
}
function columns() {
  const cards = [...document.querySelectorAll(".card")];
  if (!cards.length) return 1;
  const top = cards[0].offsetTop;
  const n = cards.findIndex((c) => c.offsetTop !== top);
  return n < 0 ? cards.length : n;
}
function gotoPage(delta) {
  const pages = Math.max(1, Math.ceil(S.list.length / PER_PAGE));
  const np = Math.max(0, Math.min(pages - 1, S.page + delta));
  if (np === S.page) return;
  S.page = np;
  S.focus = 0;
  writeHash();
  render();
  window.scrollTo(0, 0);
}

// ---- large view -----------------------------------------------------------
function openModal() {
  if (!focused()) return;
  S.modal = true;
  $("#modal").hidden = false;
  renderModal();
}
function closeModal() {
  S.modal = false;
  S.raw = false;
  $("#modal").hidden = true;
}
function renderModal() {
  const c = focused();
  if (!c) return;
  const r = c.review, p = c.proposed, src = c.source;
  const showRaw = S.raw && c.has_raw;
  $("#m-title").innerHTML = `<b>${S.focus + 1 + S.page * PER_PAGE}/${S.list.length}</b> ${esc(c.id)} · ` +
    `<span class="${r.status === "accepted" ? "acc" : r.status === "rejected" ? "rej" : ""}">${STATUS_LABEL[r.status]}</span>`;
  const img = $("#m-img");
  const url = `/img/${showRaw ? "raw" : "blurred"}/${encodeURIComponent(c.id)}`;
  if (img.getAttribute("src") !== url) img.src = url;
  if (c.has_raw) new Image().src = `/img/raw/${encodeURIComponent(c.id)}`; // preload for a fast toggle
  $("#m-area").classList.toggle("raw", showRaw);
  $("#m-rawtag").hidden = !showRaw;
  $("#m-raw").classList.toggle("on", showRaw);
  $("#m-raw").disabled = !c.has_raw;
  $("#m-boxes").innerHTML = boxesHtml(c);
  layoutModal();
  const row = (k, v) => `<tr><td>${k}</td><td>${v}</td></tr>`;
  $("#m-side").innerHTML = `
    <h3>Review</h3><table>
      ${row("Class", esc(r.class_id) + (c.class_id !== c.orig_class_id ? ` <span class="moved">(was ${esc(c.orig_class_id)})</span>` : ""))}
      ${row("View", `<b>${esc(r.view || "–")}</b> (suggested ${esc(p.view || "–")} ${conf(p.view_conf)}${p.azimuth_deg != null ? `, ${p.azimuth_deg}°` : ""})`)}
      ${row("Colour", `${swatch(r.colour)} <b>${esc(r.colour || "–")}</b> ${esc(colourName(r.colour))}<br>(suggested ${esc(p.colour || "–")} ${conf(p.colour_conf)}${p.colour_alternatives.length ? ", alternatives " + esc(p.colour_alternatives.join(", ")) : ""})`)}
      ${row("Blur OK", r.blur_ok == null ? "–" : r.blur_ok ? "yes" : "<b class=rej>no</b>")}
    </table>
    <h3>Flags</h3>${c.flags.length ? c.flags.map((f) => `<span class="flag">${esc(f)}</span>`).join("") : "none"}
    <h3>Automatic labels</h3><table>
      ${row("Usable", `${p.usable === false ? "<b class=rej>no</b>" : p.usable ? "yes" : "–"} ${conf(p.usable_score)} ${esc(p.reject_reason || "")}`)}
      ${row("Class outlier", conf(p.class_outlier))}
      ${row("Blur check", `${esc(c.blur_check || "–")} ${esc(c.blur_notes)}`)}
      ${row("Boxes", `${c.plates.length} plates, ${c.faces.length} faces`)}
    </table>
    <h3>Source</h3><table>
      ${row("Title", src.page_url ? `<a href="${esc(src.page_url)}" target="_blank" rel="noreferrer noopener">${esc(src.title || src.page_url)}</a>` : esc(src.title))}
      ${row("Author", esc(src.author))}
      ${row("Licence", esc(src.license))}
    </table>
    <h3>Note <kbd>i</kbd></h3><input id="m-note" value="${esc(r.note)}" placeholder="Press Enter to save">`;
  $("#m-note").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { act(c, { note: e.target.value }); e.target.blur(); }
  });
}
function layoutModal() {
  const c = focused();
  const area = $("#m-area");
  if (!c || !area.clientWidth) return;
  const fr = frameStyle(c, area.clientWidth, area.clientHeight);
  $("#m-frame").style.cssText = fr.css;
}
window.addEventListener("resize", () => S.modal && layoutModal());

// ---- class picker ---------------------------------------------------------
const P = { open: false, sel: 0, items: [] };
function openPicker() {
  if (!focused()) return;
  P.open = true;
  $("#picker").hidden = false;
  $("#p-filter").value = "";
  renderPicker();
  $("#p-filter").focus();
}
function closePicker() {
  P.open = false;
  $("#picker").hidden = true;
  $("#p-filter").blur();
}
function renderPicker() {
  const q = $("#p-filter").value.toLowerCase();
  P.items = S.meta.classes.filter((c) =>
    [c.id, c.make, c.model, c.generation].join(" ").toLowerCase().includes(q));
  P.sel = Math.min(P.sel, Math.max(0, P.items.length - 1));
  $("#p-list").innerHTML = P.items.map((c, i) =>
    `<li class="${i === P.sel ? "sel" : ""}" data-i="${i}"><b>${esc(c.id)}</b> – ${esc(c.make)} ${esc(c.model)} ${esc(c.generation)} (${esc(c.years)})</li>`).join("");
}
function pickClass(i) {
  const cls = P.items[i];
  const c = focused();
  closePicker();
  if (cls && c && cls.id !== c.review.class_id) act(c, { class_id: cls.id });
}
$("#p-filter").addEventListener("input", () => { P.sel = 0; renderPicker(); });
$("#p-list").addEventListener("click", (e) => {
  const li = e.target.closest("li");
  if (li) pickClass(+li.dataset.i);
});
function pickerKey(e) {
  if (e.key === "Escape") closePicker();
  else if (e.key === "ArrowDown") { P.sel = Math.min(P.items.length - 1, P.sel + 1); renderPicker(); }
  else if (e.key === "ArrowUp") { P.sel = Math.max(0, P.sel - 1); renderPicker(); }
  else if (e.key === "Enter") pickClass(P.sel);
  else return;
  e.preventDefault();
}

// ---- actions --------------------------------------------------------------
function act(c, changes, advance = false) {
  if (!c) return;
  post("/api/review", { id: c.id, changes })
    .then((res) => { S.progress = res.progress; replaceCard(res.card); renderHeader(); })
    .catch((err) => toast(`${c.id}: ${err.message}`, true));
  if (advance) setFocus(S.focus + 1);
}
function acceptUnflagged() {
  const ids = pageCards().filter((c) => c.review.status === "pending" && !c.flags.length).map((c) => c.id);
  if (!ids.length) return toast("No pending cards without flags on this page.");
  if (!confirm(`Accept ${ids.length} pending card${ids.length === 1 ? "" : "s"} without flags?`)) return;
  post("/api/accept-unflagged", { ids })
    .then((res) => {
      S.progress = res.progress;
      res.cards.forEach(replaceCard);
      renderHeader();
      toast(`${res.cards.length} accepted${res.skipped.length ? `, ${res.skipped.length} skipped` : ""}`);
    })
    .catch((err) => toast(err.message, true));
}
function editNote() {
  const c = focused();
  if (!c) return;
  const note = prompt(`Note for ${c.id}`, c.review.note || "");
  if (note !== null) act(c, { note });
}
function toggleBoxes() {
  S.boxes = !S.boxes;
  document.body.classList.toggle("noboxes", !S.boxes);
  $("#f-boxes").checked = S.boxes;
}
function toggleRaw() {
  if (!S.modal) openModal();
  S.raw = !S.raw;
  renderModal();
}

document.addEventListener("keydown", (e) => {
  if (P.open) return pickerKey(e);
  const tag = e.target.tagName;
  if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") {
    if (e.key === "Escape") e.target.blur();
    return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  const c = focused();
  const colour = S.meta.colour_keys[k];
  if (k === "ArrowRight") setFocus(S.focus + 1);
  else if (k === "ArrowLeft") setFocus(S.focus - 1);
  else if (k === "ArrowDown") setFocus(S.focus + (S.modal ? 1 : columns()));
  else if (k === "ArrowUp") setFocus(S.focus - (S.modal ? 1 : columns()));
  else if (k === "PageDown") gotoPage(1);
  else if (k === "PageUp") gotoPage(-1);
  else if (k === "Escape") closeModal();
  else if (k === "Enter" || k === " ") (S.modal ? closeModal() : openModal());
  else if (k === "a" && e.shiftKey) acceptUnflagged();
  else if (k === "a") act(c, { status: "accepted", blur_ok: true }, true);
  else if (k === "r") act(c, { status: "rejected" }, true);
  else if (k === "p") act(c, { status: "pending" });
  else if (k === "b") act(c, { status: "rejected", blur_ok: false, note: c?.review.note || "Blur problem" }, true);
  else if (k === "c") openPicker();
  else if (k === "i") editNote();
  else if (k === "x") toggleRaw();
  else if (k === "k") toggleBoxes();
  else if (k === "?" || k === "h") $("#legend").classList.toggle("hidden");
  else if (/^[1-9]$/.test(k) && S.meta.views[+k - 1]) act(c, { view: S.meta.views[+k - 1] });
  else if (colour) act(c, { colour });
  else return;
  e.preventDefault();
});

// ---- controls and start -----------------------------------------------------
$("#tabs").addEventListener("click", (e) => {
  const b = e.target.closest(".tab");
  if (b && b.dataset.c !== S.cls) { S.cls = b.dataset.c; closeModal(); loadClass(); }
});
$("#f-status").addEventListener("change", (e) => { S.status = e.target.value; applyFilter(); e.target.blur(); });
$("#f-flagged").addEventListener("change", (e) => { S.flagged = e.target.checked; applyFilter(); e.target.blur(); });
$("#f-view").addEventListener("change", (e) => { S.view = e.target.value; applyFilter(); e.target.blur(); });
$("#f-boxes").addEventListener("change", (e) => { if (e.target.checked !== S.boxes) toggleBoxes(); e.target.blur(); });
$("#prev").addEventListener("click", () => gotoPage(-1));
$("#next").addEventListener("click", () => gotoPage(1));
$("#help-btn").addEventListener("click", () => $("#legend").classList.toggle("hidden"));
$("#m-close").addEventListener("click", closeModal);
$("#m-raw").addEventListener("click", toggleRaw);
$("#modal").addEventListener("click", (e) => { if (e.target.id === "modal") closeModal(); });
window.addEventListener("hashchange", () => { closeModal(); readHash(); loadClass(true); });

async function start() {
  S.meta = await getJSON("/api/meta");
  S.progress = await getJSON("/api/progress");
  $("#f-view").insertAdjacentHTML("beforeend", S.meta.views.map((v) => `<option>${esc(v)}</option>`).join(""));
  $("#legend-views").innerHTML = S.meta.views.map((v, i) => `<span class="ck"><kbd>${i + 1}</kbd> ${esc(v)}</span>`).join("");
  $("#legend-colours").innerHTML = Object.entries(S.meta.colour_keys).map(([key, code]) =>
    `<span class="ck"><kbd>${esc(key)}</kbd> ${swatch(code)} ${esc(code)} <small>${esc(colourName(code))}</small></span>`).join("");
  readHash();
  if (!S.cls) {
    // first class with pending work, else the first class
    const ids = S.meta.classes.map((c) => c.id);
    S.cls = ids.find((id) => (S.progress[id] || {}).pending) || ids[0];
  }
  await loadClass(true);
}
start().catch((err) => toast(`Could not start: ${err.message}`, true));
