import { api, formErrors, nextPath, whileBusy } from "./api.js";

const form = document.querySelector("#register-form");
const errors = formErrors(form, document.querySelector("#form-alert"));
const button = form.querySelector("button[type=submit]");

// Keep ?next= when switching to the login page.
document.querySelector("#login-link").search = window.location.search;

function validate(email, password, confirm) {
  const problems = {};
  const emailInput = form.querySelector("#email");
  if (!email) problems.email = "Enter your email address.";
  else if (emailInput.validity.typeMismatch) problems.email = "Enter a valid email address, like ana@example.com.";
  if (password.length < 8 || password.length > 128) problems.password = "The password must be 8 to 128 characters.";
  if (!confirm) problems.confirm = "Repeat the password.";
  else if (confirm !== password) problems.confirm = "The passwords do not match.";
  return problems;
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const email = form.email.value.trim();
  const password = form.password.value;
  const confirm = form.confirm.value;

  errors.clear();
  const problems = validate(email, password, confirm);
  if (Object.keys(problems).length > 0) {
    errors.showFieldErrors(problems);
    return;
  }

  whileBusy(button, "Creating account…", async () => {
    try {
      await api("/api/auth/register", { method: "POST", body: { email, password } });
      // Account created: log straight in so the user does not type the password twice.
      await api("/api/auth/login", { method: "POST", body: { email, password } });
      window.location.assign(nextPath());
    } catch (error) {
      if (error.code === "email_taken") {
        errors.showFieldErrors({ email: error.message });
      } else {
        errors.showAlert(error.message);
      }
    }
  });
});
