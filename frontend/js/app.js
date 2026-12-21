import { api, clean } from "./api.js";
import {
  KIND_LABELS, SEX_LABELS, ageLabel, elapsedLabel, escapeHtml as h, fmtDate, fmtDateTime,
  fmtShortDate, fmtTime, fmtToday, localDateToday, localInputNow, localInputToIso,
  relativeDays, relativeFromNow,
} from "./format.js";

const state = { dogs: [], config: null, timer: null };
const $ = (sel, root = document) => root.querySelector(sel);
const CACHE_KEY = "pawtrack:dogs";

// ------------------------------------------------------------------ toast --
let toastTimer;
function toast(message, isError = false) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2800);
}

// ------------------------------------------------------------------- load --
async function load() {
  try {
    state.dogs = await api.dogs();
    $("#offline-banner").hidden = true;
    try { localStorage.setItem(CACHE_KEY, JSON.stringify(state.dogs)); } catch { /* storage unavailable */ }
  } catch (err) {
    console.warn("load failed", err);
    $("#offline-banner").hidden = false;
    try { state.dogs = JSON.parse(localStorage.getItem(CACHE_KEY) || "[]"); } catch { state.dogs = []; }
  }
  render();
}

// ----------------------------------------------------------------- render --
function render() {
  $("#today-label").textContent = fmtToday();
  const grid = $("#dog-grid");
  $("#empty-state").hidden = state.dogs.length > 0;
  grid.innerHTML = state.dogs.map(dogCard).join("");
  renderSummary();
  tickTimers();
}

function renderSummary() {
  const dogs = state.dogs;
  if (!dogs.length) { $("#summary-strip").innerHTML = ""; return; }
  const walks = dogs.filter((d) => d.walk.overdue).length;
  const meals = dogs.filter((d) => d.alerts.includes("meal_missed")).length;
  const vacc = dogs.filter((d) => d.alerts.some((a) => a.startsWith("vaccine"))).length;
  const appts = dogs.filter((d) => d.alerts.includes("appointment_soon")).length;
  const pills = [];
  if (walks) pills.push(`<span class="pill warn">🦮 ${walks} ממתינים לטיול</span>`);
  if (meals) pills.push(`<span class="pill warn">🍽️ ${meals} עם ארוחה שהוחמצה</span>`);
  if (vacc) pills.push(`<span class="pill warn">💉 ${vacc} עם חיסון קרוב/באיחור</span>`);
  if (appts) pills.push(`<span class="pill">🩺 ${appts} עם תור ב-48 שעות</span>`);
  if (!pills.length) pills.push(`<span class="pill ok">✓ הכל מעודכן</span>`);
  $("#summary-strip").innerHTML = pills.join("");
}

function walkRow(d) {
  const w = d.walk;
  if (!w.last_walk_at) {
    return `<li class="status alert" data-walk-row data-dog="${d.id}">
      <span class="ico">🦮</span><span class="grow"><span class="label">טיול אחרון</span>
      <span class="value">עוד לא נרשם טיול</span></span></li>`;
  }
  return `<li class="status ${w.overdue ? "alert" : "ok"}" data-walk-row data-dog="${d.id}"
      data-last="${h(w.last_walk_at)}" data-threshold="${w.threshold_hours}">
    <span class="ico">🦮</span>
    <span class="grow"><span class="label">טיול אחרון · ${fmtTime(w.last_walk_at)}</span>
      <span class="value">לפני <span class="timer">${elapsedLabel(w.last_walk_at)}</span> שעות</span></span>
    ${w.overdue ? `<span class="chip missed">מעל ${w.threshold_hours} ש׳</span>` : ""}
  </li>`;
}

function mealRow(d) {
  const m = d.meals;
  const icons = { fed: "✓", missed: "✗", pending: "⏳", upcoming: "○" };
  const chips = m.slots.map((s) =>
    `<span class="chip ${s.state}">${icons[s.state]} ${h(s.label)} ${s.time_of_day}</span>`).join("");
  const cls = m.slots.some((s) => s.state === "missed") ? "alert" : m.ate_today ? "ok" : m.slots.some((s) => s.state === "pending") ? "warn" : "";
  const text = m.ate_today ? `כן · ${m.meals_count} ${m.meals_count === 1 ? "ארוחה" : "ארוחות"}` : "עוד לא";
  return `<li class="status ${cls}"><span class="ico">🍽️</span>
    <span class="grow"><span class="label">אכל/ה היום?</span><span class="value">${text}</span>
    ${chips ? `<div class="chips">${chips}</div>` : `<div class="hint">לא הוגדרו זמני ארוחות</div>`}</span></li>`;
}

