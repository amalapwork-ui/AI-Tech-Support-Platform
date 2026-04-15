import React, { createContext, useContext, useState, useEffect } from "react";
import api from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const stored = localStorage.getItem("user");
    const token = localStorage.getItem("access_token");
    if (stored && token) {
      // Optimistically set cached user so protected routes render immediately,
      // then verify with the server to pick up any role/active-status changes.
      setUser(JSON.parse(stored));
      api.get("/api/me/")
        .then(({ data }) => {
          localStorage.setItem("user", JSON.stringify(data));
          setUser(data);
        })
        .catch(() => {
          // Token expired or revoked — force re-login.
          localStorage.removeItem("access_token");
          localStorage.removeItem("refresh_token");
          localStorage.removeItem("user");
          setUser(null);
        })
        .finally(() => setLoading(false));
    } else {
      setLoading(false);
    }
  }, []);

  async function login(username, password) {
    const { data } = await api.post("/api/login/", { username, password });
    localStorage.setItem("access_token", data.access);
    localStorage.setItem("refresh_token", data.refresh);
    localStorage.setItem("user", JSON.stringify(data.user));
    setUser(data.user);
    return data.user;
  }

  async function register(username, email, password, name) {
    // Role is always server-enforced to "customer" for self-registration.
    // Do not send role in the payload — backend ignores it but omitting it
    // prevents confusion and documents the correct contract.
    const { data } = await api.post("/api/signup/", { username, email, password, name });
    localStorage.setItem("access_token", data.access);
    localStorage.setItem("refresh_token", data.refresh);
    localStorage.setItem("user", JSON.stringify(data.user));
    setUser(data.user);
    return data.user;
  }

  async function logout() {
    const refresh = localStorage.getItem("refresh_token");
    // Always clear local state immediately so the UI responds instantly.
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("user");
    setUser(null);
    // Then ask the server to blacklist the refresh token.
    // Fire-and-forget — failure here doesn't affect the client-side logout.
    if (refresh) {
      api.post("/api/logout/", { refresh }).catch(() => {});
    }
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
