"use strict";
/* LNM B6 UI - chi dung textContent/DOM de tranh chen ma tu du lieu. */
const TOKEN = document.querySelector('meta[name="lnm-token"]').content;
const I18N = {
  vi: {dashboard:"Tổng quan", subnets:"Subnet / dải IP", run:"Chạy quy trình", discovery:"Discovery", linkspeed:"Link Speed", topology:"Topology", alerts:"Trung tâm cảnh báo", reports:"Báo cáo", history:"Lịch sử chạy", settings:"Cài đặt", language:"Ngôn ngữ", lan:"Mạng thật", bandwidth:"Băng thông", monitor:"Giám sát"},
  en: {dashboard:"Dashboard", subnets:"Subnets / IP ranges", run:"Run workflow", discovery:"Discovery", linkspeed:"Link Speed", topology:"Topology", alerts:"Alert Center", reports:"Reports", history:"Run history", settings:"Settings", language:"Language", lan:"Live LAN", bandwidth:"Bandwidth", monitor:"Monitoring"}
};
let lang = "vi"; try { lang = localStorage.getItem("lnm_lang") || "vi"; } catch (e) {}
const t = k => (I18N[lang] && I18N[lang][k]) || I18N.vi[k] || k;
const SCREENS = ["lan","monitor","dashboard","subnets","run","discovery","linkspeed","bandwidth","topology","alerts","reports","history","settings"];
const NAV_GROUPS = [["g_mon", ["dashboard","monitor","topology","alerts"]], ["g_net", ["lan","discovery","subnets","linkspeed","bandwidth"]], ["g_ops", ["run","reports","history"]], ["g_sys", ["settings"]]];
const GRP = {vi: {g_mon: "Giám sát", g_net: "Hạ tầng mạng", g_ops: "Vận hành", g_sys: "Hệ thống"}, en: {g_mon: "Monitoring", g_net: "Network", g_ops: "Operations", g_sys: "System"}};
const S = {screen:"dashboard", subnets:[], state:null, sel:null, pollTimer:null, filter:{status:"", q:""}};

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") el.className = v; else if (k.startsWith("on")) el.addEventListener(k.slice(2), v); else if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) { if (c === null || c === undefined || c === false) continue; el.append(c.nodeType ? c : document.createTextNode(String(c))); }
  return el;
}
const led = (kind, label) => h("span", {class: "led " + kind, role: "img", "aria-label": label});   // B8.5: den trang thai (on = xanh nhay)
const badge = (txt, cls) => h("span", {class: "badge s-" + (cls || txt)}, txt);
const NA = msg => h("div", {class: "empty"}, badge("NOT AVAILABLE", "NA"), h("p", {}, msg || "Chưa có dữ liệu."));
function fmtTime(s) { if (!s) return "—"; try { const d = new Date(s); return isNaN(d) ? s : d.toLocaleString("vi-VN"); } catch (e) { return s; } }

async function api(path, body) {
  const opt = body === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json", "X-LNM-Token": TOKEN}, body: JSON.stringify(body)};
  const r = await fetch(path, opt);
  let j = null; try { j = await r.json(); } catch (e) {}
  if (!r.ok) { const m = (j && j.error && j.error.message) || ("Lỗi " + r.status); const err = new Error(m); err.code = j && j.error && j.error.code; throw err; }
  return j;
}
function showError(e) { const m = document.getElementById("main"); m.prepend(h("div", {class: "note crit", role: "alert"}, "Lỗi: ", e.message || String(e))); toast(e.message || String(e), "err"); }

/* ---------------- khung ---------------- */
function renderNav() {
  const nav = document.getElementById("nav"); nav.replaceChildren();
  for (const [g, items] of NAV_GROUPS) {
    nav.append(h("div", {class: "nav-group"}, (GRP[lang] || GRP.vi)[g]));
    for (const s of items) nav.append(h("a", {class: S.screen === s ? "on" : "", "data-screen": s, tabindex: "0", role: "link", "aria-current": S.screen === s ? "page" : null, onclick: () => go(s), onkeydown: ev => { if (ev.key === "Enter") go(s); }}, t(s)));
  }
  document.getElementById("crumb").textContent = t(S.screen);
}
function renderSubnetSel() {
  const sel = document.getElementById("subnetSel"); sel.replaceChildren();
  for (const s of S.subnets) sel.append(h("option", {value: s.subnet_id}, s.cidr + " — " + s.name));
  if (!S.subnets.length) sel.append(h("option", {value: ""}, "(chưa có subnet)"));
  if (S.sel && S.subnets.some(s => s.subnet_id === S.sel)) sel.value = S.sel; else { S.sel = S.subnets.length ? S.subnets[0].subnet_id : null; if (S.sel) sel.value = S.sel; }
}
function renderJobBadge(job) {
  const b = document.getElementById("jobBadge");
  if (!job) { b.className = "badge job-idle"; b.textContent = "Chưa chạy"; return; }
  b.className = "badge " + (job.state === "RUNNING" ? "job-run" : "s-" + job.state); b.textContent = "Tác vụ: " + job.state;
}
async function go(screen) {
  S.screen = screen; renderNav();
  const main = document.getElementById("main"); main.replaceChildren(h("p", {class: "sub"}, "Đang tải…"));
  try { await SCR[screen](main); } catch (e) { main.replaceChildren(); showError(e); }
  main.focus({preventScroll: true});
}
function title(main, name, sub) { main.replaceChildren(h("h1", {}, name), sub ? h("p", {class: "sub"}, sub) : null); }

/* B9: thong bao ket qua, trang thai dang xu ly, phan trang bang (chi DOM/textContent). */
function toast(msg, kind) {
  const box = document.getElementById("toasts"); if (!box) return;
  const el = h("div", {class: "toast" + (kind ? " " + kind : ""), role: kind === "err" ? "alert" : "status"}, msg);
  box.append(el); while (box.children.length > 4) box.firstChild.remove();
  setTimeout(() => el.remove(), kind === "err" ? 7000 : 3500);
}
async function busy(btn, fn) { btn.disabled = true; btn.classList.add("loading"); try { return await fn(); } finally { btn.disabled = false; btn.classList.remove("loading"); } }
function pager(total, st, size, redraw) {
  const pages = Math.max(1, Math.ceil(total / size)); if (st.p >= pages) st.p = pages - 1;
  if (total <= size) return null;
  return h("div", {class: "pager"}, h("span", {class: "sub"}, (st.p * size + 1) + "–" + Math.min(total, (st.p + 1) * size) + " / " + total),
    h("button", {class: "sec sm", disabled: st.p === 0, onclick: () => { st.p--; redraw(); }}, "‹ Trước"), h("span", {}, "Trang " + (st.p + 1) + "/" + pages),
    h("button", {class: "sec sm", disabled: st.p >= pages - 1, onclick: () => { st.p++; redraw(); }}, "Sau ›"));
}
/* rows: [{cls, tds:[<td>...]}]; luon loc/sap xep truoc khi truyen vao (phan trang chi cat trang). */
function pagedTable(heads, rows, opt) {
  const o = opt || {}, size = o.size || 25, st = {p: 0}, wrap = h("div");
  const draw = () => wrap.replaceChildren(h("div", {class: "tablewrap"}, h("table", {id: o.id}, h("thead", {}, h("tr", {}, heads.map(x => h("th", {}, x)))),
    h("tbody", {}, rows.slice(st.p * size, (st.p + 1) * size).map(r => h("tr", {class: r.cls || ""}, r.tds))))), ...[pager(rows.length, st, size, draw)].filter(Boolean));
  draw(); return wrap;
}
const kpi = (label, value, sub, tone, small) => h("div", {class: "kpi " + (tone || "")}, h("div", {class: "kpi-l"}, label), h("div", {class: "kpi-v" + (small ? " sm" : "")}, value), h("div", {class: "kpi-s"}, sub || "\u00a0"));
const LVL = {CRITICAL: "Nghiêm trọng", WARNING: "Cảnh báo", INFO: "Thông tin"};