function vaccineRow(d) {
  const relevant = d.vaccines.filter((v) => v.state !== "later");
  const next = relevant[0] || d.vaccines[0];
  if (!next) return "";
  const cls = next.state === "overdue" ? "alert" : next.state === "due_soon" ? "warn" : "";
  const more = relevant.length > 1 ? ` <span class="chip">+${relevant.length - 1}</span>` : "";
  return `<li class="status ${cls}"><span class="ico">💉</span>
    <span class="grow"><span class="label">${next.state === "overdue" ? "חיסון באיחור" : "חיסון הבא"}</span>
    <span class="value">${h(next.title)} · ${relativeDays(next.days_until)} (${fmtShortDate(next.due_date)})</span></span>${more}</li>`;
}

function appointmentRow(d) {
  const a = d.next_appointment;
  if (!a) return "";
  const soon = d.alerts.includes("appointment_soon");
  return `<li class="status ${soon ? "warn" : ""}"><span class="ico">🩺</span>
    <span class="grow"><span class="label">תור לווטרינר · ${relativeFromNow(a.scheduled_at)}</span>
    <span class="value">${h(a.reason)} · ${fmtDateTime(a.scheduled_at)}</span></span></li>`;
}

function illnessRow(d) {
  if (!d.active_illnesses.length) return "";
  return `<li class="status warn"><span class="ico">🤒</span>
    <span class="grow"><span class="label">מחלות פעילות</span>
    <span class="value">${d.active_illnesses.map((i) => h(i.title)).join(", ")}</span></span></li>`;
}

function dogCard(d) {
  const initial = h([...d.name][0] || "🐾");
  const meta = [d.breed, ageLabel(d.age), d.sex ? SEX_LABELS[d.sex] : null].filter(Boolean).map(h).join(" · ");
  const weight = d.latest_weight
    ? `<div class="weight-badge"><strong>${d.latest_weight.weight_kg}</strong><span>ק״ג</span></div>` : "";
  const alerting = d.alerts.some((a) => ["walk_overdue", "meal_missed", "vaccine_overdue"].includes(a));
  return `<article class="card ${alerting ? "has-alert" : ""}" id="dog-${d.id}" data-dog="${d.id}">
    <div class="dog-head">
      <div class="avatar ${d.sex === "female" ? "female" : ""}" aria-hidden="true">${initial}</div>
      <div class="dog-title"><h2>${h(d.name)}</h2><p class="dog-meta">${meta}</p></div>
      ${weight}
    </div>
    <ul class="status-list">
      ${walkRow(d)}${mealRow(d)}${vaccineRow(d)}${appointmentRow(d)}${illnessRow(d)}
    </ul>
    <div class="actions" role="group" aria-label="פעולות מהירות עבור ${h(d.name)}">
      <button class="action primary" type="button" data-action="walk"><span>🦮</span><span>טיול</span></button>
      <button class="action" type="button" data-action="meal"><span>🍽️</span><span>ארוחה</span></button>
      <button class="action" type="button" data-action="weight"><span>⚖️</span><span>משקל</span></button>
      <button class="action" type="button" data-action="health"><span>💊</span><span>בריאות</span></button>
      <button class="action" type="button" data-action="appointment"><span>📅</span><span>תור</span></button>
    </div>
    <div class="card-foot"><button class="link-btn" type="button" data-action="details">פרטים והיסטוריה ←</button></div>
  </article>`;
}

/** Live walk timers: refresh elapsed time + overdue highlight without refetching. */
function tickTimers() {
  const now = Date.now();
  document.querySelectorAll("[data-walk-row][data-last]").forEach((row) => {
    const last = row.dataset.last;
    const thresholdMs = Number(row.dataset.threshold) * 3600000;
    const overdue = now - new Date(last).getTime() > thresholdMs;
    row.querySelector(".timer").textContent = elapsedLabel(last, now);
    row.classList.toggle("alert", overdue);
    row.classList.toggle("ok", !overdue);
  });
}

