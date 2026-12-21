/**
 * CAMS Frontend Validation Utilities
 * ===================================
 * Pakistani mobile (03XXXXXXXXX) and Date-of-Birth helpers.
 * Used by React forms and client-side checks.
 */

import { todayISO, todayDate } from "./format";

// ---------------------------------------------------------------------------
// Pakistani Mobile Number
// ---------------------------------------------------------------------------

export const PAKISTAN_MOBILE_REGEX = /^03\d{9}$/;

/**
 * Returns true only for exact 11-digit numbers starting with 03.
 * @param {string} phone
 * @returns {boolean}
 */
export function isValidPakistanMobile(phone) {
  if (!phone || typeof phone !== "string") return false;
  const cleaned = phone.trim().replace(/[\s-]/g, "");
  return PAKISTAN_MOBILE_REGEX.test(cleaned);
}

/**
 * Light normalization + validation.
 * Converts +92 / 92 prefixes when possible.
 * @param {string} phone
 * @returns {string|null} normalized 03XXXXXXXXX or null
 */
export function normalizePakistanMobile(phone) {
  if (!phone) return null;
  let cleaned = phone.trim().replace(/[\s-]/g, "");
  if (cleaned.startsWith("+92") && cleaned.length === 13) {
    cleaned = "0" + cleaned.slice(3);
  } else if (cleaned.startsWith("92") && cleaned.length === 12) {
    cleaned = "0" + cleaned.slice(2);
  }
  return isValidPakistanMobile(cleaned) ? cleaned : null;
}

/**
 * Instant validation message for form UI.
 * @param {string} phone
 * @returns {string|null} error message or null if valid
 */
export function getMobileError(phone) {
  if (!phone || !phone.trim()) return "Mobile number is required.";
  const cleaned = phone.trim().replace(/[\s-]/g, "");
  if (!/^\d+$/.test(cleaned)) return "Mobile number must contain only digits.";
  if (cleaned.length !== 11) return "Mobile number must be exactly 11 digits.";
  if (!cleaned.startsWith("03")) return "Mobile number must start with 03.";
  return null; // valid
}

// ---------------------------------------------------------------------------
// Date of Birth
// ---------------------------------------------------------------------------

/**
 * Returns today's date as YYYY-MM-DD (local).
 */
export function getTodayISO() {
  return todayISO();   // Karachi calendar day (see utils/format.js)
}

/**
 * DOB must not be in the future.
 * @param {string|Date} dob - ISO string or Date object
 * @returns {boolean}
 */
export function isValidDob(dob) {
  if (!dob) return false;
  const d = typeof dob === "string" ? new Date(dob + "T00:00:00") : dob;
  if (Number.isNaN(d.getTime())) return false;
  const today = todayDate();
  d.setHours(0, 0, 0, 0);
  return d <= today;
}

/**
 * Calculate completed age in years.
 * @param {string|Date} dob
 * @param {Date} [onDate]
 * @returns {number|null}
 */
export function calculateAge(dob, onDate = todayDate()) {
  if (!dob) return null;
  const birth = typeof dob === "string" ? new Date(dob + "T00:00:00") : dob;
  if (Number.isNaN(birth.getTime())) return null;
  let age = onDate.getFullYear() - birth.getFullYear();
  const m = onDate.getMonth() - birth.getMonth();
  if (m < 0 || (m === 0 && onDate.getDate() < birth.getDate())) {
    age--;
  }
  return age >= 0 ? age : null;
}

/**
 * Map age to CAMS age-group label.
 * @param {number} age
 * @returns {string|null}
 */
export function getAgeGroup(age) {
  if (age >= 9 && age <= 12) return "Under-13";
  if (age >= 13 && age <= 15) return "Under-16";
  if (age >= 16 && age <= 18) return "Under-19";
  if (age >= 19 && age <= 35) return "Senior";
  return null;
}

/**
 * Instant DOB error message for forms.
 * @param {string} dob - YYYY-MM-DD
 * @returns {string|null}
 */
export function getDobError(dob) {
  if (!dob) return "Date of birth is required.";
  if (!isValidDob(dob)) return "Date of birth cannot be in the future.";
  const age = calculateAge(dob);
  if (age !== null && age < 5) return "Player must be at least 5 years old.";
  if (age !== null && age > 50) return "Please verify the date of birth.";
  return null;
}

// ---------------------------------------------------------------------------
// HTML Input Helpers
// ---------------------------------------------------------------------------

/**
 * Props to spread onto <input type="date"> for DOB fields.
 */
export function dobInputProps() {
  return {
    type: "date",
    max: getTodayISO(),
    // optional min if desired: min: "1970-01-01"
  };
}

/**
 * Props for Pakistani mobile input.
 */
export function mobileInputProps() {
  return {
    type: "tel",
    inputMode: "numeric",
    pattern: "03[0-9]{9}",
    maxLength: 11,
    placeholder: "03XXXXXXXXX",
  };
}

// ---------------------------------------------------------------------------
// Person names (same rule as backend validate_person_name)
// English letters + single spaces, at least 3 letters, max 120 characters.
// ---------------------------------------------------------------------------

export const PERSON_NAME_REGEX = /^[A-Za-z]+( [A-Za-z]+)*$/;

/** Remove everything that is not a letter or space while the user types. */
export function sanitizeName(value) {
  return (value || "").replace(/[^A-Za-z ]/g, "").replace(/ {2,}/g, " ").replace(/^ /, "");
}

/** @returns {string|null} error message or null if valid */
export function getNameError(name, label = "Name") {
  const v = (name || "").trim();
  if (!v) return `${label} is required.`;
  if (v.length > 120) return `${label} must be at most 120 characters.`;
  if (!/^[A-Za-z ]+$/.test(v)) return `${label} can contain English letters and spaces only.`;
  if (!PERSON_NAME_REGEX.test(v)) return `${label} must use single spaces between words.`;
  if (v.replace(/ /g, "").length < 3) return `${label} must have at least 3 letters.`;
  return null;
}

/** Optional person name: empty is fine. */
export function getOptionalNameError(name, label = "Name") {
  return (name || "").trim() ? getNameError(name, label) : null;
}

/** Keep digits only (max 11) while typing a phone number. */
export function sanitizePhone(value) {
  return (value || "").replace(/\D/g, "").slice(0, 11);
}

export function getPasswordError(pw) {
  if (!pw) return "Password is required.";
  if (pw.length < 8) return "Password must be at least 8 characters.";
  if (pw.length > 128) return "Password must be at most 128 characters.";
  if (!/[A-Za-z]/.test(pw) || !/\d/.test(pw)) return "Password must contain at least one letter and one number.";
  return null;
}

/** Positive number check for money / quantity inputs. */
export function getPositiveNumberError(value, label = "Amount", { max = 10000000, integer = false } = {}) {
  if (value === "" || value === null || value === undefined) return `${label} is required.`;
  const n = Number(value);
  if (!Number.isFinite(n)) return `${label} must be a number.`;
  if (n <= 0) return `${label} must be greater than 0.`;
  if (integer && !Number.isInteger(n)) return `${label} must be a whole number.`;
  if (n > max) return `${label} is too large.`;
  return null;
}

export function getEmailError(email) {
  const v = (email || "").trim();
  if (!v) return "Email is required.";
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v)) return "Enter a valid email address.";
  return null;
}