/* ---------------- Dashboard ---------------- */
const IPS = ["ACTIVE","LIKELY_IN_USE","POSSIBLY_FREE","UNKNOWN","EXCLUDED"];
function donut(segs, total, label) {
  const NS = "http://www.w3.org/2000/svg", el = (n, a) => { const e = document.createElementNS(NS, n); for (const [x, y] of Object.entries(a || {})) e.setAttribute(x, y); return e; };
  const R = 52, C = 2 * Math.PI * R, svg = el("svg", {viewBox: "0 0 140 140", role: "img", "aria-label": label});
  svg.append(el("circle", {cx: 70, cy: 70, r: R, class: "dn-bg"})); let acc = 0;
  for (const s of segs) { if (!s.n) continue; const len = C * s.n / total; svg.append(el("circle", {cx: 70, cy: 70, r: R, class: "dn-seg " + s.cls, "stroke-dasharray": len + " " + (C - len), "stroke-dashoffset": -acc, transform: "rotate(-90 70 70)"})); acc += len; }
  const n = el("text", {x: 70, y: 74, "text-anchor": "middle", class: "dn-n"}); n.textContent = String(total);
  const l = el("text", {x: 70, y: 92, "text-anchor": "middle", class: "dn-l"}); l.textContent = "thiết bị";
  svg.append(n, l); return svg;
}
async function dashboard(main) {
  const d = await api("/api/dashboard"); title(main, t("dashboard"), "Chế độ: " + d.mode_label + " — dữ liệu mẫu (fixture), không quét mạng thật.");
  const [mon, al, lanDb] = await Promise.all([api("/api/monitor").catch(() => null), api("/api/alerts").catch(() => null), api("/api/lan").catch(() => null)]);
  const T = mon ? mon.targets : [], SUM = mon ? mon.summary : null, INC = mon ? mon.incidents : [];
  const up = T.filter(x => x.status === "UP"), down = T.filter(x => x.status === "DOWN"), hi = up.filter(x => x.latency === "HIGH");
  const off = T.filter(x => x.status === "DISABLED"), unk = T.filter(x => !["UP", "DOWN", "DISABLED"].includes(x.status));
  const ac = al ? al.counts : null, known = lanDb ? Object.keys(lanDb.devices || {}).length : 0;
  const seen = lanDb ? Object.values(lanDb.devices || {}).filter(x => x.last_seen === lanDb.last_scan).length : 0;
  main.append(h("div", {class: "kpis", id: "dashKpis"},
    kpi("Thiết bị giám sát", T.length, T.length ? off.length + " tạm tắt" : "Chưa thêm thiết bị ở màn Giám sát", "blue"),
    kpi("Đang hoạt động", up.length, T.length ? hi.length + " có độ trễ cao" : "Chưa có dữ liệu", "ok"),
    kpi("Mất kết nối", down.length, SUM ? (SUM.unacked_down ? SUM.unacked_down + " chưa xác nhận" : "Không có sự cố đang mở") : "Chưa có dữ liệu", down.length ? "crit" : "ok"),
    kpi("Cảnh báo", ac ? ac.CRITICAL + ac.WARNING : "—", ac ? ac.CRITICAL + " nghiêm trọng, " + ac.WARNING + " cảnh báo, " + ac.INFO + " thông tin" : "Chưa có dữ liệu", ac ? (ac.CRITICAL ? "crit" : ac.WARNING ? "warn" : "ok") : ""),
    kpi("Trạng thái giám sát", SUM ? (SUM.running ? "Đang chạy" : "Đã dừng") : "—", SUM && SUM.last_tick_at ? "Ping gần nhất " + fmtTime(SUM.last_tick_at) : "Chưa có lần ping nào", SUM && SUM.running ? "ok" : "", true),
    kpi("Thiết bị thấy trong mạng", known, lanDb && lanDb.last_scan ? seen + " đang thấy (bảng ARP)" : "Chưa đọc mạng ở màn Mạng thật", "blue")));
  const grid = h("div", {class: "dash-grid"}); main.append(grid);
  /* tinh trang thiet bi giam sat */
  const segs = [{cls: "s-up", n: up.length - hi.length, l: "Hoạt động bình thường"}, {cls: "s-hi", n: hi.length, l: "Hoạt động, độ trễ cao"}, {cls: "s-down", n: down.length, l: "Mất kết nối"}, {cls: "s-off", n: off.length, l: "Tạm tắt"}, {cls: "s-unk", n: unk.length, l: "Chưa rõ"}];
  const pA = h("div", {class: "card", id: "dashHealth"}, h("div", {class: "panel-h"}, h("h3", {}, "Tình trạng mạng (thiết bị giám sát)"), h("div", {class: "spacer"}), h("button", {class: "sec sm", onclick: () => go("monitor")}, "Mở Giám sát")));
  if (T.length) pA.append(h("div", {class: "donut-wrap"}, donut(segs, T.length, "Tình trạng thiết bị giám sát"), h("div", {class: "chart-legend"}, ...segs.map(s => h("div", {}, h("i", {class: "sw " + s.cls}), s.l, h("b", {}, s.n))))));
  else pA.append(h("p", {class: "hint"}, "Chưa có thiết bị nào trong danh sách giám sát. Thêm router, switch hoặc máy chủ quan trọng ở màn Giám sát để theo dõi tình trạng."));
  /* IP theo Discovery */
  const pB = h("div", {class: "card", id: "dashIp"}, h("div", {class: "panel-h"}, h("h3", {}, "Trạng thái IP theo Discovery (đã lưu)")));
  if (!d.subnets.length) pB.append(NA("Chưa chọn dữ liệu fixture. Vào “Subnet / dải IP” để chọn fixture."));
  else { const sum = IPS.reduce((a, k) => a + (d.totals[k] || 0), 0);
    pB.append(sum ? h("div", {class: "stack", role: "img", "aria-label": "Tỷ lệ trạng thái IP"}, ...IPS.filter(k => d.totals[k]).map(k => h("i", {class: "i-" + k, title: k + ": " + d.totals[k], "data-w": k}))) : null, h("div", {class: "chart-legend"}, ...IPS.map(k => h("div", {}, h("i", {class: "sw i-" + k}), k, h("b", {}, d.totals[k])))), h("p", {class: "hint"}, d.note));
    requestAnimationFrame(() => pB.querySelectorAll(".stack i").forEach(i => { i.style.width = (100 * d.totals[i.dataset.w] / sum) + "%"; })); }
  /* hoat dong gan day */
  const pC = h("div", {class: "card", id: "dashActivity"}, h("div", {class: "panel-h"}, h("h3", {}, "Hoạt động gần đây"), h("div", {class: "spacer"}), h("button", {class: "sec sm", onclick: () => go("history")}, "Lịch sử chạy")));
  const recent = INC.slice(0, 7);
  pC.append(recent.length ? h("ul", {class: "feed"}, ...recent.map(i => h("li", {}, h("span", {class: "dot " + (i.ended_at === null ? (i.kind === "DOWN" ? "crit" : "warn") : "ok")}),
    h("div", {class: "tx"}, h("b", {}, i.target_name), " (" + i.ip + ") — " + (i.kind === "DOWN" ? "mất kết nối" : "độ trễ cao bất thường") + (i.ended_at === null ? ", chưa có lại" : ", đã có lại lúc " + fmtTime(i.ended_at))), h("span", {class: "tm"}, fmtTime(i.started_at))))) : h("p", {class: "hint"}, "Chưa ghi nhận sự cố giám sát nào."));
  /* canh bao can xu ly */
  const pD = h("div", {class: "card", id: "dashTodo"}, h("div", {class: "panel-h"}, h("h3", {}, "Cảnh báo cần xử lý"), h("div", {class: "spacer"}), h("button", {class: "sec sm", onclick: () => go("alerts")}, "Trung tâm cảnh báo")));
  const todo = [...(SUM ? SUM.unacked : []).map(u => ({lv: "CRITICAL", tx: u.name + " (" + u.ip + ") mất kết nối, chưa xác nhận", tm: fmtTime(u.since)})),
    ...(al ? al.alerts.filter(a => a.level !== "INFO").sort((a, b) => (a.level === "CRITICAL" ? 0 : 1) - (b.level === "CRITICAL" ? 0 : 1)).map(a => ({lv: a.level, tx: a.text + (a.cidr ? " [" + a.cidr + "]" : ""), tm: ""})) : [])].slice(0, 6);
  pD.append(todo.length ? h("ul", {class: "feed"}, ...todo.map(x => h("li", {}, h("span", {class: "dot " + (x.lv === "CRITICAL" ? "crit" : "warn")}), h("div", {class: "tx"}, x.tx), h("span", {class: "tm"}, x.tm)))) : h("p", {class: "hint"}, "Không có cảnh báo cần xử lý."));
  grid.append(pA, pB, pC, pD);
  if (!d.subnets.length) return;
  if (d.multi) main.append(h("h2", {}, "Lần chạy nhiều subnet gần nhất"), h("div", {class: "card"}, kv("Snapshot", d.multi.snapshot_id), kv("Tổng thể", badge(d.multi.overall_status)), kv("Thời điểm", fmtTime(d.multi.created_at)), kv("Toàn vẹn", badge(d.multi.integrity === "OK" ? "OK" : "ERROR")), kv("Thiết bị hợp nhất", d.multi.summary.global_devices)));
  main.append(h("h2", {}, "Từng subnet"));
  const g = h("div", {class: "grid"});
  for (const c of d.subnets) {
    if (!c.available) { g.append(h("div", {class: "card"}, h("h3", {}, c.cidr + " — " + c.name), badge("NOT AVAILABLE", "NA"), h("p", {class: "sub"}, "Chưa có lần chạy."))); continue; }
    g.append(h("div", {class: "card"}, h("h3", {}, c.cidr + " — " + c.name), kv("Tổng thể", badge(c.overall_status)), kv("Toàn vẹn", badge(c.integrity === "OK" ? "OK" : "ERROR")),
      ...IPS.map(k => kv(k, c.ip_status[k])), kv("Discovery", badge(c.modules.discovery)), kv("Link Speed", badge(c.modules.linkspeed)), kv("Topology", badge(c.modules.topology)),
      kv("Liên kết topology", c.links), kv("Có tốc độ / tổng", c.link_speed_known + " / " + c.link_speed_total), kv("Loop", badge(c.loop_state)), kv("Cảnh báo", c.alerts), kv("Thời điểm", fmtTime(c.created_at))));
  }
  main.append(g);
}
const kv = (k, v) => h("div", {class: "kv"}, h("span", {}, k), h("span", {}, v));