// ------------------------------------------------------------------ sheet --
const sheet = $("#sheet");

/**
 * Open the bottom sheet with a form. `onSubmit(formData)` may throw to keep it open.
 * Returns nothing; closes and reloads on success.
 */
function openSheet({ title, body, submitLabel = "שמירה", onSubmit, footer, onOpen }) {
  $("#sheet-title").textContent = title;
  $("#sheet-body").innerHTML = body;
  const foot = $("#sheet-footer");
  foot.innerHTML = footer ?? (onSubmit
    ? `<button class="btn btn-primary" type="submit" value="save">${submitLabel}</button>
       <button class="btn" type="submit" value="cancel" formnovalidate>ביטול</button>` : "");
  sheet._onSubmit = onSubmit;
  sheet.showModal();
  onOpen?.($("#sheet-body"));
  const first = $("#sheet-body input, #sheet-body select, #sheet-body textarea");
  if (first && window.matchMedia("(min-width: 640px)").matches) first.focus();
}

$("#sheet-form").addEventListener("submit", async (ev) => {
  const submitter = ev.submitter;
  if (!submitter || submitter.value !== "save" || !sheet._onSubmit) return; // cancel closes naturally
  ev.preventDefault();
  const form = ev.currentTarget;
  if (!form.checkValidity()) { form.reportValidity(); return; }
  submitter.disabled = true;
  try {
    const message = await sheet._onSubmit(new FormData(form));
    sheet.close();
    toast(message || "נשמר ✓");
    await load();
  } catch (err) {
    toast(err.message || "שמירה נכשלה", true);
  } finally {
    submitter.disabled = false;
  }
});

sheet.addEventListener("click", (ev) => { if (ev.target === sheet) sheet.close(); }); // click backdrop
$("#sheet-close").addEventListener("click", () => sheet.close());

const field = (label, input, hint = "") =>
  `<label class="field"><span>${label}</span>${input}${hint ? `<p class="hint">${hint}</p>` : ""}</label>`;
const num = (v) => (v === "" || v === null ? null : Number(v));
const dogById = (id) => state.dogs.find((d) => d.id === Number(id));

