// Small fetch wrapper: attaches the access token, refreshes it once on expiry,
// and throws errors that carry the server's field-level messages.
const BASE = import.meta.env.VITE_API_URL || "";
const KEY = "rental.tokens";

export const tokens = {
  get: () => JSON.parse(localStorage.getItem(KEY) || "null"),
  set: (t) => localStorage.setItem(KEY, JSON.stringify(t)),
  clear: () => localStorage.removeItem(KEY),
};

export class ApiError extends Error {
  constructor(status, code, message, fields) {
    super(message);
    this.status = status;
    this.code = code;
    this.fields = fields || {};
  }
}

let onSessionEnd = () => {};
export const setSessionEndHandler = (fn) => (onSessionEnd = fn);

async function raw(path, { method = "GET", body, token } = {}) {
  let res;
  try {
    res = await fetch(BASE + path, {
      method,
      headers: {
        ...(body ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "network", "Cannot reach the server. Check your connection and try again.");
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const e = data.error || {};
    throw new ApiError(res.status, e.code || "error", e.message || "Something went wrong.", e.fields);
  }
  return data;
}

let refreshing = null;
async function refreshAccess() {
  const t = tokens.get();
  if (!t?.refresh_token) throw new ApiError(401, "unauthorized", "Please sign in again.");
  refreshing ??= raw("/api/auth/refresh", { method: "POST", token: t.refresh_token })
    .then((d) => { tokens.set({ ...t, access_token: d.access_token }); return d.access_token; })
    .finally(() => { refreshing = null; });
  return refreshing;
}

export async function api(path, opts = {}) {
  const t = tokens.get();
  try {
    return await raw(path, { ...opts, token: t?.access_token });
  } catch (e) {
    if (e.status === 401 && t?.refresh_token && !path.startsWith("/api/auth/")) {
      try {
        const access = await refreshAccess();
        return await raw(path, { ...opts, token: access });
      } catch {
        tokens.clear();
        onSessionEnd();
        throw new ApiError(401, "unauthorized", "Your session has ended. Please sign in again.");
      }
    }
    throw e;
  }
}

export const get = (p) => api(p);
export const post = (p, body) => api(p, { method: "POST", body: body ?? {} });
export const patch = (p, body) => api(p, { method: "PATCH", body });
