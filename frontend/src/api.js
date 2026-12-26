// Lightweight native fetch client with JWT Bearer auth, automatic token refresh,
// and clear human-readable errors (zero axios bundle overhead!).
const BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
const ACCESS_KEY = "resolveiq_access";
const REFRESH_KEY = "resolveiq_refresh";

export const getAccessToken = () => {
  try {
    return localStorage.getItem(ACCESS_KEY);
  } catch {
    return null;
  }
};

export const getRefreshToken = () => {
  try {
    return localStorage.getItem(REFRESH_KEY);
  } catch {
    return null;
  }
};

export const setTokens = (access, refresh) => {
  try {
    if (access) localStorage.setItem(ACCESS_KEY, access);
    else localStorage.removeItem(ACCESS_KEY);
    if (refresh !== undefined) {
      if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
      else localStorage.removeItem(REFRESH_KEY);
    }
  } catch {
    /* ignore storage errors */
  }
};

export const clearTokens = () => setTokens(null, null);

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

let onUnauthorized = () => {};
export const setUnauthorizedHandler = (fn) => {
  onUnauthorized = fn;
};

let refreshPromise = null;
async function tryRefresh() {
  const refresh = getRefreshToken();
  if (!refresh) return false;
  if (!refreshPromise) {
    refreshPromise = fetch(`${BASE}/api/auth/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh }),
    })
      .then(async (res) => {
        if (!res.ok) return false;
        const data = await res.json();
        if (data?.access) {
          setTokens(data.access, undefined);
          return true;
        }
        return false;
      })
      .catch(() => false)
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

async function request(method, path, body, retry = true) {
  const headers = { "Content-Type": "application/json" };
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(`${BASE}/api${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("Cannot reach the backend server. Is Django running on port 8000?", 0);
  }

  if (response.status === 401 && token && retry && !path.startsWith("/auth/")) {
    const refreshed = await tryRefresh();
    if (refreshed) return request(method, path, body, false);
    clearTokens();
    onUnauthorized();
  }

  if (response.status === 204) return null;

  let data = null;
  try {
    data = await response.json();
  } catch {
    /* non-JSON response */
  }

  if (!response.ok) {
    const message =
      response.status === 429
        ? "Too many requests right now. Please wait a few seconds."
        : data?.detail ||
          (data && typeof data === "object" ? Object.values(data).flat().join(" ") : null) ||
          `Request failed (${response.status}).`;
    throw new ApiError(message, response.status);
  }
  return data;
}

export const api = {
  // Auth
  login: (username, password) => request("POST", "/auth/login/", { username, password }),
  register: (payload) => request("POST", "/auth/register/", payload),
  logout: () => request("POST", "/auth/logout/", { refresh: getRefreshToken() }),
  me: () => request("GET", "/auth/me/"),

  // Overview
  dashboard: () => request("GET", "/dashboard/"),
  adminStats: () => request("GET", "/admin/stats/"),

  // Store
  orders: (status = "") => request("GET", `/orders/${status ? `?status=${encodeURIComponent(status)}` : ""}`),

  // Chat conversations
  conversations: () => request("GET", "/conversations/"),
  createConversation: () => request("POST", "/conversations/", {}),
  conversation: (id) => request("GET", `/conversations/${id}/`),
  deleteConversation: (id) => request("DELETE", `/conversations/${id}/`),
  sendMessage: (id, content) => request("POST", `/conversations/${id}/messages/`, { content }),

  // Tickets
  tickets: (params = {}) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString();
    return request("GET", `/tickets/${qs ? `?${qs}` : ""}`);
  },
  createTicket: (payload) => request("POST", "/tickets/", payload),
  classifyTicket: (id) => request("POST", `/tickets/${id}/classify/`),
  askTicketAI: (id, question) => request("POST", `/tickets/${id}/ask-ai/`, { question }),
  ticketMessages: (id) => request("GET", `/tickets/${id}/messages/`),
  resolveTicket: (id, note) => request("POST", `/tickets/${id}/resolve/`, { note }),

  // Refunds
  myRefunds: () => request("GET", "/refunds/"),
  adminRefunds: (status = "") =>
    request("GET", `/admin/refunds/${status ? `?status=${encodeURIComponent(status)}` : ""}`),
  decideRefund: (id, decision, note) => request("POST", `/admin/refunds/${id}/decision/`, { decision, note }),

  // Escalation Approvals
  approvals: (status = "") =>
    request("GET", `/approvals/${status ? `?status=${encodeURIComponent(status)}` : ""}`),
  decideApproval: (id, decision, note = "") =>
    request("POST", `/approvals/${id}/decision/`, { decision, note }),

  // Knowledge Base
  documents: (q = "") => request("GET", `/documents/${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  createDocument: (payload) => request("POST", "/documents/", payload),
  updateDocument: (id, payload) => request("PUT", `/documents/${id}/`, payload),
  deleteDocument: (id) => request("DELETE", `/documents/${id}/`),
  reindexKB: () => request("POST", "/documents/reindex/"),
  searchKB: (q) => request("GET", `/documents/search/?q=${encodeURIComponent(q)}`),

  // Observability
  agentLogs: (kind = "") => request("GET", `/agent-logs/${kind ? `?kind=${encodeURIComponent(kind)}` : ""}`),
  adminConversations: () => request("GET", "/admin/conversations/"),
  adminConversation: (id) => request("GET", `/admin/conversations/${id}/`),
};

export const money = (value) =>
  `₹${Number(value || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const when = (iso) =>
  iso
    ? new Date(iso).toLocaleString("en-IN", {
        day: "numeric",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "";

export const shortDate = (iso) =>
  iso ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "";