// ---------------------------------------------------------- quick actions --
const actions = {
  walk(dog) {
    openSheet({
      title: `🦮 טיול עם ${dog.name}`,
      submitLabel: "רישום טיול",
      body: `
        ${field("מתי?", `<input type="datetime-local" name="walked_at" value="${localInputNow()}" max="${localInputNow()}" required>`)}
        <div class="row">
          ${field("משך (דקות)", `<input type="number" name="duration_minutes" min="0" max="600" inputmode="numeric" placeholder="30">`)}
          ${field("הערה", `<input name="note" maxlength="200" placeholder="פארק, ים…">`)}
        </div>`,
      onSubmit: async (f) => {
        await api.logWalk(dog.id, clean({
          walked_at: localInputToIso(f.get("walked_at")), duration_minutes: num(f.get("duration_minutes")), note: f.get("note"),
        }));
        return `טיול נרשם ל${dog.name} ✓`;
      },
    });
  },

  meal(dog) {
    const options = dog.meals.slots.map((s) =>
      `<option value="${s.schedule_id}" ${s.state === "pending" || s.state === "missed" ? "selected" : ""}>${h(s.label)} (${s.time_of_day})</option>`).join("");
    openSheet({
      title: `🍽️ ארוחה ל${dog.name}`,
      submitLabel: "רישום ארוחה",
      body: `
        ${field("איזו ארוחה?", `<select name="schedule_id"><option value="">זיהוי אוטומטי לפי השעה</option>${options}</select>`)}
        <div class="row">
          ${field("מתי?", `<input type="datetime-local" name="fed_at" value="${localInputNow()}" max="${localInputNow()}" required>`)}
          ${field("כמות (גרם)", `<input type="number" name="amount_grams" min="0" max="5000" inputmode="numeric">`)}
        </div>`,
      onSubmit: async (f) => {
        await api.logMeal(dog.id, clean({
          fed_at: localInputToIso(f.get("fed_at")), schedule_id: num(f.get("schedule_id")), amount_grams: num(f.get("amount_grams")),
        }));
        return `ארוחה נרשמה ל${dog.name} ✓`;
      },
    });
  },

  weight(dog) {
    const last = dog.latest_weight ? `משקל אחרון: ${dog.latest_weight.weight_kg} ק״ג (${fmtDate(dog.latest_weight.measured_at)})` : "";
    openSheet({
      title: `⚖️ שקילה — ${dog.name}`,
      body: `${field("משקל (ק״ג)", `<input type="number" name="weight_kg" step="0.1" min="0.1" max="150" inputmode="decimal" required>`, last)}
             ${field("הערה", `<input name="note" maxlength="200">`)}`,
      onSubmit: async (f) => {
        await api.addWeight(dog.id, clean({ weight_kg: num(f.get("weight_kg")), note: f.get("note") }));
        return "המשקל נשמר ✓";
      },
    });
  },

  health(dog) {
    openSheet({
      title: `💊 רשומה רפואית — ${dog.name}`,
      body: `
        <div class="row">
          ${field("סוג", `<select name="kind" required>${Object.entries(KIND_LABELS).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select>`)}
          ${field("סטטוס", `<select name="status"><option value="active">פעיל</option><option value="resolved">הסתיים</option></select>`)}
        </div>
        ${field("כותרת", `<input name="title" required maxlength="120" placeholder="למשל: כלבת / דלקת אוזניים">`)}
        <div class="row">
          ${field("תאריך", `<input type="date" name="record_date" value="${localDateToday()}" required>`)}
          ${field("מועד הבא", `<input type="date" name="next_due_date">`, "לחיסונים — לתזכורת")}
        </div>
        ${field("הערות", `<textarea name="notes" rows="2" maxlength="2000"></textarea>`)}`,
      onSubmit: async (f) => {
        await api.addHealthRecord(dog.id, clean({
          kind: f.get("kind"), status: f.get("status"), title: f.get("title"),
          record_date: f.get("record_date"), next_due_date: f.get("next_due_date"), notes: f.get("notes"),
        }));
        return "הרשומה נשמרה ✓";
      },
    });
  },

  appointment(dog) {
    openSheet({
      title: `📅 תור לווטרינר — ${dog.name}`,
      body: `
        ${field("מתי?", `<input type="datetime-local" name="scheduled_at" min="${localInputNow()}" required>`)}
        ${field("סיבה", `<input name="reason" required maxlength="200" placeholder="חיסון שנתי, ביקורת…">`)}
        <div class="row">
          ${field("וטרינר/ית", `<input name="vet_name" maxlength="200">`)}
          ${field("מיקום", `<input name="location" maxlength="200">`)}
        </div>`,
      onSubmit: async (f) => {
        await api.addAppointment(dog.id, clean({
          scheduled_at: localInputToIso(f.get("scheduled_at")), reason: f.get("reason"),
          vet_name: f.get("vet_name"), location: f.get("location"),
        }));
        return "התור נשמר ✓";
      },
    });
  },

  async details(dog) {
    let d;
    try { d = await api.dog(dog.id); } catch (err) { toast(err.message, true); return; }
    openSheet({ title: `${d.name} — פרטים`, body: detailsBody(d), footer: `<button class="btn btn-danger" type="button" data-detail="delete-dog" data-id="${d.id}">מחיקת ${h(d.name)}</button>` });
  },
};

function sparkline(weights) {
  const pts = [...weights].reverse(); // oldest -> newest
  if (pts.length < 2) return "";
  const W = 300, H = 70, P = 8;
  const ys = pts.map((p) => p.weight_kg);
  const min = Math.min(...ys), max = Math.max(...ys), span = max - min || 1;
  const xy = pts.map((p, i) => [P + (i * (W - 2 * P)) / (pts.length - 1), H - P - ((p.weight_kg - min) / span) * (H - 2 * P)]);
  // The chart is drawn left->right (time flows LTR even in an RTL page).
  return `<svg class="sparkline" viewBox="0 0 ${W} ${H}" role="img" aria-label="גרף משקל: ${min}–${max} ק״ג" dir="ltr">
    <path d="M${xy.map((p) => p.map((n) => n.toFixed(1)).join(",")).join(" L")}"/>
    ${xy.map(([x, y]) => `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.5"/>`).join("")}</svg>`;
}

function detailsBody(d) {
  const schedules = d.feeding_schedules.map((s) => `<li><span>${h(s.label)} · <b>${s.time_of_day}</b> <span class="muted">(${s.grace_minutes} דק׳ חסד)</span></span>
    <button class="mini-btn" type="button" data-detail="del-schedule" data-id="${s.id}">הסרה</button></li>`).join("");
  const health = d.health_records.map((r) => `<li class="${r.status}"><span>${KIND_LABELS[r.kind]} · <b>${h(r.title)}</b>
      <span class="muted">${fmtDate(r.record_date)}${r.next_due_date ? ` · הבא: ${fmtDate(r.next_due_date)}` : ""}</span></span>
    ${r.status === "active" && r.kind !== "vaccine" ? `<button class="mini-btn" type="button" data-detail="resolve" data-id="${r.id}">סומן כהסתיים</button>` : ""}</li>`).join("");
  const appts = d.appointments.filter((a) => a.status === "scheduled").map((a) => `<li><span><b>${h(a.reason)}</b>
      <span class="muted">${fmtDateTime(a.scheduled_at)}${a.vet_name ? ` · ${h(a.vet_name)}` : ""}</span></span>
    <span><button class="mini-btn" type="button" data-detail="appt-done" data-id="${a.id}">בוצע</button>
    <button class="mini-btn" type="button" data-detail="appt-cancel" data-id="${a.id}">ביטול</button></span></li>`).join("");
  const walks = d.recent_walks.map((w) => `<li><span>${fmtDateTime(w.walked_at)}</span><span class="muted">${w.duration_minutes ? `${w.duration_minutes} דק׳` : ""}</span></li>`).join("");
  return `
    <p class="hint">נולד/ה ב-${fmtDate(d.birth_date)} · גיל ${ageLabel(d.age)} · התראת טיול אחרי ${d.walk_threshold_hours} שעות</p>
    ${d.notes ? `<p>${h(d.notes)}</p>` : ""}
    <section class="section"><h3>משקל</h3>${sparkline(d.weights) || '<p class="hint">צריך לפחות שתי שקילות לגרף.</p>'}
      <ul class="list">${d.weights.slice(0, 4).map((w) => `<li><span>${w.weight_kg} ק״ג</span><span class="muted">${fmtDate(w.measured_at)}</span></li>`).join("")}</ul></section>
    <section class="section"><h3>זמני ארוחות</h3><ul class="list">${schedules || '<li class="muted">אין זמני ארוחות</li>'}</ul>
      <div class="row">
        <input class="field-inline" name="new_label" placeholder="שם (בוקר)" maxlength="50" aria-label="שם ארוחה">
        <span style="display:flex;gap:6px"><input type="time" name="new_time" aria-label="שעה" style="flex:1"><button class="mini-btn" type="button" data-detail="add-schedule" data-id="${d.id}">הוספה</button></span>
      </div></section>
    <section class="section"><h3>תורים קרובים</h3><ul class="list">${appts || '<li class="muted">אין תורים מתוכננים</li>'}</ul></section>
    <section class="section"><h3>היסטוריה רפואית</h3><ul class="list">${health || '<li class="muted">אין רשומות</li>'}</ul></section>
    <section class="section"><h3>טיולים אחרונים</h3><ul class="list">${walks || '<li class="muted">אין טיולים</li>'}</ul></section>`;
}

// Actions inside the details sheet.
$("#sheet-body").addEventListener("click", async (ev) => {
  const btn = ev.target.closest("[data-detail]");
  if (btn) await handleDetail(btn);
});
$("#sheet-footer").addEventListener("click", async (ev) => {
  const btn = ev.target.closest("[data-detail]");
  if (btn) await handleDetail(btn);
});

async function handleDetail(btn) {
  const id = Number(btn.dataset.id);
  const kind = btn.dataset.detail;
  const detailDogId = currentDetailDogId();
  try {
    if (kind === "del-schedule") await api.deleteFeedingSchedule(id);
    else if (kind === "resolve") await api.updateHealthRecord(id, { status: "resolved" });
    else if (kind === "appt-done") await api.updateAppointment(id, { status: "done" });
    else if (kind === "appt-cancel") await api.updateAppointment(id, { status: "cancelled" });
    else if (kind === "add-schedule") {
      const label = $('[name="new_label"]', sheet).value.trim();
      const time = $('[name="new_time"]', sheet).value;
      if (!label || !time) { toast("צריך שם ושעה", true); return; }
      await api.addFeedingSchedule(id, { label, time_of_day: time });
    } else if (kind === "delete-dog") {
      const dog = dogById(id);
      if (!confirm(`למחוק את ${dog?.name ?? "הכלב"} וכל ההיסטוריה? אי אפשר לשחזר.`)) return;
      await api.deleteDog(id);
      sheet.close();
      toast("נמחק");
      await load();
      return;
    }
    await load();
    const dog = dogById(detailDogId);
    if (dog) await actions.details(dog); // re-render the open details sheet
  } catch (err) {
    toast(err.message, true);
  }
}

function currentDetailDogId() {
  return Number($('[data-detail="delete-dog"]', sheet)?.dataset.id);
}

// ------------------------------------------------------------- add dog ----
function addDog() {
  openSheet({
    title: "🐶 כלב חדש",
    submitLabel: "הוספה",
    body: `
      <div class="row">
        ${field("שם", `<input name="name" required maxlength="60">`)}
        ${field("תאריך לידה", `<input type="date" name="birth_date" max="${localDateToday()}" required>`)}
      </div>
      <div class="row">
        ${field("גזע", `<input name="breed" maxlength="200">`)}
        ${field("מין", `<select name="sex"><option value="">—</option><option value="male">זכר</option><option value="female">נקבה</option></select>`)}
      </div>
      <div class="row">
        ${field("משקל נוכחי (ק״ג)", `<input type="number" name="initial_weight_kg" step="0.1" min="0.1" max="150" inputmode="decimal">`)}
        ${field("התראת טיול אחרי (שעות)", `<input type="number" name="walk_threshold_hours" value="5" step="0.5" min="0.5" max="48">`)}
      </div>
      ${field("זמני ארוחות", `<input name="feeding" value="בוקר 07:30, ערב 18:30" placeholder="בוקר 07:30, ערב 18:30">`, "שם ושעה, מופרדים בפסיקים")}
      ${field("הערות", `<textarea name="notes" rows="2" maxlength="2000"></textarea>`)}`,
    onSubmit: async (f) => {
      const schedules = String(f.get("feeding") || "").split(",").map((s) => s.trim()).filter(Boolean).map((s) => {
        const m = s.match(/^(.*?)\s*(\d{1,2}:\d{2})$/);
        if (!m) throw new Error(`לא הצלחתי להבין את "${s}" — פורמט: שם HH:MM`);
        return { label: m[1].trim() || "ארוחה", time_of_day: m[2].padStart(5, "0") };
      });
      const { id } = await api.createDog(clean({
        name: f.get("name"), birth_date: f.get("birth_date"), breed: f.get("breed"), sex: f.get("sex"),
        initial_weight_kg: num(f.get("initial_weight_kg")), walk_threshold_hours: num(f.get("walk_threshold_hours")),
        notes: f.get("notes"), feeding_schedules: schedules,
      }));
      setTimeout(() => document.getElementById(`dog-${id}`)?.scrollIntoView({ behavior: "smooth" }), 300);
      return `${f.get("name")} נוסף/ה ✓`;
    },
  });
}

// --------------------------------------------------------- notifications --
function urlBase64ToUint8Array(base64) {
  const padding = "=".repeat((4 - (base64.length % 4)) % 4);
  const raw = atob((base64 + padding).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)));
}

