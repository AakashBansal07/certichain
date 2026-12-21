// One small wrapper around fetch: timeouts, JSON parsing, and readable errors.
const BASE = "/api/v1";

export class ApiError extends Error {
  constructor(code, message, status = 0) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function request(path, { method = "GET", body, token, json, timeout = 30000 } = {}) {
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  let payload = body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(json);
  }
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeout);
  let res;
  try {
    res = await fetch(BASE + path, { method, headers, body: payload, signal: ctl.signal });
  } catch (err) {
    if (err.name === "AbortError") {
      throw new ApiError("TIMEOUT", "The server took too long to answer. Try again in a moment.");
    }
    throw new ApiError("NETWORK", "Can't reach the CertiChain server. Check that it is running.");
  } finally {
    clearTimeout(timer);
  }
  let data = null;
  try { data = await res.json(); } catch { /* non-JSON body */ }
  if (!res.ok || !data || data.status === "error") {
    throw new ApiError(data?.code || "SERVER_ERROR", data?.message || "Something went wrong.", res.status);
  }
  return data;
}

const fileForm = (file, extra = {}) => {
  const fd = new FormData();
  fd.append("file", file);
  for (const [k, v] of Object.entries(extra)) fd.append(k, v);
  return fd;
};

export const api = {
  health: () => request("/health", { timeout: 8000 }),
  verifyFile: (file) => request("/verify", { method: "POST", body: fileForm(file) }),
  verifyHash: (hash) => request(`/verify/${hash}`),
  login: (email, password) => request("/auth/login", { method: "POST", json: { email, password } }),
  me: (token) => request("/auth/me", { token }),
  issue: (token, file, fields) =>
    request("/issue", { method: "POST", token, body: fileForm(file, fields), timeout: 150000 }),
  certificates: (token) => request("/certificates", { token }),
  revoke: (token, hash) => request(`/certificates/${hash}/revoke`, { method: "POST", token, timeout: 150000 }),
};
