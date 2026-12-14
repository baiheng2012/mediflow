// API wrapper: attaches the JWT, parses both error formats, logs out automatically on 401.
const KEY = "mediflow_auth";

export const getAuth = () => {
  try { return JSON.parse(sessionStorage.getItem(KEY)); } catch { return null; }
};
export const setAuth = (a) => sessionStorage.setItem(KEY, JSON.stringify(a));
export const clearAuth = () => sessionStorage.removeItem(KEY);

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

// App registers a callback here; it is called when a request returns 401 (token expired/invalid)
let onUnauthorized = () => {};
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn; };

/**
 * api("/api/appointments")
 * api("/api/triage/chat", { method: "POST", body: {...} })
 * api("/api/schedules", { params: { department: "内科", date: "2026-12-14" } })
 */
export async function api(path, { method = "GET", body, params } = {}) {
  const url = params ? `${path}?${new URLSearchParams(params)}` : path;
  const auth = getAuth();
  const headers = {};
  if (body) headers["Content-Type"] = "application/json";
  if (auth) headers.Authorization = `Bearer ${auth.token}`;

  let res;
  try {
    res = await fetch(url, { method, headers, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the gateway running?");
  }

  // 401 on login means "wrong password"; only treat other 401s as an expired session
  if (res.status === 401 && !path.startsWith("/api/auth/")) {
    clearAuth();
    onUnauthorized();
    throw new ApiError(401, "Session expired. Please sign in again.");
  }

  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }

  if (!res.ok) {
    // Java services return {code,message}; FastAPI returns {detail}
    const msg = (data && (data.message || data.detail)) || `Request failed (${res.status})`;
    throw new ApiError(res.status, typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return data;
}
