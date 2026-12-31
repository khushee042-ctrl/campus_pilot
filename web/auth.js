// CampusPilot auth: email/password accounts + one-tap guest mode.
//
// Guest mode is the original anonymous flow: a per-browser UUID in
// localStorage, sent as X-CampusPilot-User. Logging in adds a server-issued
// session token (Authorization: Bearer); the server then scopes data to the
// account. Logging out returns to the same guest UUID, whose plan is kept.

const GUEST_KEY = "campuspilot-user-id";
const SESSION_KEY = "campuspilot-session";
// Set once the visitor picks guest (or dismisses the welcome card), so the
// login card only appears automatically on the very first open.
const GUEST_CHOSEN_KEY = "campuspilot-guest-chosen";

function storageGet(key) {
  try { return window.localStorage.getItem(key); } catch (e) { return null; }
}
function storageSet(key, value) {
  try { window.localStorage.setItem(key, value); } catch (e) { /* private mode */ }
}
function storageRemove(key) {
  try { window.localStorage.removeItem(key); } catch (e) { /* ignore */ }
}

export function guestId() {
  let id = storageGet(GUEST_KEY);
  if (!id) {
    id = (window.crypto && crypto.randomUUID)
      ? crypto.randomUUID()
      : "u-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 12);
    storageSet(GUEST_KEY, id);
  }
  return id;
}

export function guestChosen() {
  return storageGet(GUEST_CHOSEN_KEY) === "1";
}

export function markGuestChosen() {
  storageSet(GUEST_CHOSEN_KEY, "1");
}

export function session() {
  try {
    const raw = storageGet(SESSION_KEY);
    const parsed = raw ? JSON.parse(raw) : null;
    return parsed && parsed.token ? parsed : null;
  } catch (e) {
    return null;
  }
}

export function authHeaders() {
  const headers = { "X-CampusPilot-User": guestId() };
  const current = session();
  if (current) headers["Authorization"] = "Bearer " + current.token;
  return headers;
}

function setSession(value) {
  if (value) storageSet(SESSION_KEY, JSON.stringify(value));
  else storageRemove(SESSION_KEY);
  renderSlots();
  window.dispatchEvent(new CustomEvent("campuspilot-auth-change", { detail: value }));
}

// Called by the studio when an API call comes back 401 (expired session).
export function handleSessionExpired() {
  if (session()) setSession(null);
}

let overlay = null;
let mode = "login"; // "login" | "signup"

function ensureOverlay() {
  if (overlay) return overlay;
  overlay = document.createElement("div");
  overlay.className = "cp-auth-overlay is-hidden";
  overlay.innerHTML = `
    <div class="cp-auth-card" role="dialog" aria-modal="true" aria-labelledby="cp-auth-title">
      <div class="cp-auth-close-row">
        <div>
          <div class="cp-auth-kicker">CampusPilot account</div>
          <h2 class="cp-auth-title" id="cp-auth-title">Welcome to CampusPilot</h2>
        </div>
        <button type="button" class="cp-auth-close" data-auth-close aria-label="Close">&times;</button>
      </div>
      <p class="cp-auth-sub" id="cp-auth-sub"></p>
      <div class="cp-auth-tabs" role="tablist">
        <button type="button" class="cp-auth-tab" data-auth-tab="login">Log in</button>
        <button type="button" class="cp-auth-tab" data-auth-tab="signup">Sign up</button>
      </div>
      <form id="cp-auth-form" novalidate>
        <div class="cp-auth-error is-hidden" id="cp-auth-error" role="alert"></div>
        <div class="cp-auth-field">
          <label for="cp-auth-email">Email</label>
          <input id="cp-auth-email" type="email" autocomplete="email" placeholder="you@college.edu" required />
        </div>
        <div class="cp-auth-field">
          <label for="cp-auth-password">Password</label>
          <input id="cp-auth-password" type="password" autocomplete="current-password" placeholder="At least 8 characters" required />
        </div>
        <button type="submit" class="cp-auth-submit" id="cp-auth-submit">Log in</button>
      </form>
      <div class="cp-auth-divider">or</div>
      <button type="button" class="cp-auth-guest" id="cp-auth-guest">Continue as Guest</button>
      <p class="cp-auth-note">Guest mode needs no account and keeps its own plan on this browser.</p>
    </div>`;
  document.body.appendChild(overlay);

  overlay.addEventListener("click", (e) => {
    if (e.target === overlay) closeAuth();
  });
  overlay.querySelector("[data-auth-close]").addEventListener("click", closeAuth);
  overlay.querySelectorAll("[data-auth-tab]").forEach((tab) => {
    tab.addEventListener("click", () => setMode(tab.dataset.authTab));
  });
  overlay.querySelector("#cp-auth-guest").addEventListener("click", () => {
    // Remember the choice so the card does not auto-appear on later opens.
    markGuestChosen();
    guestId();
    closeAuth();
    // Already a guest unless logged in; if logged in, guest means log out.
    if (session()) logout();
    else window.dispatchEvent(new CustomEvent("campuspilot-guest-chosen"));
  });
  overlay.querySelector("#cp-auth-form").addEventListener("submit", submitAuth);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && overlay && !overlay.classList.contains("is-hidden")) closeAuth();
  });
  return overlay;
}

