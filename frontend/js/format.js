// Hebrew display helpers. Identifiers stay English; only output strings are Hebrew.

const dateFmt = new Intl.DateTimeFormat("he-IL", { day: "numeric", month: "short", year: "numeric" });
const shortDateFmt = new Intl.DateTimeFormat("he-IL", { day: "numeric", month: "short" });
const timeFmt = new Intl.DateTimeFormat("he-IL", { hour: "2-digit", minute: "2-digit" });
const weekdayFmt = new Intl.DateTimeFormat("he-IL", { weekday: "long", day: "numeric", month: "long" });

export const fmtDate = (d) => dateFmt.format(new Date(d));
export const fmtShortDate = (d) => shortDateFmt.format(new Date(d));
export const fmtTime = (d) => timeFmt.format(new Date(d));
export const fmtDateTime = (d) => `${shortDateFmt.format(new Date(d))}, ${timeFmt.format(new Date(d))}`;
export const fmtToday = () => weekdayFmt.format(new Date());

function plural(n, one, two, many) {
  if (n === 1) return one;
  if (n === 2 && two) return two;
  return `${n} ${many}`;
}

export function ageLabel(age) {
  const { years, months, days_old: days } = age;
  if (years === 0 && months === 0) return days <= 1 ? "נולד/ה היום" : `${days} ימים`;
  const y = years ? plural(years, "שנה", "שנתיים", "שנים") : "";
  const m = months ? plural(months, "חודש", "חודשיים", "חודשים") : "";
  if (y && m) return `${y} ו${/^\d/.test(m) ? "-" : ""}${m}`;
  return y || m;
}

/** "2:15" style elapsed duration (hours:minutes), capped display for days. */
export function elapsedLabel(fromIso, now = Date.now()) {
  const minutes = Math.max(0, Math.floor((now - new Date(fromIso).getTime()) / 60000));
  if (minutes >= 48 * 60) return `${Math.floor(minutes / 1440)} ימים`;
  const h = Math.floor(minutes / 60);
  const m = String(minutes % 60).padStart(2, "0");
  return `${h}:${m}`;
}

export function relativeDays(days) {
  if (days === 0) return "היום";
  if (days === 1) return "מחר";
  if (days === -1) return "אתמול";
  if (days < 0) return `לפני ${plural(-days, "יום", "יומיים", "ימים")}`;
  return `בעוד ${plural(days, "יום", "יומיים", "ימים")}`;
}

export function relativeFromNow(iso, now = Date.now()) {
  const diffH = (new Date(iso).getTime() - now) / 3600000;
  if (diffH < 0) return "עבר";
  if (diffH < 1) return "בעוד פחות משעה";
  if (diffH < 24) return `בעוד ${plural(Math.round(diffH), "שעה", "שעתיים", "שעות")}`;
  return relativeDays(Math.round(diffH / 24));
}

export const KIND_LABELS = { illness: "מחלה", vaccine: "חיסון", treatment: "טיפול", checkup: "בדיקה" };
export const SEX_LABELS = { male: "זכר", female: "נקבה" };

/** <input type="datetime-local"> value for "now" in the browser's zone. */
export function localInputNow(date = new Date()) {
  const off = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - off).toISOString().slice(0, 16);
}
export const localDateToday = () => localInputNow().slice(0, 10);

/** datetime-local string -> ISO with zone (the browser's local time). */
export const localInputToIso = (value) => (value ? new Date(value).toISOString() : null);

export function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
