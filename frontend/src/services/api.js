import axios from "axios";

const BASE_URL = import.meta.env.VITE_BACKEND_URL || "";

const api = axios.create({
  baseURL: BASE_URL,
  headers: { "Content-Type": "application/json" },
  timeout: 35000, // 35 s — slightly over backend Groq timeout (30 s) so backend error reaches frontend
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// ── Silent token refresh ───────────────────────────────────────────────────────
// When a 401 is received the interceptor tries to exchange the refresh token
// for a new access token instead of immediately logging the user out.
// Only after a refresh failure (or when no refresh token exists) does it clear
// storage and redirect to /login.
//
// Concurrent requests that all return 401 while a refresh is in-flight are
// queued and replayed with the new token once it arrives.

let _isRefreshing = false;
let _refreshQueue = []; // [{ resolve, reject }]

function _drainQueue(accessToken, error) {
  _refreshQueue.forEach(({ resolve, reject }) =>
    error ? reject(error) : resolve(accessToken)
  );
  _refreshQueue = [];
}

function _forceLogout() {
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
  localStorage.removeItem("user");
  window.location.href = "/login";
}

api.interceptors.response.use(
  (res) => res,
  async (err) => {
    const original = err.config;
    const url = original?.url ?? "";

    // Never attempt refresh on login or refresh calls — avoids infinite loops.
    const isAuthCall = url.includes("/api/login/") || url.includes("/api/token/refresh/");

    if (err.response?.status !== 401 || isAuthCall) {
      return Promise.reject(err);
    }

    // If we already retried this request once, the new token is also rejected.
    // Force logout instead of looping indefinitely.
    if (original._retry) {
      _forceLogout();
      return Promise.reject(err);
    }
    original._retry = true;

    // Another refresh is already running — queue this request.
    if (_isRefreshing) {
      return new Promise((resolve, reject) => {
        _refreshQueue.push({ resolve, reject });
      }).then((newToken) => {
        original.headers.Authorization = `Bearer ${newToken}`;
        return api(original);
      });
    }

    const refreshToken = localStorage.getItem("refresh_token");
    if (!refreshToken) {
      _forceLogout();
      return Promise.reject(err);
    }

    _isRefreshing = true;
    try {
      // Use a plain axios call — not the `api` instance — to avoid triggering
      // this interceptor again on the refresh request itself.
      const { data } = await axios.post(`${BASE_URL}/api/token/refresh/`, {
        refresh: refreshToken,
      });

      localStorage.setItem("access_token", data.access);
      // ROTATE_REFRESH_TOKENS=True means a fresh refresh token is returned too.
      if (data.refresh) localStorage.setItem("refresh_token", data.refresh);

      _drainQueue(data.access, null);
      original.headers.Authorization = `Bearer ${data.access}`;
      return api(original); // replay original request with new token
    } catch (refreshErr) {
      _drainQueue(null, refreshErr);
      _forceLogout();
      return Promise.reject(refreshErr);
    } finally {
      _isRefreshing = false;
    }
  }
);

export const authAPI = {
  login: (username, password) => api.post("/api/login/", { username, password }),
  register: (username, email, password, name) => api.post("/api/signup/", { username, email, password, name }),
  me: () => api.get("/api/me/"),
  logout: (refresh) => api.post("/api/logout/", { refresh }),
};

export const chatAPI = {
  query: (query) => api.post("/api/chat/", { query }),
};

export const ticketsAPI = {
  list: (params) => api.get("/api/tickets/", { params }),
  get: (id) => api.get(`/api/tickets/${id}/`),
  create: (data) => api.post("/api/tickets/", data),
  update: (id, data) => api.patch(`/api/tickets/${id}/`, data),
  addMessage: (id, content) => api.post(`/api/tickets/${id}/messages/`, { content }),
};

export const aiAPI = {
  classify: (title, description) => api.post("/api/ai/classify/", { title, description }),
  suggest: (ticket_id) => api.post("/api/ai/suggest/", { ticket_id }),
  search: (query) => api.post("/api/ai/search/", { query }),
};

export const kbAPI = {
  list: () => api.get("/api/kb/"),
  upload: (formData) => api.post("/api/kb/upload/", formData, { headers: { "Content-Type": "multipart/form-data" } }),
  delete: (id) => api.delete(`/api/kb/${id}/`),
  stats: () => api.get("/api/kb/stats/"),
};

export const usersAPI = {
  agents: () => api.get("/api/agents/"),
};

export const adminAPI = {
  users: () => api.get("/api/admin/users/"),
  updateUser: (id, data) => api.patch(`/api/admin/users/${id}/`, data),
  analytics: () => api.get("/api/admin/analytics/"),
  // Agent management
  createAgent: (data) => api.post("/api/admin/create-agent/", data),
  agents: () => api.get("/api/admin/agents/"),
  updateAgent: (id, data) => api.patch(`/api/admin/agents/${id}/`, data),
};

export default api;