/* ---------------- Subnet + fixture ---------------- */
async function subnets(main) {
  await refreshState(); title(main, t("subnets"), "Quản lý dải IP. Ở chế độ Demo chỉ các CIDR fixture mới có dữ liệu.");
  main.append(h("h2", {}, "Chọn dữ liệu fixture"));
  const g = h("div", {class: "grid"});
  for (const [k, p] of Object.entries(S.state.profiles)) g.append(h("div", {class: "card"}, h("h3", {}, p.label), h("p", {class: "sub"}, p.note), h("button", {"data-profile": k, onclick: async () => { try { await api("/api/profile", {profile: k}); await refreshState(); toast("Đã áp dụng dữ liệu fixture: " + p.label); go("subnets"); } catch (e) { showError(e); } }}, S.state.profile === k ? "Đã chọn — áp dụng lại" : "Chọn fixture này")));
  main.append(g, h("h2", {}, "Danh sách subnet"));
  if (!S.subnets.length) main.append(NA("Chưa có subnet. Chọn một fixture ở trên."));
  else { const tb = h("table", {}, h("thead", {}, h("tr", {}, ["Subnet","CIDR","Tên","Loại trừ","Dữ liệu fixture","Lần chạy gần nhất"].map(x => h("th", {}, x)))), h("tbody", {}, S.subnets.map(s => h("tr", {}, h("td", {class: "mono"}, s.subnet_id), h("td", {}, s.cidr), h("td", {}, s.name), h("td", {}, s.exclusions.join(", ") || "—"), h("td", {}, s.has_fixture_data ? badge("CÓ", "OK") : badge("NOT AVAILABLE", "NA")), h("td", {}, s.last_overall ? badge(s.last_overall) : "—"))))); main.append(h("div", {class: "tablewrap"}, tb)); }
  const cidr = h("input", {type: "text", id: "newCidr", placeholder: "10.99.2.0/24"}), name = h("input", {type: "text", id: "newName", placeholder: "Tên"}), ex = h("input", {type: "text", id: "newEx", placeholder: "Loại trừ (vd 10.99.2.1, 10.99.2.10-10.99.2.20)"});
  main.append(h("h2", {}, "Thêm subnet"), h("div", {class: "bar"}, cidr, name, ex, h("button", {id: "addSubnet", onclick: async () => { try { await api("/api/subnets", {cidr: cidr.value, name: name.value, exclusions: ex.value.split(",").map(x => x.trim()).filter(Boolean)}); await refreshState(); toast("Đã thêm subnet " + cidr.value); go("subnets"); } catch (e) { showError(e); } }}, "Thêm")),
    h("div", {class: "note warn"}, "Subnet không có fixture sẽ chạy THẤT BẠI ở Discovery (không có dữ liệu mẫu) — hệ thống không tự tạo dữ liệu giả."));
}

/* ---------------- Chay quy trinh ---------------- */
async function run(main) {
  await refreshState(); title(main, t("run"), "Discovery → Link Speed → Topology → Integrated Snapshot (dữ liệu fixture, chạy nền, không treo giao diện).");
  if (!S.subnets.length) { main.append(NA("Chọn fixture ở màn hình Subnet trước.")); return; }
  const boxes = S.subnets.map(s => h("label", {class: "kv"}, h("span", {}, h("input", {type: "checkbox", class: "runSub", value: s.subnet_id, checked: true}), " " + s.cidr + " — " + s.name), h("span", {}, s.has_fixture_data ? "" : "(không có fixture)")));
  const out = h("div", {id: "runOut"});
  const btn = h("button", {id: "runBtn", onclick: async () => {
    const ids = [...document.querySelectorAll(".runSub")].filter(x => x.checked).map(x => x.value);
    try { btn.disabled = true; const r = await api("/api/run", {subnet_ids: ids}); renderJobBadge(r.job); poll(out); } catch (e) { showError(e); btn.disabled = false; }
  }}, "Chạy quy trình");
  main.append(h("div", {class: "card"}, h("h3", {}, "Chọn subnet"), boxes, h("div", {class: "bar"}, btn)), h("div", {class: "note"}, "Chọn 1 subnet: chạy đơn. Chọn ≥2: chạy nhiều subnet (hợp nhất thiết bị theo MAC, switch dùng chung). Lỗi ở một subnet không làm mất dữ liệu hợp lệ của subnet khác. Chạy lại là an toàn: không ghi đè lịch sử."), out);
  const j = (await api("/api/job")).job; if (j) { renderJobBadge(j); if (j.state === "RUNNING") { btn.disabled = true; poll(out); } else showJob(out, j); }
}
function showJob(out, j) {
  out.replaceChildren(h("h2", {}, "Kết quả lần chạy gần nhất"), h("div", {class: "card"}, kv("Mã", j.run_id), kv("Trạng thái", badge(j.state)), kv("Bắt đầu", fmtTime(j.started_at)), kv("Kết thúc", fmtTime(j.finished_at)), j.error ? kv("Lỗi", j.error.type + ": " + j.error.message) : null,
    ...(j.results || []).map(r => kv(r.subnet_id, r.run_status + " / " + (r.overall_status || "—") + (r.reason ? " (" + r.reason + ")" : "")))));
  if (j.state !== "SUCCESS") out.append(h("div", {class: "note warn"}, "Có thể bấm “Chạy quy trình” để thử lại; mỗi lần chạy lưu snapshot mới, không ghi đè."));
}
function poll(out) {
  clearTimeout(S.pollTimer);
  const tick = async () => { const j = (await api("/api/job")).job; renderJobBadge(j); if (!j) return; if (j.state === "RUNNING") { out.replaceChildren(h("p", {}, "Đang chạy… (", j.steps, ")")); S.pollTimer = setTimeout(tick, 400); } else { showJob(out, j); toast(j.state === "SUCCESS" ? "Quy trình đã hoàn tất" : "Quy trình kết thúc: " + j.state, j.state === "SUCCESS" ? "" : "warn"); const b = document.getElementById("runBtn"); if (b) b.disabled = false; await refreshState(); } };
  tick().catch(showError);
}

/* ---------------- Discovery ---------------- */
function needSubnet(main) { if (!S.sel) { main.append(NA("Chưa có subnet. Chọn fixture ở màn hình Subnet.")); return true; } return false; }
function srcBox(src, extra) { return h("div", {class: "card"}, h("h3", {}, "Nguồn dữ liệu"), h("div", {class: "kvgrid"}, ...Object.entries(src).map(([k, v]) => kv(k, v === null || v === undefined ? "—" : (typeof v === "boolean" ? String(v) : (/_at$/.test(k) ? fmtTime(v) : String(v)))))), extra); }
async function discovery(main) {
  title(main, t("discovery"), "Danh sách IP/thiết bị và trạng thái, kèm nguồn, thời gian và lý do."); if (needSubnet(main)) return;
  const d = await api("/api/discovery?subnet=" + encodeURIComponent(S.sel)); if (!d.available) { main.append(NA(d.message)); return; }
  main.append(integrityNote(d), srcBox(d.source), h("div", {class: "bar"}, ...IPS.map(k => h("span", {}, badge(k), " ", d.counts[k])), h("span", {}, badge("CONFLICT"), " ", d.conflicts)), h("div", {class: "note"}, d.note));
  const st = h("select", {id: "fStatus"}, h("option", {value: ""}, "Tất cả trạng thái"), ...IPS.map(k => h("option", {value: k}, k)), h("option", {value: "CONFLICT"}, "CONFLICT (badge)")), q = h("input", {type: "text", id: "fQ", placeholder: "Lọc theo IP / MAC / tên"});
  st.value = S.filter.status; q.value = S.filter.q;
  const box = h("div"); const draw = () => { S.filter = {status: st.value, q: q.value.toLowerCase()}; const rows = [];
    for (const r of d.rows) { if (st.value && (st.value === "CONFLICT" ? !r.conflict : r.status !== st.value)) continue; if (q.value && !(r.ip + " " + r.macs.join(" ") + " " + r.hostnames.join(" ")).toLowerCase().includes(q.value.toLowerCase())) continue;
      rows.push({tds: [h("td", {class: "mono"}, r.ip), h("td", {}, badge(r.status), r.conflict ? [" ", badge("CONFLICT")] : null), h("td", {}, r.confidence), h("td", {}, r.reason_text), h("td", {class: "mono"}, r.macs.join(", ") || "—"), h("td", {}, r.hostnames.join(", ") || "—"), h("td", {}, r.icmp + " / " + r.arp), h("td", {}, r.topology ? ((r.topology.switch_id || "—") + " " + (r.topology.port || "") + " [" + r.topology.placement + "/" + r.topology.status + "]") : "—"), h("td", {}, r.flags.join(", ") || "—")]}); }
    box.replaceChildren(pagedTable(["IP","Trạng thái","Tin cậy","Lý do","MAC","Tên máy","ICMP / ARP","Vị trí topology","Cờ"], rows, {id: "discTable", size: 25}), ...(rows.length ? [] : [h("div", {class: "empty"}, "Không có IP khớp bộ lọc.")])); };
  st.addEventListener("change", draw); q.addEventListener("input", draw);
  main.append(h("div", {class: "bar"}, st, q), box); draw();
}
function integrityNote(d) { return d.integrity === "OK" ? h("span") : h("div", {class: "note crit"}, "Snapshot KHÔNG qua kiểm tra toàn vẹn: " + d.integrity); }

