const el = id => document.getElementById(id);
const form = el("form");
const rub = value => value.toLocaleString("ru-RU") + " ₽";
const pct = value => (value * 100).toLocaleString("ru-RU", {maximumFractionDigits: 1}) + " %";
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const source = row => row.source === "manual" ? "Оператор" : "Демо";
const badge = row => row.review ? '<span class="pill high">На проверку</span>' : '<span class="pill">Обычный</span>';
const label = row => row.label === null ? "Без метки" : row.label ? "Фрод" : "Чисто";
let page = 1;
let selected;
let refreshId = 0;

async function request(path, method = "GET", data) {
  const response = await fetch(path, {method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)});
  if (!response.ok) throw new Error(response.status === 422 ? "Проверьте значения полей." : "Сервис недоступен. Повторите попытку.");
  return response.json();
}

function showError(error) {
  el("error").hidden = false;
  el("error").textContent = error.message;
}

function histogram(bins) {
  const peak = Math.max(1, ...bins.map(bin => bin.n));
  el("chart").replaceChildren();
  for (let i = 0; i < 10; i++) {
    const {n, flagged} = bins.find(bin => bin.bucket === i) || {n: 0, flagged: 0};
    const part = n ? 100 * flagged / n : 0;
    const bar = document.createElement("div");
    bar.className = "bucket";
    bar.title = (i*10) + "–" + (i*10+10) + "% · Всего " + n + ", на проверку " + flagged;
    bar.innerHTML = '<strong>' + n + '</strong><div></div><small>' + (i*10) + '%</small>';
    const fill = bar.querySelector("div");
    fill.style.height = (n / peak * 96) + "px";
    fill.style.background = n ? 'linear-gradient(to bottom, var(--coral) ' + part + '%, var(--teal) ' + part + '%)' : "#d8e4e0";
    el("chart").append(bar);
  }
}

function summary(row) {
  const reason = row.factors.length ? row.factors.join(" · ") : "Нет выраженных факторов повышения риска";
  return '<div class="output"><b>' + pct(row.score) + '</b>' + badge(row) + '</div><p>' + reason + '</p>';
}

function details(row) {
  selected = row;
  const x = row.features;
  const fields = {"Сумма": rub(row.amount), "Возвраты / заказы": x.returns + " / " + x.orders,
    "Аккаунт, дней": x.age, "После доставки, дней": x.delay, "Профилей": x.accounts,
    "Смена реквизитов": x.changed ? "Да" : "Нет", "Источник": source(row), "Вердикт": label(row)};
  el("card").innerHTML = summary(row) + '<dl>' + Object.entries(fields).map(([k,v]) => '<dt>' + k + '</dt><dd>' + v + '</dd>').join("") + '</dl>';
  el("actions").hidden = row.source === "demo";
  el("detail").showModal();
}

async function refresh() {
  const current = ++refreshId;
  const query = new URLSearchParams({page, period: el("period").value, scope: el("scope").value, route: el("route").value});
  const data = await request("/api/dashboard?" + query);
  if (current !== refreshId) return;
  const {stats, bins, rows, threshold} = data;
  if (!rows.length && page > 1) { page--; return refresh(); }
  el("total").textContent = stats.total;
  el("flagged").textContent = stats.flagged;
  el("exposure").textContent = rub(stats.exposure);
  el("precision").textContent = stats.checked ? pct(stats.hit / stats.checked) : "—";
  el("precision").title = "Подтверждённый фрод среди проверенных флагов " + stats.hit + " / " + stats.checked;
  el("threshold").textContent = "Порог проверки ≈ " + pct(threshold);
  el("unlabelled").textContent = "Без метки · " + stats.pending;
  histogram(bins);
  el("rows").replaceChildren();
  for (const row of rows) {
    const tr = document.createElement("tr");
    const time = new Date(row.created_at).toLocaleString("ru-RU", {day:"2-digit", month:"2-digit", hour:"2-digit", minute:"2-digit"});
    tr.innerHTML = [time, source(row), rub(row.amount), pct(row.score), badge(row), label(row)].map(v => "<td>" + v + "</td>").join("");
    tr.tabIndex = 0;
    tr.onclick = () => details(row);
    tr.onkeydown = event => { if (event.key === "Enter") details(row); };
    el("rows").append(tr);
  }
  if (!rows.length) el("rows").innerHTML = '<tr><td colspan="6">По этим фильтрам заявок нет.</td></tr>';
  const last = Math.max(1, Math.ceil(stats.total / 10));
  el("page").textContent = page + " из " + last;
  el("prev").disabled = page === 1;
  el("next").disabled = page === last;
}

async function waitFor(key) {
  for (let i = 0; i < 45; i++) {
    const response = await fetch("/api/refunds/" + key);
    if (response.ok) return response.json();
    if (response.status !== 404) break;
    await delay(250);
  }
  throw new Error("Заявка отправлена. Проверьте историю после обработки.");
}

function preset(high) {
  const values = high ? [21990, 8, 5, 14, 1, 5] : [3490, 14, 1, 420, 10, 1];
  form.querySelectorAll("input[type=number]").forEach((input,i) => input.value = values[i]);
  form.elements.changed.checked = high;
  el("result").replaceChildren();
}

async function resetFilters() {
  page = 1;
  for (const id of ["period", "scope", "route"]) el(id).selectedIndex = 0;
  await refresh();
}

form.onsubmit = async event => {
  event.preventDefault();
  el("error").hidden = true;
  const body = Object.fromEntries([...new FormData(form)].map(([k,v]) => [k, Number(v)]));
  body.changed = form.elements.changed.checked;
  if (body.returns > body.orders) return showError(new Error("Возвратов больше, чем заказов."));
  el("submit").disabled = true;
  el("result").textContent = "Оцениваем риск…";
  try {
    const job = await request("/api/refunds", "POST", body);
    const row = await waitFor(job.id);
    el("result").innerHTML = summary(row) + '<button id="review">Открыть карточку</button>';
    el("review").onclick = async () => {
      try { details(await request("/api/refunds/" + row.id)); } catch (e) { showError(e); }
    };
    await resetFilters();
  } catch (e) { el("result").replaceChildren(); showError(e); }
  finally { el("submit").disabled = false; }
};

async function verdict(fraud) {
  try {
    await request("/api/refunds/" + selected.id + "/verdict", "PUT", {fraud});
    el("detail").close();
    await refresh();
  } catch (e) { el("detail").close(); showError(e); }
}

el("simulate").onclick = async () => {
  el("simulate").disabled = true;
  el("error").hidden = true;
  try {
    const {ids} = await request("/api/simulate", "POST");
    await waitFor(ids.at(-1));
    await resetFilters();
  } catch (e) { showError(e); }
  finally { el("simulate").disabled = false; }
};
el("prev").onclick = () => { page--; refresh().catch(showError); };
el("next").onclick = () => { page++; refresh().catch(showError); };
el("close").onclick = () => el("detail").close();
el("ok").onclick = () => verdict(false);
el("fraud").onclick = () => verdict(true);
el("normal").onclick = () => preset(false);
el("risky").onclick = () => preset(true);
for (const id of ["period","scope","route"]) el(id).onchange = () => { page = 1; refresh().catch(showError); };

async function heartbeat() {
  try {
    const info = await request("/health");
    el("status").textContent = info.pending ? "В очереди · " + info.pending : "Сервис работает";
    el("grafana").href = "http://" + location.hostname + ":" + info.grafana_port + "/d/recheck";
    await refresh();
  } catch { el("status").textContent = "Нет связи"; }
}
preset(false);
heartbeat();
setInterval(heartbeat, 10000);
