// Shared helpers for talking to the API and showing errors accessibly.

/** Thrown for any non-2xx answer; carries the API's {"error": {code, message}}. */
export class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const NETWORK_MESSAGE = "Could not reach the server. Check your connection and try again.";

/** fetch() wrapper: sends the session cookie, JSON in and out, errors as ApiError. */
export async function api(path, { method = "GET", body } = {}) {
  let response;
  try {
    response = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "network_error", NETWORK_MESSAGE);
  }

  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = data?.error;
    throw new ApiError(
      response.status,
      error?.code ?? "unknown_error",
      error?.message ?? "Something went wrong. Please try again.",
    );
  }
  return data;
}

/** Where to go after login: ?next=/path if it is a same-site path, otherwise "/". */
export function nextPath() {
  const next = new URLSearchParams(window.location.search).get("next");
  if (!next) return "/";
  // Resolve the URL and compare origins: startsWith("/") alone lets "/\evil.com" through,
  // because browsers treat "/\" like "//" (another site).
  const url = new URL(next, window.location.origin);
  return url.origin === window.location.origin ? url.pathname + url.search + url.hash : "/";
}

/**
 * Accessible form errors. `alert` is an element with aria-live="polite" that is already
 * in the page, so screen readers announce whatever text we put in it.
 */
export function formErrors(form, alert) {
  function clear() {
    alert.textContent = "";
    alert.className = "alert";
    for (const input of form.querySelectorAll("[aria-invalid]")) {
      input.removeAttribute("aria-invalid");
    }
    for (const message of form.querySelectorAll(".field-error")) {
      message.textContent = "";
    }
  }

  /** Mark fields as invalid. `problems` maps input id -> message. Focuses the first one. */
  function showFieldErrors(problems) {
    const ids = Object.keys(problems);
    for (const id of ids) {
      const input = form.querySelector(`#${id}`);
      input.setAttribute("aria-invalid", "true");
      form.querySelector(`#${id}-error`).textContent = problems[id];
    }
    showAlert(
      ids.length === 1 ? "Please fix the error below." : `Please fix the ${ids.length} errors below.`,
    );
    form.querySelector(`#${ids[0]}`).focus();
  }

  function showAlert(message, kind = "error") {
    alert.className = `alert ${kind}`;
    // Clear first so the same message twice in a row is announced again.
    alert.textContent = "";
    window.setTimeout(() => {
      alert.textContent = message;
    }, 50);
  }

  return { clear, showFieldErrors, showAlert };
}

/** Prevents double submits and tells assistive tech the button is working. */
export async function whileBusy(button, busyLabel, task) {
  if (button.getAttribute("aria-busy") === "true") return;
  const label = button.textContent;
  button.setAttribute("aria-busy", "true");
  button.textContent = busyLabel;
  try {
    await task();
  } finally {
    button.removeAttribute("aria-busy");
    button.textContent = label;
  }
}