/* ---------------- Link Speed ---------------- */
async function linkspeed(main) {
  title(main, t("linkspeed"), "Tốc độ liên kết của cổng switch và lý do phân loại."); if (needSubnet(main)) return;
  const d = await api("/api/linkspeed?subnet=" + encodeURIComponent(S.sel)); if (!d.available) { main.append(NA(d.message)); return; }
  main.append(integrityNote(d), srcBox(d.source), h("div", {class: "note"}, d.note), h("div", {class: "bar"}, ...Object.entries(d.summary.by_group).map(([k, v]) => h("span", {}, badge(k === "UNKNOWN" ? "UNKNOWN" : k + " Mbps", k === "UNKNOWN" ? "UNKNOWN" : "LIKELY"), " ", v))));
  if (d.source_problems && d.source_problems.length) main.append(h("div", {class: "note warn"}, "Vấn đề nguồn: " + JSON.stringify(d.source_problems)));
  main.append(h("div", {class: "tablewrap"}, h("table", {id: "lsTable"}, h("thead", {}, h("tr", {}, ["IP","MAC","Tốc độ (Mbps)","Nhóm","Switch / cổng","Nguồn / cách gán","Lý do (nếu UNKNOWN)","Thời điểm"].map(x => h("th", {}, x)))),
    h("tbody", {}, d.rows.map(r => h("tr", {}, h("td", {class: "mono"}, r.ip), h("td", {class: "mono"}, r.mac || "—"), h("td", {}, r.speed_mbps === null ? "—" : r.speed_mbps), h("td", {}, badge(r.group, r.group === "UNKNOWN" ? "UNKNOWN" : "LIKELY")), h("td", {}, r.switch ? r.switch + " / " + r.port : "—"), h("td", {}, (r.source || "—") + " / " + (r.attribution || "—")), h("td", {}, r.unknown_reason ? [h("b", {}, r.unknown_reason), " — ", r.reason_text] : "—"), h("td", {}, fmtTime(r.observed_at))))))));
}

/* ---------------- Bang thong (Traffic Usage) ---------------- */
async function bandwidth(main) {
  title(main, t("bandwidth"), "Lưu lượng đang chạy qua cổng switch của từng thiết bị (bit/s), tính từ hai lần đọc bộ đếm byte.");
  if (needSubnet(main)) return;
  const d = await api("/api/bandwidth?subnet=" + encodeURIComponent(S.sel)); if (!d.available) { main.append(NA(d.message)); return; }
  const mb = v => (v === null || v === undefined) ? "—" : (v / 1e6).toFixed(2);
  const pc = v => (v === null || v === undefined) ? "—" : v.toFixed(1) + "%";
  main.append(integrityNote(d), h("div", {class: "note warn"}, badge(d.source.kind, "UNKNOWN"), " ", d.source.text), h("div", {class: "note"}, d.note),
    h("div", {class: "bar"}, h("span", {}, "Thiết bị có số liệu: ", d.summary.devices_with_data + "/" + d.summary.devices), " ", h("span", {}, "Cổng: " + d.summary.ports),
      d.summary.switches_not_read.length ? h("span", {class: "sub"}, " Switch chưa đọc được: " + d.summary.switches_not_read.join(", ")) : ""));
  if (d.problems.length) main.append(h("div", {class: "note warn"}, "Vấn đề nguồn: " + JSON.stringify(d.problems)));
  main.append(h("h2", {}, "Theo thiết bị (sắp theo tổng lưu lượng giảm dần)"), h("div", {class: "tablewrap"}, h("table", {id: "bwDevTable"}, h("thead", {}, h("tr", {}, ["IP","MAC","Tên máy","Switch / cổng","Upload (Mbps)","Download (Mbps)","Sử dụng liên kết (↑ / ↓)","Trạng thái","Lý do"].map(x => h("th", {}, x)))),
    h("tbody", {}, d.devices.map(r => h("tr", {}, h("td", {class: "mono"}, r.ip), h("td", {class: "mono"}, r.mac || "—"), h("td", {}, (r.hostnames || []).join(", ") || "—"), h("td", {}, r.switch ? r.switch + " / " + (r.port || "—") : "—"),
      h("td", {}, mb(r.upload_bps)), h("td", {}, mb(r.download_bps)), h("td", {}, pc(r.upload_util_pct) + " / " + pc(r.download_util_pct)), h("td", {}, badge(r.status, r.status === "OK" ? "LIKELY" : "UNKNOWN")), h("td", {}, r.reason || "")))))));
  main.append(h("h2", {}, "Theo cổng switch (gồm cổng nhiều thiết bị / uplink không gán được cho một máy)"), h("div", {class: "tablewrap"}, h("table", {id: "bwPortTable"}, h("thead", {}, h("tr", {}, ["Switch","Cổng","Tốc độ liên kết (Mbps)","In (Mbps)","Out (Mbps)","In %","Out %","Khoảng đo (s)","Trạng thái","Lý do"].map(x => h("th", {}, x)))),
    h("tbody", {}, d.ports.map(p => h("tr", {}, h("td", {}, p.switch_name), h("td", {}, p.name || "—"), h("td", {}, p.speed_mbps === null || p.speed_mbps === undefined ? "—" : p.speed_mbps), h("td", {}, mb(p.in_bps)), h("td", {}, mb(p.out_bps)), h("td", {}, pc(p.in_util_pct)), h("td", {}, pc(p.out_util_pct)),
      h("td", {}, p.interval_s === null || p.interval_s === undefined ? "—" : p.interval_s), h("td", {}, badge(p.status, p.status === "OK" ? "LIKELY" : "UNKNOWN")), h("td", {}, (p.in_reason || p.out_reason || "") + (p.wrapped ? " (đã xử lý tràn bộ đếm 32-bit)" : ""))))))));
}

