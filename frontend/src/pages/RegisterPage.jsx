import React, { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { validatePassword, normalizeEmail } from "../utils/validation";
import { Zap, Eye, EyeOff, Loader2, AlertCircle, CheckCircle2 } from "lucide-react";

function PasswordRequirements({ password }) {
  if (!password) return null;
  const checks = [
    { label: "At least 8 characters", ok: password.length >= 8 },
    { label: "One uppercase letter (A-Z)", ok: /[A-Z]/.test(password) },
    { label: "One lowercase letter (a-z)", ok: /[a-z]/.test(password) },
    { label: "One number (0-9)", ok: /\d/.test(password) },
    { label: "One special character", ok: /[!@#$%^&*()\-_=+\[\]{};':",.<>?/\\|`~]/.test(password) },
  ];
  return (
    <ul className="mt-2 space-y-0.5">
      {checks.map(({ label, ok }) => (
        <li key={label} className={`flex items-center gap-1.5 text-[11px] ${ok ? "text-emerald-400" : "text-zinc-500"}`}>
          <CheckCircle2 size={10} className={ok ? "text-emerald-400" : "text-zinc-600"} />
          {label}
        </li>
      ))}
    </ul>
  );
}

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ username: "", name: "", email: "", password: "", confirm: "" });
  const [showPw, setShowPw] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");

    // Client-side password complexity check (mirrors backend)
    const pwErrors = validatePassword(form.password);
    if (pwErrors.length > 0) {
      setError("Password must meet all requirements below.");
      return;
    }

    if (form.password !== form.confirm) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);
    try {
      await register(form.username, normalizeEmail(form.email), form.password, form.name);
      navigate("/dashboard");
    } catch (err) {
      const detail = err?.response?.data;
      if (typeof detail === "object") {
        // Collect all field errors into one readable string
        const messages = Object.entries(detail)
          .flatMap(([field, msgs]) => {
            const prefix = field === "non_field_errors" ? "" : `${field}: `;
            return (Array.isArray(msgs) ? msgs : [msgs]).map((m) => `${prefix}${m}`);
          })
          .join("  •  ");
        setError(messages);
      } else {
        setError("Registration failed. Please try again.");
      }
    } finally {
      setLoading(false);
    }
  }

  const inputCls =
    "w-full px-4 py-3 bg-white/5 border border-white/10 rounded-lg text-white placeholder-zinc-600 text-sm outline-none focus:border-blue-500/50 transition-colors";

  return (
    <div className="min-h-screen bg-[#07070d] flex items-center justify-center px-4 py-12" style={{ fontFamily: "Outfit, sans-serif" }}>
      <div className="w-full max-w-md">
        <div className="flex items-center justify-center gap-2.5 mb-10">
          <div className="w-9 h-9 rounded-xl bg-blue-600 flex items-center justify-center">
            <Zap size={18} className="text-white" strokeWidth={2.5} />
          </div>
          <span className="font-bold text-xl text-white">SupportAI</span>
        </div>

        <div className="bg-white/3 border border-white/10 rounded-2xl p-8">
          <h1 className="text-2xl font-bold text-white mb-1">Create account</h1>
          <p className="text-zinc-400 text-sm mb-8">Sign up to start using SupportAI</p>

          {error && (
            <div className="flex items-start gap-2 p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-red-400 text-sm mb-6">
              <AlertCircle size={15} className="mt-0.5 flex-shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-5">
            <div>
              <label className="block text-xs font-medium text-zinc-400 mb-2">Username</label>
              <input
                type="text"
                value={form.username}
                onChange={set("username")}
                required
                placeholder="your_username"
                className={inputCls}
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-zinc-400 mb-2">Full Name</label>
              <input
                type="text"
                value={form.name}
                onChange={set("name")}
                required
                placeholder="Jane Smith"
                className={inputCls}
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-zinc-400 mb-2">Email</label>
              <input
                type="email"
                value={form.email}
                onChange={set("email")}
                required
                placeholder="you@example.com"
                className={inputCls}
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-zinc-400 mb-2">Password</label>
              <div className="relative">
                <input
                  type={showPw ? "text" : "password"}
                  value={form.password}
                  onChange={set("password")}
                  required
                  placeholder="Min. 8 characters"
                  className={`${inputCls} pr-11`}
                />
                <button
                  type="button"
                  onClick={() => setShowPw((v) => !v)}
                  aria-label={showPw ? "Hide password" : "Show password"}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-zinc-500 hover:text-zinc-300 transition-colors"
                >
                  {showPw ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
              <PasswordRequirements password={form.password} />
            </div>

            <div>
              <label className="block text-xs font-medium text-zinc-400 mb-2">Confirm Password</label>
              <div className="relative">
                <input
                  type={showConfirm ? "text" : "password"}
                  value={form.confirm}
                  onChange={set("confirm")}
                  required
                  placeholder="Repeat password"
                  className={`${inputCls} pr-11`}
                />
                <button
                  type="button"
                  onClick={() => setShowConfirm((v) => !v)}
                  aria-label={showConfirm ? "Hide confirm password" : "Show confirm password"}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-zinc-500 hover:text-zinc-300 transition-colors"
                >
                  {showConfirm ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
              {form.confirm && form.password !== form.confirm && (
                <p className="text-[11px] text-red-400 mt-1.5 flex items-center gap-1">
                  <AlertCircle size={10} />
                  Passwords do not match.
                </p>
              )}
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full flex items-center justify-center gap-2 py-3 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 disabled:cursor-not-allowed text-white font-semibold rounded-lg transition-colors text-sm"
            >
              {loading && <Loader2 size={16} className="animate-spin" />}
              {loading ? "Creating account…" : "Create Account"}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-zinc-500">
            Already have an account?{" "}
            <Link to="/login" className="text-blue-400 hover:text-blue-300 font-medium transition-colors">
              Sign in
            </Link>
          </p>
        </div>

        <p className="mt-6 text-center">
          <Link to="/" className="text-zinc-600 hover:text-zinc-400 text-sm transition-colors">
            ← Back to home
          </Link>
        </p>
      </div>
    </div>
  );
}
