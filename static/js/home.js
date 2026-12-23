import { api, whileBusy } from "./api.js";

const alert = document.querySelector("#page-alert");

function showError(message) {
  alert.className = "alert error";
  alert.textContent = message;
}

async function loadUser() {
  try {
    const user = await api("/api/auth/me");
    document.querySelector("#user-email").textContent = user.email;
    document.querySelector("#account").hidden = false;
    document.querySelector("#content").hidden = false;
  } catch (error) {
    if (error.status === 401) {
      // Not logged in: go to the login page and come back here afterwards.
      const here = window.location.pathname + window.location.search;
      window.location.replace(`/login?next=${encodeURIComponent(here)}`);
    } else {
      showError(error.message);
    }
  }
}

const logout = document.querySelector("#logout");
logout.addEventListener("click", () => {
  whileBusy(logout, "Logging out…", async () => {
    try {
      await api("/api/auth/logout", { method: "POST" });
      window.location.assign("/login?logged_out");
    } catch (error) {
      showError(error.message);
    }
  });
});

loadUser();