/* ---------------- Giam sat (ping thiet bi quan trong) ---------------- */
const MON = {sound: false, ctx: null, last: null, refresh: null};
function beep() {
  if (!MON.sound || !MON.ctx) return;
  try { const t0 = MON.ctx.currentTime; [0, 0.35].forEach(dt => { const o = MON.ctx.createOscillator(), g = MON.ctx.createGain(); o.type = "square"; o.frequency.value = 880; g.gain.value = 0.15; o.connect(g); g.connect(MON.ctx.destination); o.start(t0 + dt); o.stop(t0 + dt + 0.25); }); } catch (e) {}
}
function setSound(on) {
  MON.sound = false;
  if (on) { try { MON.ctx = MON.ctx || new (window.AudioContext || window.webkitAudioContext)(); MON.ctx.resume(); MON.sound = true; beep(); } catch (e) { MON.sound = false; } }
  try { localStorage.setItem("lnm_sound", MON.sound ? "1" : "0"); } catch (e) {}
  renderAlarm();
}
function renderAlarm() {
  const s = MON.last, bar = document.getElementById("alarmBar"), b = document.getElementById("monBadge");
  if (!s) return;
  b.hidden = false;
  b.className = "badge " + (s.down ? "s-DOWN" : s.high_latency ? "s-HIGH_LATENCY" : s.running ? "s-UP" : "s-DISABLED");
  b.textContent = s.down ? "Mất kết nối: " + s.down : s.high_latency ? "Độ trễ cao: " + s.high_latency : s.running ? "Giám sát đang chạy" : "Giám sát đã dừng";
  bar.replaceChildren();
  if (s.unacked_down > 0) {
    bar.hidden = false;
    bar.append(h("span", {}, "MẤT KẾT NỐI: " + s.unacked.map(x => x.name + " (" + x.ip + ")").join(", ")),
      h("button", {onclick: async () => { try { await api("/api/monitor/ack", {id: "all"}); } catch (e) {} pollMonitor(); }}, "Đã biết (tắt chuông)"),
      h("button", {onclick: () => setSound(!MON.sound)}, MON.sound ? "Tắt âm thanh" : "Bật âm thanh"));
    beep();
  } else bar.hidden = true;
}
async function pollMonitor() {
  try { MON.last = await api("/api/monitor/summary"); renderAlarm(); if (S.screen === "monitor" && MON.refresh) MON.refresh(); } catch (e) {}
}
async function monitor(main) {
  title(main, t("monitor"), "Ping định kỳ các thiết bị quan trọng do bạn chọn (router, switch, máy chủ HIS, PACS…). Báo đỏ kèm âm thanh khi mất kết nối, ghi giờ mất và giờ có lại.");
  const GN = {router: "Router", switch: "Switch", may_chu_his: "Máy chủ HIS", pacs: "PACS", may_chu: "Máy chủ khác", khac: "Khác"};
  const fmt = v => (v === null || v === undefined) ? "—" : String(v);
  const dur = s => { if (s === null || s === undefined) return "đang mất kết nối"; const m = Math.floor(s / 60), hh = Math.floor(m / 60); return (hh ? hh + " giờ " : "") + (m % 60) + " phút " + (s % 60) + " giây"; };
  const act = async (path, body, okMsg) => { try { await api(path, body || {}); if (okMsg) toast(okMsg); } catch (e) { showError(e); } await refresh(); pollMonitor(); };
  const box = h("div", {id: "monBox"});
  const runBtn = h("button", {id: "monRun"}, "…"), runState = h("span", {id: "monState", class: "badge s-UNKNOWN"}, "…");
  const intSel = h("select", {id: "monInterval", onchange: ev => act("/api/monitor/params", {interval_s: Number(ev.target.value)})}, [5, 10, 30, 60].map(v => h("option", {value: String(v)}, "mỗi " + v + " giây")));
  const soundBtn = h("button", {id: "monSound", class: "sec", onclick: () => { setSound(!MON.sound); soundBtn.textContent = MON.sound ? "🔔 Âm thanh: BẬT" : "🔕 Âm thanh: TẮT"; }}, "🔕 Âm thanh: TẮT");
  const ackBtn = h("button", {id: "monAck", class: "sec", onclick: () => act("/api/monitor/ack", {id: "all"}, "Đã xác nhận tất cả sự cố")}, "Đã biết tất cả");
  const nm = h("input", {type: "text", id: "monName", placeholder: "Tên (vd: Router tầng 1)", maxlength: "60"}), ip = h("input", {type: "text", id: "monIp", placeholder: "IP (vd: 192.168.1.1)"});
  const gr = h("select", {id: "monGroup"}, Object.entries(GN).map(([k, v]) => h("option", {value: k}, v)));
  const add = h("button", {id: "monAdd", onclick: async () => { try { await api("/api/monitor/target", {name: nm.value, ip: ip.value.trim(), group: gr.value}); nm.value = ""; ip.value = ""; toast("Đã thêm thiết bị vào danh sách giám sát"); } catch (e) { showError(e); } await refresh(); pollMonitor(); }}, "Thêm thiết bị");
  main.append(h("div", {class: "note warn"}, "Giám sát chỉ gửi ping (ICMP) tới các thiết bị bạn thêm vào danh sách, và chỉ khi bạn bấm Bắt đầu. Không quét dải IP. Độ trễ cao bất thường chỉ là DẤU HIỆU NGHI có loop hoặc nghẽn, KHÔNG phải xác nhận nguyên nhân."),
    h("div", {class: "bar"}, runBtn, " ", runState, " ", intSel, " ", soundBtn, " ", ackBtn),
    h("div", {class: "bar"}, nm, " ", ip, " ", gr, " ", add), box);
  const nBox = notifyCard(); box.before(nBox);
  let data = null;
  function draw() {
    const run = data.summary.running;
    runBtn.textContent = run ? "Dừng giám sát" : "Bắt đầu giám sát"; runBtn.onclick = () => act(run ? "/api/monitor/stop" : "/api/monitor/start", {}, run ? "Đã dừng giám sát" : "Đã bắt đầu giám sát");
    runState.textContent = run ? "ĐANG CHẠY" : "ĐÃ DỪNG"; runState.className = "badge " + (run ? "s-UP" : "s-DISABLED");
    if (document.activeElement !== intSel) intSel.value = String([5, 10, 30, 60].includes(data.params.interval_s) ? data.params.interval_s : 10);
    soundBtn.textContent = MON.sound ? "🔔 Âm thanh: BẬT" : "🔕 Âm thanh: TẮT";
    const kids = [];
    if (data.load_problem) kids.push(h("div", {class: "note crit"}, data.load_problem));
    if (data.summary.tool_error) kids.push(h("div", {class: "note crit"}, data.summary.tool_error));
    kids.push(h("h2", {}, "Thiết bị đang giám sát (" + data.targets.length + ")"));
    kids.push(h("div", {class: "tablewrap"}, h("table", {id: "monTargets"}, h("thead", {}, h("tr", {}, ["Tên", "IP", "Nhóm", "Trạng thái", "Độ trễ (ms)", "Nền / ngưỡng (ms)", "Từ lúc", "Ghi chú", ""].map(x => h("th", {}, x)))),
      h("tbody", {}, data.targets.map(t => h("tr", {class: t.status === "DOWN" ? "row-down" : (t.latency === "HIGH" ? "row-high" : "")},
        h("td", {}, t.name), h("td", {class: "mono"}, t.ip), h("td", {}, GN[t.group] || t.group),
        h("td", {}, led(t.status === "UP" ? "on" : (t.status === "DOWN" ? "down" : "off"), t.status === "UP" ? "Đang hoạt động" : (t.status === "DOWN" ? "Mất kết nối" : "Không hoạt động")), " ", h("span", {class: "badge s-" + (t.status === "DOWN" ? "DOWN" : t.status === "UP" ? "UP" : t.status === "DISABLED" ? "DISABLED" : "UNKNOWN")}, t.status === "DOWN" ? "MẤT KẾT NỐI" : t.status === "UP" ? "ĐANG THÔNG" : t.status === "DISABLED" ? "TẠM TẮT" : "CHƯA RÕ")),
        h("td", {}, fmt(t.last_rtt_ms)), h("td", {}, t.baseline_ms === null ? "chưa đủ mẫu nền (" + t.baseline_samples + ")" : t.baseline_ms + " / " + t.threshold_ms), h("td", {}, fmtTime(t.status_since)),
        h("td", {}, t.latency === "HIGH" ? "⚠ Độ trễ cao bất thường — NGHI loop hoặc nghẽn, chưa xác nhận" : ""),
        h("td", {}, h("button", {class: "sec sm", onclick: () => act("/api/monitor/target/toggle", {id: t.id, enabled: !t.enabled}, t.enabled ? "Đã tạm tắt " + t.name : "Đã bật " + t.name)}, t.enabled ? "Tạm tắt" : "Bật"), " ",
          h("button", {class: "sec sm", onclick: () => act("/api/monitor/baseline/reset", {id: t.id})}, "Đặt lại nền độ trễ"), " ",
          h("button", {class: "sec sm", onclick: () => { if (confirm("Xóa " + t.name + " khỏi danh sách giám sát?")) act("/api/monitor/target/delete", {id: t.id}, "Đã xóa " + t.name); }}, "Xóa"))))))));
    kids.push(h("h2", {}, "Nhật ký sự cố (mới nhất trước)"));
    kids.push(h("div", {class: "tablewrap"}, h("table", {id: "monIncidents"}, h("thead", {}, h("tr", {}, ["Thiết bị", "IP", "Loại", "Giờ mất / bắt đầu", "Giờ có lại / kết thúc", "Kéo dài", "Xác nhận"].map(x => h("th", {}, x)))),
      h("tbody", {}, data.incidents.map(i => h("tr", {class: i.ended_at === null && i.kind === "DOWN" ? "row-down" : ""},
        h("td", {}, i.target_name), h("td", {class: "mono"}, i.ip), h("td", {}, i.kind === "DOWN" ? "Mất kết nối" : "Độ trễ cao (nghi loop/nghẽn)"),
        h("td", {}, fmtTime(i.started_at)), h("td", {}, i.ended_at === null ? "chưa có lại" : fmtTime(i.ended_at)), h("td", {}, dur(i.duration_s)), h("td", {}, i.acknowledged ? "đã biết" : "chưa")))))));
    box.replaceChildren(...kids);
  }
  async function refresh() { data = await api("/api/monitor"); draw(); }
  MON.refresh = refresh;
  await refresh();
}

/* ---------------- Telegram (the rieng; dung o Giam sat va Cai dat) ---------------- */
const NOTIFY_LABEL = {READY: "Sẵn sàng gửi", OFF: "Đang tắt (DISABLED)", NOT_CONFIGURED: "Chưa cấu hình", NO_TOKEN: "Đã bật nhưng thiếu token", CONFIG_ERROR: "Lỗi cấu hình (ERROR)", NOT_INSTALLED: "Chưa cài gói thông báo"};
function notifyCard() {
  const nBox = h("div", {class: "card notify", id: "notifyBox"});
  async function drawNotify(msg) {
    try {
      const n = await api("/api/notify");
      const cls = n.state === "READY" ? "OK" : (n.state === "CONFIG_ERROR" ? "ERROR" : "UNKNOWN");
      const L = n.last, ready = n.state === "READY";
      nBox.className = "card notify st-" + n.state;
      nBox.replaceChildren(...[h("div", {class: "panel-h"}, h("h3", {}, "Thông báo điện thoại (Telegram)"), h("div", {class: "spacer"}), h("span", {class: "badge s-" + (["OFF", "NO_TOKEN", "NOT_CONFIGURED", "NOT_INSTALLED"].includes(n.state) ? n.state : cls), id: "notifyState"}, n.state)),
        h("div", {class: "kv"}, h("span", {}, "Tình trạng"), h("span", {}, NOTIFY_LABEL[n.state] || n.state)),
        n.chat ? h("div", {class: "kv"}, h("span", {}, "Nhóm nhận"), h("span", {class: "mono"}, n.chat)) : null,
        h("div", {class: "kv"}, h("span", {}, "Lần gửi gần nhất"), h("span", {id: "notifyLast"}, L ? (L.ok ? "thành công" : "THẤT BẠI (" + L.error + ")") + " – " + fmtTime(L.at) : "chưa gửi lần nào")),
        h("p", {class: "sub"}, msg || n.message || ""),
        h("div", {class: "bar"}, h("button", {id: "notifyTest", class: "sec", disabled: !ready, title: ready ? "Gửi một tin thử tới nhóm nhận" : "Chỉ gửi được khi trạng thái là READY",
          onclick: async ev => { try { const r = await busy(ev.currentTarget, () => api("/api/notify/test", {})); toast(r.ok === false ? "Gửi tin thử thất bại" : "Đã gửi tin thử", r.ok === false ? "err" : ""); await drawNotify(r.message); } catch (e) { showError(e); } }}, "Gửi tin thử"))].filter(x => x !== null));
    } catch (e) { nBox.replaceChildren(h("p", {class: "sub"}, "Không đọc được trạng thái thông báo.")); }
  }
  drawNotify(); return nBox;
}

