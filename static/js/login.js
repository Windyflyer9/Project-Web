import { api, formErrors, nextPath, whileBusy } from "./api.js";

const form = document.querySelector("#login-form");
const alert = document.querySelector("#form-alert");
const errors = formErrors(form, alert);
const button = form.querySelector("button[type=submit]");

// Keep ?next= when switching to the register page.
document.querySelector("#register-link").search = window.location.search;

if (new URLSearchParams(window.location.search).has("logged_out")) {
  errors.showAlert("You have logged out.", "success");
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const email = form.email.value.trim();
  const password = form.password.value;

  errors.clear();
  const problems = {};
  if (!email) problems.email = "Enter your email address.";
  if (!password) problems.password = "Enter your password.";
  if (Object.keys(problems).length > 0) {
    errors.showFieldErrors(problems);
    return;
  }

  whileBusy(button, "Logging in…", async () => {
    try {
      await api("/api/auth/login", { method: "POST", body: { email, password } });
      window.location.assign(nextPath());
    } catch (error) {
      errors.showAlert(error.message);
      if (error.code === "wrong_credentials") {
        form.password.value = "";
        form.password.focus();
      }
    }
  });
});