async function currentSubscription() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) return null;
  const reg = await navigator.serviceWorker.ready;
  return reg.pushManager.getSubscription();
}

async function refreshBell() {
  const sub = await currentSubscription().catch(() => null);
  $("#btn-notifications").classList.toggle("active", Boolean(sub));
}

async function notificationsSheet() {
  const supported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  const sub = supported ? await currentSubscription().catch(() => null) : null;
  const cfg = state.config || {};
  openSheet({
    title: "🔔 התראות",
    body: `
      <p>PawTrack שולח תזכורות על טיול שלא בוצע מעל ${cfg.walk_overdue_hours ?? 5} שעות, ארוחה שהוחמצה,
         וחיסונים/תורים ב-${cfg.reminder_window_hours ?? 48} השעות הקרובות.</p>
      <ul class="list">
        <li><span>התראות דחיפה בשרת</span><b>${cfg.web_push_configured ? "מוגדר" : "לא מוגדר (מצב ניסיון)"}</b></li>
        <li><span>אימייל בשרת</span><b>${cfg.email_configured ? "מוגדר" : "לא מוגדר (מצב ניסיון)"}</b></li>
        <li><span>במכשיר הזה</span><b>${!supported ? "לא נתמך בדפדפן" : sub ? "פעיל" : "כבוי"}</b></li>
      </ul>
      ${!supported ? '<p class="hint">באייפון: יש להוסיף את האפליקציה למסך הבית (iOS 16.4 ומעלה) ואז להפעיל.</p>' : ""}`,
    footer: `
      ${supported && !sub ? '<button class="btn btn-primary" type="button" data-push="on">הפעלת התראות במכשיר</button>' : ""}
      ${sub ? '<button class="btn" type="button" data-push="off">כיבוי במכשיר</button>' : ""}
      <button class="btn" type="button" data-push="check">בדיקת תזכורות עכשיו</button>`,
  });
}