/* ---------------- Topology ---------------- */
async function topology(main) {
  title(main, t("topology"), "Sơ đồ kết nối có bằng chứng; nét liền = CONFIRMED, nét đứt = LIKELY, chấm = thiếu bằng chứng."); if (needSubnet(main)) return;
  const d = await api("/api/topology?subnet=" + encodeURIComponent(S.sel)); if (!d.available) { main.append(NA(d.message)); return; }
  main.append(integrityNote(d), h("div", {class: "note"}, d.note), h("div", {class: "bar"}, "Loop:", badge(d.loop_assessment.state), h("span", {class: "sub"}, "(B6 không đánh giá loop)")));
  const det = h("div", {class: "detail", id: "topoDetail"}, "Bấm vào nút hoặc liên kết để xem chi tiết.");
  let mon = {}, grp = {};
  try { const mm = await api("/api/monitor"); for (const t of mm.targets || []) { mon[t.ip] = t.status; grp[t.ip] = t.group; } } catch (e) { /* khong co du lieu giam sat: den xam/theo Discovery */ }
  d.live = mon; d.group = grp;
  main.append(h("div", {class: "svgbox"}, drawTopo(d, det)), h("div", {class: "legend sub"}, h("span", {}, h("i", {class: "l-conf"}), "CONFIRMED"), h("span", {}, h("i", {class: "l-like"}), "LIKELY"), h("span", {}, h("i", {class: "l-ins"}), "INSUFFICIENT_EVIDENCE"), h("span", {}, h("b", {class: "ledkey on"}), "đang hoạt động (đáp ping trong Giám sát, hoặc Discovery = ACTIVE)"), h("span", {}, h("b", {class: "ledkey down"}), "mất kết nối (Giám sát)"), h("span", {}, h("b", {class: "ledkey off"}), "chưa có bằng chứng")), det);
  if (d.port_groups.length) main.append(h("h2", {}, "Nhóm cổng (PortGroup) do quản trị viên khai báo"), ...d.port_groups.map(g => h("div", {class: "card"}, h("h3", {}, g.label + " (" + g.member_names.join(" + ") + ")"), kv("Khai báo bởi", g.declared_by), kv("Loại", g.kind), kv("LAG xác nhận bởi switch", String(g.lag_confirmed_by_switch)), h("p", {class: "sub"}, g.note))));
  if (d.data_gaps.length) main.append(h("h2", {}, "Khoảng trống dữ liệu"), h("div", {class: "tablewrap"}, h("table", {}, h("thead", {}, h("tr", {}, ["Thiết bị","Nguồn","Lý do","Chi tiết"].map(x => h("th", {}, x)))), h("tbody", {}, d.data_gaps.map(g => h("tr", {}, h("td", {}, g.switch_id), h("td", {}, g.source), h("td", {}, g.reason), h("td", {}, g.detail)))))));
  main.append(h("h2", {}, "Liên kết"), h("div", {class: "tablewrap"}, h("table", {id: "linkTable"}, h("thead", {}, h("tr", {}, ["Loại","A","B","Trạng thái","Tin cậy","Cảnh báo"].map(x => h("th", {}, x)))), h("tbody", {}, d.links.map(l => h("tr", {}, h("td", {}, l.kind), h("td", {}, l.a + (l.a_port ? ":" + l.a_port : "")), h("td", {}, l.b + (l.b_port ? ":" + l.b_port : "")), h("td", {}, badge(l.status)), h("td", {}, l.confidence), h("td", {}, l.warnings.join(", ") || "—")))))));
}
/* Bieu tuong thiet bi (khung 24x24, net ve bang duong dan; khong anh ngoai - CSP img-src 'self' data:) */
const TOPO_ICONS = {
  ROUTER: ["M4 14h16a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-4a1 1 0 0 1 1-1z", "M7 14V9M12 14V6M17 14V9", "M7 17h.01M11 17h.01"],
  SWITCH: ["M3 8h18a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z", "M6 12h.01M10 12h.01M14 12h.01M18 12h.01"],
  ENDPOINT: ["M4 5h16a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z", "M8 20h8M12 16v4"],
  SERVER: ["M5 3h14a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z", "M5 14h14a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1z", "M8 7h.01M8 17.5h.01"],
  UNKNOWN: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M9.6 9.4a2.5 2.5 0 1 1 3.6 2.2c-.8.4-1.2 1-1.2 1.8", "M12 17h.01"]
};
const SERVER_GROUPS = ["may_chu_his", "pacs", "may_chu"];
function drawTopo(d, det) {
  const NS = "http://www.w3.org/2000/svg", el = (n, a, ...k) => { const e = document.createElementNS(NS, n); for (const [x, y] of Object.entries(a || {})) e.setAttribute(x, y); for (const c of k) e.append(c.nodeType ? c : document.createTextNode(c)); return e; };
  const ids = new Set(d.nodes.map(n => n.node_id)), adj = {}; for (const n of d.nodes) adj[n.node_id] = [];
  for (const l of d.links) if (ids.has(l.a) && ids.has(l.b)) { adj[l.a].push(l.b); adj[l.b].push(l.a); }
  const depth = {}, root = (d.nodes.find(n => n.kind === "ROUTER") || d.nodes[0] || {}).node_id; const q = root ? [root] : []; if (root) depth[root] = 0;
  while (q.length) { const x = q.shift(); for (const y of adj[x]) if (!(y in depth)) { depth[y] = depth[x] + 1; q.push(y); } }
  let maxd = Math.max(0, ...Object.values(depth)); for (const n of d.nodes) if (!(n.node_id in depth)) depth[n.node_id] = maxd + 1;
  maxd = Math.max(0, ...Object.values(depth)); const layers = []; for (const n of d.nodes) (layers[depth[n.node_id]] = layers[depth[n.node_id]] || []).push(n);
  const NW = 150, NH = 48, W = Math.max(900, ...layers.map(l => (l ? l.length : 0) * (NW + 14) + 60)), H = (maxd + 1) * 120 + 40, pos = {};
  layers.forEach((l, i) => { if (!l) return; l.forEach((n, j) => { pos[n.node_id] = [(W / (l.length + 1)) * (j + 1), 50 + i * 120]; }); });
  const svg = el("svg", {viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "Sơ đồ topology"}), vp = el("g", {class: "vp"}); svg.append(vp);
  let k = 1, tx = 0, ty = 0, moved = false;
  const apply = () => vp.setAttribute("transform", "translate(" + tx + " " + ty + ") scale(" + k + ")");
  const toSvg = (cx, cy) => { const p = svg.createSVGPoint(); p.x = cx; p.y = cy; return p.matrixTransform(svg.getScreenCTM().inverse()); };
  const zoomAt = (f, px, py) => { const nk = Math.min(4, Math.max(0.3, k * f)), r = nk / k; tx = px - (px - tx) * r; ty = py - (py - ty) * r; k = nk; apply(); };
  svg.addEventListener("wheel", ev => { ev.preventDefault(); const p = toSvg(ev.clientX, ev.clientY); zoomAt(ev.deltaY < 0 ? 1.15 : 1 / 1.15, p.x, p.y); }, {passive: false});
  svg.addEventListener("mousedown", ev => {
    if (ev.button !== 0) return; moved = false; const sx = ev.clientX, sy = ev.clientY; let last = toSvg(sx, sy); svg.classList.add("pan");
    const mv = e => { if (!moved && Math.abs(e.clientX - sx) + Math.abs(e.clientY - sy) <= 4) return; moved = true; const p = toSvg(e.clientX, e.clientY); tx += p.x - last.x; ty += p.y - last.y; last = p; apply(); };
    const up = () => { window.removeEventListener("mousemove", mv); window.removeEventListener("mouseup", up); svg.classList.remove("pan"); };
    window.addEventListener("mousemove", mv); window.addEventListener("mouseup", up);
  });
  const show = (obj, name) => { if (moved) return; det.replaceChildren(h("h3", {}, name), h("pre", {class: "mono"}, JSON.stringify(obj, null, 2))); };
  for (const l of d.links) { if (!pos[l.a] || !pos[l.b]) continue; const [x1, y1] = pos[l.a], [x2, y2] = pos[l.b]; const g = el("g", {class: "hit"}); g.append(el("line", {x1, y1, x2, y2, class: "lk " + l.status, "data-link": l.link_id}), el("line", {x1, y1, x2, y2, stroke: "transparent", "stroke-width": 12})); g.addEventListener("click", () => show(l, "Liên kết " + l.a + " – " + l.b)); vp.append(g); }
  for (const n of d.nodes) { const [x, y] = pos[n.node_id]; const g = el("g", {class: "hit", "data-node": n.node_id}); const lab = n.kind === "ENDPOINT" ? (n.ip || (n.macs && n.macs[0]) || n.name) : n.name;
    const lv = d.live && n.ip ? d.live[n.ip] : null, kind = lv === "UP" ? "on" : lv === "DOWN" ? "down" : (!lv && n.discovery_status === "ACTIVE") ? "on" : "off";
    const srv = n.ip && SERVER_GROUPS.includes((d.group || {})[n.ip]), ik = srv ? "SERVER" : n.kind === "UNMANAGED_SWITCH" ? "SWITCH" : TOPO_ICONS[n.kind] ? n.kind : "UNKNOWN";
    const why = lv === "UP" ? "Đang đáp ping (Giám sát)" : lv === "DOWN" ? "MẤT KẾT NỐI (Giám sát)" : kind === "on" ? "Discovery: ACTIVE (lần chạy lúc " + fmtTime(d.activity_at) + ")" : "Chưa có bằng chứng hoạt động";
    const ic = el("g", {transform: "translate(" + (x - NW / 2 + 10) + " " + (y - 11) + ") scale(.92)"}); for (const p of TOPO_ICONS[ik]) ic.append(el("path", {d: p, class: "ico " + ik}));
    g.append(el("rect", {x: x - NW / 2, y: y - NH / 2, width: NW, height: NH, rx: 8, class: "nd " + n.kind + (srv ? " SERVER" : "") + (kind === "down" ? " dn" : "")}), ic,
      el("circle", {cx: x - NW / 2 + 1, cy: y - NH / 2 + 1, r: 5.5, class: "ledsvg " + kind, role: "img", "aria-label": why}, el("title", {}, why)),
      el("text", {x: x - NW / 2 + 38, y: y - 2, class: "nt"}, String(lab).slice(0, 17)), el("text", {x: x - NW / 2 + 38, y: y + 12, class: "nk"}, srv ? "SERVER" : n.kind)); g.addEventListener("click", () => show(n, String(lab))); vp.append(g); }
  const tool = (txt, label, fn) => h("button", {class: "sec", "aria-label": label, title: label, onclick: fn}, txt);
  return h("div", {class: "topo"}, svg, h("div", {class: "topo-tools"}, tool("+", "Phóng to", () => zoomAt(1.25, W / 2, H / 2)), tool("−", "Thu nhỏ", () => zoomAt(1 / 1.25, W / 2, H / 2)), tool("Vừa khung", "Đặt lại khung nhìn", () => { k = 1; tx = 0; ty = 0; apply(); })),
    h("div", {class: "topo-help"}, "Cuộn chuột để phóng to, kéo để di chuyển"));
}

