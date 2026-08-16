// ---------------------------------------------------------------------------
// SpotterAI / GymMatch AI - shared frontend helpers
// ---------------------------------------------------------------------------

// Change this to your deployed backend URL when you deploy (Step 7).
const API_BASE_URL = "http://localhost:8000";

function getToken() {
  return localStorage.getItem("gymmatch_token");
}

function getUserName() {
  return localStorage.getItem("gymmatch_name") || "";
}

function saveSession(token, name) {
  localStorage.setItem("gymmatch_token", token);
  localStorage.setItem("gymmatch_name", name || "");
}

function clearSession() {
  localStorage.removeItem("gymmatch_token");
  localStorage.removeItem("gymmatch_name");
}

function requireAuth() {
  if (!getToken()) {
    window.location.href = "login.html";
  }
}

// Wrapper around fetch() that adds the Authorization header and does basic
// error handling. Throws on non-2xx responses so callers can catch().
async function apiFetch(path, options = {}) {
  const headers = Object.assign(
    { "Content-Type": "application/json" },
    options.headers || {}
  );
  const token = getToken();
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  let data = null;
  try {
    data = await res.json();
  } catch (e) {
    // no JSON body
  }

  if (!res.ok) {
    const message = (data && data.detail) || `Request failed (${res.status})`;
    throw new Error(message);
  }

  return data;
}