$("#sheet-footer").addEventListener("click", async (ev) => {
  const btn = ev.target.closest("[data-push]");
  if (!btn) return;
  btn.disabled = true;
  try {
    if (btn.dataset.push === "on") await enablePush();
    else if (btn.dataset.push === "off") await disablePush();
    else {
      const report = await api.runCheck();
      toast(report.sent.length ? `נשלחו ${report.sent.length} תזכורות` : "אין תזכורות חדשות");
      return;
    }
    await refreshBell();
    sheet.close();
  } catch (err) {
    toast(err.message || "הפעולה נכשלה", true);
  } finally {
    btn.disabled = false;
  }
});

async function enablePush() {
  const { public_key: key } = await api.vapidKey();
  if (!key) throw new Error("השרת עוד לא הוגדר להתראות דחיפה (VAPID_PUBLIC_KEY חסר ב-.env)");
  const permission = await Notification.requestPermission();
  if (permission !== "granted") throw new Error("לא ניתנה הרשאה להתראות");
  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToUint8Array(key) });
  const json = sub.toJSON();
  await api.subscribePush({ endpoint: json.endpoint, keys: json.keys, user_agent: navigator.userAgent.slice(0, 300) });
  toast("התראות הופעלו ✓");
}

async function disablePush() {
  const sub = await currentSubscription();
  if (!sub) return;
  await api.unsubscribePush(sub.endpoint).catch(() => {});
  await sub.unsubscribe();
  toast("התראות כובו");
}

// ---------------------------------------------------------------- wiring --
document.addEventListener("click", (ev) => {
  const btn = ev.target.closest("[data-action]");
  if (!btn) return;
  if (btn.dataset.action === "add-dog") { addDog(); return; }
  const card = btn.closest("[data-dog]");
  const dog = card && dogById(card.dataset.dog);
  if (dog && actions[btn.dataset.action]) actions[btn.dataset.action](dog);
});
$("#btn-add-dog").addEventListener("click", addDog);
$("#btn-notifications").addEventListener("click", notificationsSheet);

document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
window.addEventListener("online", load);

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").then(refreshBell).catch((err) => console.warn("SW registration failed", err));
}

api.config().then((cfg) => { state.config = cfg; }).catch(() => {});
load().then(() => {
  if (location.hash) document.querySelector(location.hash)?.scrollIntoView();
});
state.timer = setInterval(tickTimers, 30000);
setInterval(load, 5 * 60000); // keep meal/vaccine states fresh