/* ---------------- Alerts ---------------- */
async function alerts(main) {
  const [d, mon] = await Promise.all([api("/api/alerts"), api("/api/monitor").catch(() => null)]); title(main, t("alerts"), d.rule);
  const RANK = {CRITICAL: 0, WARNING: 1, INFO: 2}, INC = mon ? mon.incidents : [];
  const openInc = INC.filter(i => i.ended_at === null), unacked = openInc.filter(i => !i.acknowledged && i.kind === "DOWN");
  main.append(h("div", {class: "kpis k4"}, kpi("Nghiêm trọng", d.counts.CRITICAL, "từ dữ liệu phân tích", d.counts.CRITICAL ? "crit" : "ok"), kpi("Cảnh báo", d.counts.WARNING, "cần theo dõi", d.counts.WARNING ? "warn" : "ok"), kpi("Thông tin", d.counts.INFO, "khoảng trống dữ liệu, bước bị bỏ qua", ""), kpi("Sự cố giám sát đang mở", openInc.length, unacked.length ? unacked.length + " chưa xác nhận" : "không có sự cố chưa xác nhận", openInc.length ? "crit" : "ok")));
  const lv = h("select", {id: "alLevel"}, h("option", {value: ""}, "Mọi mức"), ...["CRITICAL", "WARNING", "INFO"].map(x => h("option", {value: x}, LVL[x]))), q = h("input", {type: "text", id: "alQ", placeholder: "Tìm theo thiết bị, mã, nội dung"});
  const ackBtn = h("button", {id: "alAck", class: "sec", disabled: !unacked.length, onclick: async ev => { try { await busy(ev.currentTarget, () => api("/api/monitor/ack", {id: "all"})); toast("Đã xác nhận " + unacked.length + " sự cố"); pollMonitor(); go("alerts"); } catch (e) { showError(e); } }}, "Đã biết tất cả sự cố");
  const incBox = h("div", {id: "incBox"}), alBox = h("div", {id: "alBox"});
  const hit = (txt, k) => !k || txt.toLowerCase().includes(k);
  const draw = () => {
    const f = lv.value, k = q.value.toLowerCase();
    const incs = INC.map(i => ({lv: i.kind === "DOWN" ? "CRITICAL" : "WARNING", i})).filter(x => (!f || x.lv === f) && hit(x.i.target_name + " " + x.i.ip, k))
      .sort((a, b) => ((a.i.ended_at === null ? 0 : 1) - (b.i.ended_at === null ? 0 : 1)) || RANK[a.lv] - RANK[b.lv] || String(b.i.started_at).localeCompare(String(a.i.started_at)));
    incBox.replaceChildren(h("h2", {}, "Sự cố giám sát (" + incs.length + ")"), incs.length ? pagedTable(["Mức", "Thời gian", "Thiết bị", "Nội dung", "Xử lý"], incs.map(({lv: l, i}) => ({cls: i.ended_at === null && i.kind === "DOWN" ? "row-down" : "", tds: [
      h("td", {}, badge(l)), h("td", {}, fmtTime(i.started_at)), h("td", {}, i.target_name, " ", h("span", {class: "mono"}, "(" + i.ip + ")")),
      h("td", {}, i.kind === "DOWN" ? "Mất kết nối" : "Độ trễ cao bất thường (nghi loop hoặc nghẽn, chưa xác nhận)"),
      h("td", {}, i.ended_at === null ? badge("Đang mở", i.kind === "DOWN" ? "CRITICAL" : "WARNING") : badge("Đã có lại", "OK"), " ", i.acknowledged ? "đã biết" : "chưa xác nhận")]})), {id: "incTable", size: 10}) : h("div", {class: "empty"}, mon ? "Không có sự cố giám sát khớp bộ lọc." : "Chưa đọc được dữ liệu giám sát."));
    const al = d.alerts.filter(a => (!f || a.level === f) && hit([a.code, a.text, a.cidr, a.source, a.detail].join(" "), k)).sort((a, b) => RANK[a.level] - RANK[b.level]);
    alBox.replaceChildren(h("h2", {}, "Cảnh báo từ dữ liệu phân tích (" + al.length + ")"), al.length ? pagedTable(["Mức", "Mã", "Giải thích", "Subnet", "Nguồn", "Chi tiết"], al.map(a => ({tds: [h("td", {}, badge(a.level)), h("td", {class: "mono"}, a.code), h("td", {}, a.text), h("td", {}, a.cidr || "—"), h("td", {}, a.source || "—"), h("td", {}, a.detail === null || a.detail === undefined ? "—" : String(a.detail))]})), {id: "alertTable"})
      : h("div", {class: "empty"}, d.alerts.length ? "Không có cảnh báo khớp bộ lọc." : "Không có cảnh báo từ dữ liệu hiện có (hoặc chưa có lần chạy)."));
  };
  lv.addEventListener("change", draw); q.addEventListener("input", draw);
  main.append(h("div", {class: "bar"}, lv, q, h("div", {class: "sp"}), ackBtn), incBox, alBox); draw();
}

/* ---------------- Reports ---------------- */
async function reports(main) {
  title(main, t("reports"), "Xuất báo cáo từ Integrated Snapshot (CSV được bảo vệ chống formula injection). Mỗi lần xuất vào thư mục mới, không ghi đè.");
  const sc = h("select", {id: "expScope"}, h("option", {value: "subnet"}, "Một subnet (đang chọn)"), h("option", {value: "multi"}, "Nhiều subnet (lần chạy nhiều subnet gần nhất)")), fm = h("select", {id: "expFmt"}, h("option", {value: "csv"}, "CSV"), h("option", {value: "json"}, "JSON"));
  const out = h("div", {id: "expOut"});
  main.append(h("div", {class: "bar"}, sc, fm, h("button", {id: "expBtn", onclick: async () => { try { const r = await api("/api/export", {scope: sc.value, subnet_id: S.sel, format: fm.value}); toast("Đã xuất " + r.files.length + " tệp báo cáo"); out.replaceChildren(h("div", {class: "note"}, "Đã xuất " + r.files.length + " tệp."), ...r.files.map(f => h("div", {}, dl(f)))); loadList(); } catch (e) { out.replaceChildren(h("div", {class: "note crit"}, e.message)); } }}, "Xuất báo cáo")), out, h("h2", {}, "Các báo cáo đã xuất"));
  const list = h("div", {id: "repList"}); main.append(list);
  async function loadList() { const r = await api("/api/reports"); list.replaceChildren(r.files.length ? h("table", {}, h("thead", {}, h("tr", {}, ["Tệp","Kích thước","Thời gian"].map(x => h("th", {}, x)))), h("tbody", {}, r.files.map(f => h("tr", {}, h("td", {}, dl(f.path)), h("td", {}, f.size + " B"), h("td", {}, fmtTime(f.modified)))))) : NA("Chưa có báo cáo nào được xuất.")); }
  await loadList();
}
const dl = p => h("a", {href: "/api/download?path=" + encodeURIComponent(p), download: ""}, p);

/* ---------------- History ---------------- */
async function history(main) {
  const d = await api("/api/history"); title(main, t("history"), "Các lần chạy (kể cả thất bại / bị gián đoạn) và snapshot đã lưu.");
  main.append(h("h2", {}, "Lần chạy"));
  main.append(d.runs.length ? pagedTable(["Mã","Loại","Subnet","Trạng thái","Bắt đầu","Kết thúc","Ghi chú"], d.runs.map(r => ({tds: [h("td", {class: "mono"}, r.run_id), h("td", {}, r.kind), h("td", {}, r.subnet_ids.join(", ")), h("td", {}, badge(r.state)), h("td", {}, fmtTime(r.started_at)), h("td", {}, fmtTime(r.finished_at)), h("td", {}, r.error ? r.error.type + ": " + r.error.message : "—")]})), {id: "runTable", size: 15}) : NA("Chưa có lần chạy nào."));
  main.append(h("h2", {}, "Snapshot theo subnet"), d.snapshots.length ? h("div", {class: "tablewrap"}, h("table", {}, h("thead", {}, h("tr", {}, ["Snapshot","Subnet","Tổng thể","Tạo lúc"].map(x => h("th", {}, x)))), h("tbody", {}, d.snapshots.map(s => h("tr", {}, h("td", {class: "mono"}, s.snapshot_id), h("td", {}, s.cidr), h("td", {}, badge(s.overall_status)), h("td", {}, fmtTime(s.created_at))))))) : NA("Chưa có snapshot."));
  main.append(h("h2", {}, "Snapshot nhiều subnet"), d.multi_snapshots.length ? h("div", {class: "tablewrap"}, h("table", {}, h("thead", {}, h("tr", {}, ["Snapshot","Tổng thể","Tạo lúc"].map(x => h("th", {}, x)))), h("tbody", {}, d.multi_snapshots.map(s => h("tr", {}, h("td", {class: "mono"}, s.snapshot_id), h("td", {}, badge(s.overall_status)), h("td", {}, fmtTime(s.created_at))))))) : NA("Chưa có lần chạy nhiều subnet."));
}