function setMode(next) {
  mode = next === "signup" ? "signup" : "login";
  const root = ensureOverlay();
  root.querySelectorAll("[data-auth-tab]").forEach((tab) => {
    tab.classList.toggle("is-active", tab.dataset.authTab === mode);
  });
  root.querySelector("#cp-auth-title").textContent =
    mode === "signup" ? "Create your account" : "Welcome to CampusPilot";
  root.querySelector("#cp-auth-sub").textContent =
    mode === "signup"
      ? "Your guest plan moves into your account, so it follows you to any device."
      : "Log in to pick up your plan on any device, or continue as guest with no account.";
  root.querySelector("#cp-auth-submit").textContent =
    mode === "signup" ? "Sign up" : "Log in";
  root.querySelector("#cp-auth-password").autocomplete =
    mode === "signup" ? "new-password" : "current-password";
  showError("");
}

function showError(message) {
  const el = ensureOverlay().querySelector("#cp-auth-error");
  el.textContent = message || "";
  el.classList.toggle("is-hidden", !message);
}

export function openAuth(nextMode) {
  const root = ensureOverlay();
  setMode(nextMode || "login");
  root.classList.remove("is-hidden");
  const email = root.querySelector("#cp-auth-email");
  if (email) email.focus();
}

export function closeAuth() {
  if (!overlay || overlay.classList.contains("is-hidden")) return;
  overlay.classList.add("is-hidden");
  // Dismissing the card without signing in (close button, backdrop, Escape,
  // or Continue as Guest) counts as choosing guest: do not auto-show again.
  if (!session()) markGuestChosen();
}

async function submitAuth(e) {
  e.preventDefault();
  const root = ensureOverlay();
  const email = root.querySelector("#cp-auth-email").value.trim();
  const password = root.querySelector("#cp-auth-password").value;
  const submit = root.querySelector("#cp-auth-submit");
  if (!email || !password) {
    showError("Enter your email and password.");
    return;
  }
  submit.disabled = true;
  submit.textContent = mode === "signup" ? "Creating account..." : "Logging in...";
  try {
    const res = await fetch(mode === "signup" ? "/api/auth/signup" : "/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, guest_user_id: guestId() }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showError(data.error || "Something went wrong. Please try again.");
      return;
    }
    root.querySelector("#cp-auth-password").value = "";
    setSession({ token: data.token, email: data.email });
    closeAuth();
  } catch (err) {
    showError("Could not reach the server. Check your connection and try again.");
  } finally {
    submit.disabled = false;
    submit.textContent = mode === "signup" ? "Sign up" : "Log in";
  }
}

export async function logout() {
  const current = session();
  // Signing out returns to guest mode; do not nag with the card next open.
  markGuestChosen();
  setSession(null);
  if (!current) return;
  try {
    await fetch("/api/auth/logout", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + current.token },
      body: "{}",
    });
  } catch (e) { /* session already cleared locally */ }
}

function renderSlots() {
  const current = session();
  document.querySelectorAll("[data-auth-slot]").forEach((slot) => {
    slot.innerHTML = "";
    slot.classList.add("cp-auth-slot");
    if (current) {
      const email = document.createElement("span");
      email.className = "cp-auth-email";
      email.textContent = current.email;
      email.title = current.email;
      const out = document.createElement("button");
      out.type = "button";
      out.className = "cp-auth-btn";
      out.textContent = "Log out";
      out.addEventListener("click", logout);
      slot.append(email, out);
    } else {
      const login = document.createElement("button");
      login.type = "button";
      login.className = "cp-auth-btn";
      login.textContent = "Log in";
      login.addEventListener("click", () => openAuth("login"));
      const signup = document.createElement("button");
      signup.type = "button";
      signup.className = "cp-auth-btn is-primary";
      signup.textContent = "Sign up";
      signup.addEventListener("click", () => openAuth("signup"));
      slot.append(login, signup);
    }
  });
}

export function initAuth() {
  guestId();
  renderSlots();
  const current = session();
  if (!current) {
    // First open in this browser: show the login card automatically.
    // Signed-in visitors and anyone who already chose guest skip it.
    if (!guestChosen()) openAuth("login");
    return;
  }
  // Validate a stored session once; clear it quietly if it expired.
  fetch("/api/auth/me", { headers: { Authorization: "Bearer " + current.token } })
    .then((res) => {
      if (res.status === 401) {
        handleSessionExpired();
        if (!guestChosen()) openAuth("login");
      }
    })
    .catch(() => { /* offline: keep session, API calls will surface errors */ });
}
