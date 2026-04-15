/**
 * Shared client-side validation helpers.
 * Rules here MIRROR the backend serializers — backend is always authoritative.
 */

/**
 * Validate password complexity.
 * Returns an array of error strings (empty = valid).
 */
export function validatePassword(password) {
  const errors = [];
  if (password.length < 8) {
    errors.push("At least 8 characters.");
  }
  if (!/[A-Z]/.test(password)) {
    errors.push("At least one uppercase letter.");
  }
  if (!/[a-z]/.test(password)) {
    errors.push("At least one lowercase letter.");
  }
  if (!/\d/.test(password)) {
    errors.push("At least one number.");
  }
  if (!/[!@#$%^&*()\-_=+\[\]{};':",.<>?/\\|`~]/.test(password)) {
    errors.push("At least one special character (!@#$%^&* etc.).");
  }
  return errors;
}

/** Normalize email: lowercase + trim. */
export function normalizeEmail(email) {
  return email.trim().toLowerCase();
}
