/** Single money format used everywhere: "Rs. 12,500" (never the Indian-rupee sign). */
export function formatMoney(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return "Rs. 0";
  return `Rs. ${n.toLocaleString("en-PK", { maximumFractionDigits: 2 })}`;
}

/** API lists may arrive as an array or { items: [] } or null — always return an array. */
export function asList(data) {
  if (Array.isArray(data)) return data;
  if (data && Array.isArray(data.items)) return data.items;
  return [];
}

/** The academy runs on Pakistan time: every date/time the UI shows or compares uses this zone (not the browser's). */
export const APP_TIME_ZONE = "Asia/Karachi";

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;

/** Parse a backend value. Date-only strings ("2026-12-20") are calendar days and must never shift with a time zone. */
function parse(value) {
  const d = new Date(DATE_ONLY.test(String(value)) ? `${value}T00:00:00Z` : value);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** "21 Dec 2026" (Karachi calendar day; plain dates are shown as-is). */
export function formatDate(value) {
  if (!value) return "—";
  const d = parse(value);
  if (!d) return String(value);
  return d.toLocaleDateString("en-GB", {
    day: "2-digit", month: "short", year: "numeric",
    timeZone: DATE_ONLY.test(String(value)) ? "UTC" : APP_TIME_ZONE,
  });
}

/** "21 Dec 2026, 09:17 am" in Karachi time, whatever the viewer's browser zone is. */
export function formatDateTime(value) {
  if (!value) return "—";
  const d = parse(value);
  if (!d) return String(value);
  if (DATE_ONLY.test(String(value))) return formatDate(value);
  return d.toLocaleString("en-GB", {
    day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
    hour12: true, timeZone: APP_TIME_ZONE,
  });
}

/** Today in Karachi as "YYYY-MM-DD" (the browser's UTC date is a day behind for the first 5 hours after midnight). */
export function todayISO(now = new Date()) {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: APP_TIME_ZONE, year: "numeric", month: "2-digit", day: "2-digit",
  }).format(now);
}

/** Today in Karachi as a local-midnight Date, for range maths that uses getFullYear()/setDate(). */
export function todayDate(now = new Date()) {
  const [y, m, d] = todayISO(now).split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function formatTime(value) {
  return value ? String(value).slice(0, 5) : "—";
}