/* ---------------- Settings ---------------- */
async function settings(main) {
  await refreshState(); const s = S.state; title(main, t("settings"), "Cấu hình hiện hành (chỉ xem; đổi đường dẫn dữ liệu bằng tham số khởi chạy --data-dir rồi khởi động lại).");
  main.append(h("div", {class: "card"}, kv("Phiên bản", s.version), kv("Chế độ", s.modes[s.mode].label), kv("Thư mục dữ liệu", s.data_dir), kv("Kho JSON", s.store_dir), kv("Nhật ký", s.log_dir), kv("Báo cáo", s.reports_dir), kv("Cho phép mạng", String(s.allow_network)), kv("Chỉ đọc", String(s.read_only)), kv("Ngôn ngữ mặc định", s.language_default), kv("Windows", s.windows_status)),
    h("h2", {}, "Thông báo điện thoại"), notifyCard(),
    h("h2", {}, "Chế độ vận hành"), h("div", {class: "card"}, h("h3", {}, s.modes.OPERATIONAL.label + " "), badge("NOT AVAILABLE", "NA"), h("p", {}, s.modes.OPERATIONAL.detail)),
    h("h2", {}, "Đóng ứng dụng"), h("div", {class: "note"}, "Bấm nút dưới hoặc Ctrl+C trong cửa sổ khởi chạy. Không thể đóng khi đang có tác vụ chạy."),
    h("button", {class: "danger", id: "quitBtn", onclick: async () => { if (!confirm("Thoát ứng dụng LNM?")) return; try { await api("/api/shutdown", {}); document.getElementById("main").replaceChildren(h("h1", {}, "Đã yêu cầu thoát. Có thể đóng tab này.")); } catch (e) { showError(e); } }}, "Thoát ứng dụng"));
}

async function lan(main) {
  title(main, t("lan"), "Thiết bị máy này đã liên lạc gần đây (bảng ARP). Không quét dải IP; danh sách có thể không đầy đủ.");
  let db = await api("/api/lan"), only = "";
  const q = h("input", {type: "text", placeholder: "Tìm IP / tên / MAC"}), box = h("div"), info = h("div", {class: "note"});
  const rows = () => Object.entries(db.devices).map(([mac, d]) => ({mac, ...d, on: d.last_seen === db.last_scan}))
    .sort((a, b) => a.ip.localeCompare(b.ip, undefined, {numeric: true}));
  const state = r => [r.on ? "Đang thấy" : "Không thấy", r.new && r.on ? "MỚI" : "", r.old_ip && r.on ? "Đổi IP từ " + r.old_ip : "", r.ip.startsWith("169.254.") ? "Không nhận DHCP" : ""].filter(Boolean).join("; ");
  const draw = () => {
    const all = rows(), k = q.value.toLowerCase();
    const list = all.filter(r => (r.ip + " " + r.name + " " + r.label + " " + r.mac).toLowerCase().includes(k) && (!only || state(r).includes(only)));
    info.textContent = db.last_scan ? "Cập nhật " + fmtTime(db.last_scan) + " · đang thấy " + all.filter(r => r.on).length + " / đã biết " + all.length + " · hiển thị " + list.length : "Chưa có dữ liệu. Bấm “Đọc mạng”.";
    box.replaceChildren(pagedTable(["IP", "Tên máy", "Ghi chú của bạn", "MAC", "Trạng thái", "Thấy lần cuối"], list.map(r => ({tds: [h("td", {class: "mono"}, r.ip), h("td", {}, r.name || "—"),
        h("td", {}, h("input", {type: "text", value: r.label, placeholder: "vd: Kế toán 1", onchange: async ev => { try { db = await api("/api/lan/label", {mac: r.mac, label: ev.target.value}); toast("Đã lưu ghi chú"); } catch (e) { showError(e); } }})),
        h("td", {class: "mono"}, r.mac), h("td", {}, led(r.on ? "on" : "off", r.on ? "Đang hoạt động" : "Không hoạt động"), " ", state(r)), h("td", {}, fmtTime(r.last_seen))]})), {id: "lanTable", size: 25}));
  };
  const btn = h("button", {id: "lanBtn", onclick: async () => { btn.disabled = true; btn.textContent = "Đang đọc (tối đa 30 giây)…"; try { db = await api("/api/lan/refresh", {}); draw(); toast("Đã cập nhật danh sách thiết bị"); } catch (e) { showError(e); } btn.disabled = false; btn.textContent = "Đọc mạng"; }}, "Đọc mạng");
  const flt = h("select", {onchange: ev => { only = ev.target.value; draw(); }}, [["", "Tất cả"], ["Đang thấy", "Đang thấy"], ["Không thấy", "Không thấy"], ["MỚI", "Thiết bị mới"], ["Đổi IP", "Đổi IP"], ["DHCP", "Không nhận DHCP"]].map(([v, x]) => h("option", {value: v}, x)));
  const exp = h("button", {onclick: () => {
    const safe = v => { v = String(v || "").replace(/[\t\r\n]/g, " "); return /^[=+\-@]/.test(v) ? "'" + v : v; };
    const text = "\ufeff" + [["IP", "Tên máy", "Ghi chú", "MAC", "Trạng thái", "Thấy lần cuối"], ...rows().map(r => [r.ip, r.name, r.label, r.mac, state(r), r.last_seen])].map(x => x.map(safe).join("\t")).join("\r\n");
    const buf = new Uint16Array(text.length); for (let i = 0; i < text.length; i++) buf[i] = text.charCodeAt(i);
    h("a", {href: URL.createObjectURL(new Blob([buf])), download: "danh_sach_may.csv"}).click();
  }}, "Xuất Excel (CSV)");
  q.addEventListener("input", draw);
  const sp = h("div", {class: "tablewrap"});
  const num = v => v.toLocaleString("vi-VN") + " Mbps";
  const sbtn = h("button", {id: "speedBtn", onclick: async () => {
    sbtn.disabled = true; sbtn.textContent = "Đang đo (vài giây)…";
    try {
      const r = await api("/api/lan/speed", {});
      sp.replaceChildren(r.adapters.length ? h("table", {}, h("thead", {}, h("tr", {}, ["Card mạng", "Thiết bị", "Liên kết nhận / gửi", "Đang tải xuống", "Đang tải lên"].map(x => h("th", {}, x)))),
        h("tbody", {}, r.adapters.map(a => h("tr", {}, h("td", {}, a.name), h("td", {}, a.desc), h("td", {}, num(a.link_down) + " / " + num(a.link_up)), h("td", {}, num(a.down)), h("td", {}, num(a.up)))))) : NA("Không có card mạng vật lý nào đang kết nối."));
    } catch (e) { showError(e); }
    sbtn.disabled = false; sbtn.textContent = "Đo tốc độ máy này";
  }}, "Đo tốc độ máy này");
  main.append(h("div", {class: "bar"}, sbtn), sp, h("p", {class: "sub"}, "Liên kết = mức tối đa của đường nối tới switch hoặc Wi-Fi. Tải xuống / lên = lưu lượng đang chạy trong 3 giây đo, không phải tốc độ Internet."));
  main.append(h("div", {class: "bar"}, btn, q, flt, exp), info, box); draw();
}
const SCR = {lan, monitor, dashboard, subnets, run, discovery, linkspeed, bandwidth, topology, alerts, reports, history, settings};
async function refreshState() { S.state = await api("/api/state"); S.subnets = (await api("/api/subnets")).subnets; renderSubnetSel(); renderJobBadge(S.state.job); const sf = document.getElementById("sideFoot"); if (sf) sf.textContent = "Phiên bản " + S.state.version + " · " + S.state.modes[S.state.mode].label; }
function foot() { document.getElementById("foot").textContent = "LNM B6 MVP — chế độ Demo/Fixture. Windows: NOT TESTED. Giám sát chỉ ping các thiết bị bạn chọn khi bạn bấm Bắt đầu. Không quét dải IP, không SNMP, không kết nối HIS."; }
document.getElementById("subnetSel").addEventListener("change", ev => { S.sel = ev.target.value; if (["discovery","linkspeed","bandwidth","topology"].includes(S.screen)) go(S.screen); });
document.getElementById("langSel").addEventListener("change", ev => { lang = ev.target.value; try { localStorage.setItem("lnm_lang", lang); } catch (e) {} renderNav(); go(S.screen); });
(async () => { document.getElementById("langSel").value = lang; foot(); renderNav(); try { await refreshState(); } catch (e) {} go("dashboard"); pollMonitor(); setInterval(pollMonitor, 3000); })();
