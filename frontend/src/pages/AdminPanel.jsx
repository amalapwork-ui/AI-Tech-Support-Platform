import React, { useEffect, useState } from "react";
import { adminAPI } from "../services/api";
import { useAuth } from "../hooks/useAuth";
import { validatePassword, normalizeEmail } from "../utils/validation";
import Sidebar from "../components/Sidebar";
import {
  Loader2, Users, Ticket, BarChart3, TrendingUp,
  UserPlus, ShieldCheck, Activity, Eye, EyeOff,
} from "lucide-react";
import { BarChart, Bar, PieChart, Pie, Cell, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { toast } from "sonner";

const CHART_COLORS = ["#3b82f6", "#f59e0b", "#8b5cf6", "#10b981", "#ef4444"];

const EMPTY_AGENT_FORM = { username: "", email: "", name: "", password: "" };

export default function AdminPanel() {
  const { user: currentUser } = useAuth();
  const [analytics, setAnalytics] = useState(null);
  const [users, setUsers] = useState([]);
  const [agents, setAgents] = useState([]);
  const [tab, setTab] = useState("overview");
  const [loading, setLoading] = useState(true);

  // Create-agent form state
  const [agentForm, setAgentForm] = useState(EMPTY_AGENT_FORM);
  const [formErrors, setFormErrors] = useState({});
  const [formSubmitting, setFormSubmitting] = useState(false);
  const [showAgentPw, setShowAgentPw] = useState(false);

  useEffect(() => {
    Promise.all([adminAPI.analytics(), adminAPI.users(), adminAPI.agents()])
      .then(([a, u, ag]) => {
        setAnalytics(a.data);
        setUsers(u.data);
        setAgents(ag.data);
      })
      .catch(() => toast.error("Failed to load admin data."))
      .finally(() => setLoading(false));
  }, []);

  // ── User activate/deactivate ──────────────────────────────────────────────
  async function toggleActive(user) {
    try {
      const { data } = await adminAPI.updateUser(user.id, { is_active: !user.is_active });
      setUsers((us) => us.map((u) => (u.id === user.id ? data : u)));
      toast.success(`User ${data.is_active ? "activated" : "deactivated"}.`);
    } catch {
      toast.error("Failed to update user.");
    }
  }

  // ── Agent activate/deactivate ─────────────────────────────────────────────
  async function toggleAgentActive(agent) {
    try {
      const { data } = await adminAPI.updateAgent(agent.id, { is_active: !agent.is_active });
      setAgents((ag) => ag.map((a) => (a.id === agent.id ? data : a)));
      toast.success(`Agent ${data.is_active ? "activated" : "deactivated"}.`);
    } catch {
      toast.error("Failed to update agent.");
    }
  }

  // ── Create agent ──────────────────────────────────────────────────────────
  async function handleCreateAgent(e) {
    e.preventDefault();
    setFormErrors({});

    // Client-side password complexity check (mirrors backend)
    const pwErrors = validatePassword(agentForm.password);
    if (pwErrors.length > 0) {
      setFormErrors({ password: pwErrors });
      return;
    }

    setFormSubmitting(true);
    try {
      const payload = { ...agentForm, email: normalizeEmail(agentForm.email) };
      const { data } = await adminAPI.createAgent(payload);
      // Add to agents list with unresolved_count = 0
      setAgents((ag) => [...ag, { ...data, unresolved_count: 0 }]);
      setAgentForm(EMPTY_AGENT_FORM);
      setShowAgentPw(false);
      toast.success(`Agent "${data.name || data.email}" created successfully.`);
    } catch (err) {
      const serverErrors = err.response?.data;
      if (serverErrors && typeof serverErrors === "object") {
        setFormErrors(serverErrors);
      } else {
        toast.error("Failed to create agent.");
      }
    } finally {
      setFormSubmitting(false);
    }
  }

  function fieldError(field) {
    const e = formErrors[field];
    if (!e) return null;
    return (
      <p className="text-xs text-red-400 mt-1">
        {Array.isArray(e) ? e[0] : e}
      </p>
    );
  }

  if (loading) return (
    <div className="flex h-screen overflow-hidden bg-[#07070d]">
      <Sidebar />
      <main className="flex-1 flex items-center justify-center">
        <Loader2 size={28} className="animate-spin text-zinc-600" />
      </main>
    </div>
  );

  const TABS = [
    { id: "overview", label: "Overview", icon: BarChart3 },
    { id: "agents",   label: "Agents",   icon: ShieldCheck },
    { id: "users",    label: "Users",    icon: Users },
  ];

  return (
    <div className="flex h-screen overflow-hidden bg-[#07070d]" style={{ fontFamily: "Outfit, sans-serif" }}>
      <Sidebar />
      <main className="flex-1 p-4 pt-16 md:p-8 overflow-auto">
        <div className="max-w-6xl mx-auto">
          <h1 className="text-2xl font-bold text-white mb-2">Admin Panel</h1>
          <p className="text-zinc-500 text-sm mb-8">Platform analytics, agent management, and user control</p>

          {/* Tabs */}
          <div className="flex gap-1 p-1 bg-white/5 rounded-xl w-fit mb-8">
            {TABS.map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                onClick={() => setTab(id)}
                className={`flex items-center gap-2 px-5 py-2 rounded-lg text-sm font-medium transition-colors ${
                  tab === id ? "bg-blue-600 text-white" : "text-zinc-400 hover:text-white"
                }`}
              >
                <Icon size={15} />
                {label}
              </button>
            ))}
          </div>

          {/* ── OVERVIEW TAB ───────────────────────────────────────────────── */}
          {tab === "overview" && analytics && (
            <div className="space-y-6">
              {/* KPI cards */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                {[
                  { label: "Total Tickets",  value: analytics.total_tickets,    icon: Ticket,    color: "text-white" },
                  { label: "Open Tickets",   value: analytics.open_tickets,     icon: TrendingUp, color: "text-blue-400" },
                  { label: "Resolved",       value: analytics.resolved_tickets, icon: BarChart3,  color: "text-emerald-400" },
                  { label: "Critical",       value: analytics.critical_tickets, icon: BarChart3,  color: "text-red-400" },
                ].map(({ label, value, icon: Icon, color }) => (
                  <div key={label} className="bg-white/3 border border-white/10 rounded-xl p-5">
                    <div className="flex items-center justify-between mb-3">
                      <span className="text-zinc-500 text-xs">{label}</span>
                      <Icon size={16} className={color} />
                    </div>
                    <div className={`text-3xl font-bold ${color}`}>{value}</div>
                  </div>
                ))}
              </div>

              {/* Charts */}
              <div className="grid md:grid-cols-2 gap-6">
                <div className="bg-white/3 border border-white/10 rounded-2xl p-5">
                  <h3 className="text-sm font-semibold text-white mb-5">Tickets by Status</h3>
                  <ResponsiveContainer width="100%" height={200}>
                    <BarChart data={analytics.by_status}>
                      <XAxis dataKey="status" tick={{ fill: "#71717a", fontSize: 11 }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fill: "#71717a", fontSize: 11 }} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={{ background: "#111", border: "1px solid #27272a", borderRadius: 8, fontSize: 12 }} cursor={{ fill: "rgba(255,255,255,0.03)" }} />
                      <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                        {analytics.by_status.map((_, i) => <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>

                <div className="bg-white/3 border border-white/10 rounded-2xl p-5">
                  <h3 className="text-sm font-semibold text-white mb-5">Tickets by Priority</h3>
                  <ResponsiveContainer width="100%" height={200}>
                    <PieChart>
                      <Pie
                        data={analytics.by_priority} dataKey="count" nameKey="priority"
                        cx="50%" cy="50%" outerRadius={80}
                        label={({ priority, percent }) => `${priority} ${(percent * 100).toFixed(0)}%`}
                        labelLine={false}
                      >
                        {analytics.by_priority.map((_, i) => <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />)}
                      </Pie>
                      <Tooltip contentStyle={{ background: "#111", border: "1px solid #27272a", borderRadius: 8, fontSize: 12 }} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Agent performance */}
              {analytics.agent_stats?.length > 0 && (
                <div className="bg-white/3 border border-white/10 rounded-2xl overflow-hidden">
                  <div className="px-5 py-4 border-b border-white/5">
                    <h3 className="text-sm font-semibold text-white">Agent Performance</h3>
                  </div>
                  <div className="divide-y divide-white/5">
                    {analytics.agent_stats.map((a) => (
                      <div key={a.id} className="px-5 py-3.5 flex items-center justify-between">
                        <div>
                          <div className="text-sm text-white font-medium">{a.name}</div>
                          <div className="text-xs text-zinc-600">{a.email}</div>
                        </div>
                        <div className="flex items-center gap-6 text-xs text-zinc-400">
                          <span>{a.total_assigned} assigned</span>
                          <span className="text-emerald-400">{a.resolved} resolved</span>
                          <span className="font-semibold text-white">{a.resolution_rate}%</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* ── AGENTS TAB ─────────────────────────────────────────────────── */}
          {tab === "agents" && (
            <div className="space-y-6">
              {/* Create Agent form */}
              <div className="bg-white/3 border border-white/10 rounded-2xl p-6">
                <div className="flex items-center gap-2 mb-6">
                  <UserPlus size={18} className="text-blue-400" />
                  <h3 className="text-sm font-semibold text-white">Create New Agent</h3>
                </div>
                <form onSubmit={handleCreateAgent} className="grid md:grid-cols-2 gap-4">
                  {/* Name */}
                  <div>
                    <label className="block text-xs text-zinc-400 mb-1.5">Full Name</label>
                    <input
                      type="text"
                      value={agentForm.name}
                      onChange={(e) => setAgentForm((f) => ({ ...f, name: e.target.value }))}
                      placeholder="Jane Smith"
                      className="w-full px-3 py-2.5 bg-white/5 border border-white/10 rounded-lg text-sm text-white placeholder-zinc-600 outline-none focus:border-blue-500/50 transition-colors"
                    />
                    {fieldError("name")}
                  </div>

                  {/* Username */}
                  <div>
                    <label className="block text-xs text-zinc-400 mb-1.5">Username <span className="text-red-400">*</span></label>
                    <input
                      type="text"
                      value={agentForm.username}
                      onChange={(e) => setAgentForm((f) => ({ ...f, username: e.target.value }))}
                      placeholder="janesmith"
                      required
                      className="w-full px-3 py-2.5 bg-white/5 border border-white/10 rounded-lg text-sm text-white placeholder-zinc-600 outline-none focus:border-blue-500/50 transition-colors"
                    />
                    {fieldError("username")}
                  </div>

                  {/* Email */}
                  <div>
                    <label className="block text-xs text-zinc-400 mb-1.5">Email <span className="text-red-400">*</span></label>
                    <input
                      type="email"
                      value={agentForm.email}
                      onChange={(e) => setAgentForm((f) => ({ ...f, email: e.target.value }))}
                      placeholder="jane@company.com"
                      required
                      className="w-full px-3 py-2.5 bg-white/5 border border-white/10 rounded-lg text-sm text-white placeholder-zinc-600 outline-none focus:border-blue-500/50 transition-colors"
                    />
                    {fieldError("email")}
                  </div>

                  {/* Password */}
                  <div>
                    <label className="block text-xs text-zinc-400 mb-1.5">Password <span className="text-red-400">*</span></label>
                    <div className="relative">
                      <input
                        type={showAgentPw ? "text" : "password"}
                        value={agentForm.password}
                        onChange={(e) => setAgentForm((f) => ({ ...f, password: e.target.value }))}
                        placeholder="Min. 8 characters"
                        required
                        minLength={8}
                        className="w-full px-3 py-2.5 pr-10 bg-white/5 border border-white/10 rounded-lg text-sm text-white placeholder-zinc-600 outline-none focus:border-blue-500/50 transition-colors"
                      />
                      <button
                        type="button"
                        onClick={() => setShowAgentPw((v) => !v)}
                        aria-label={showAgentPw ? "Hide password" : "Show password"}
                        className="absolute right-3 top-1/2 -translate-y-1/2 text-zinc-500 hover:text-zinc-300 transition-colors"
                      >
                        {showAgentPw ? <EyeOff size={14} /> : <Eye size={14} />}
                      </button>
                    </div>
                    {fieldError("password")}
                  </div>

                  {/* Non-field errors */}
                  {formErrors.non_field_errors && (
                    <div className="md:col-span-2 text-xs text-red-400">
                      {formErrors.non_field_errors[0]}
                    </div>
                  )}

                  <div className="md:col-span-2 flex justify-end">
                    <button
                      type="submit"
                      disabled={formSubmitting}
                      className="flex items-center gap-2 px-6 py-2.5 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 disabled:cursor-not-allowed text-white text-sm font-semibold rounded-lg transition-colors"
                    >
                      {formSubmitting ? <Loader2 size={14} className="animate-spin" /> : <UserPlus size={14} />}
                      Create Agent
                    </button>
                  </div>
                </form>
              </div>

              {/* Agent list */}
              <div className="bg-white/3 border border-white/10 rounded-2xl overflow-hidden">
                <div className="px-5 py-4 border-b border-white/5 flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-white">Agent Roster</h3>
                  <span className="text-xs text-zinc-500">{agents.length} agents</span>
                </div>

                {agents.length === 0 ? (
                  <div className="px-5 py-10 text-center text-zinc-600 text-sm">
                    No agents yet. Create the first one above.
                  </div>
                ) : (
                  <div className="divide-y divide-white/5">
                    {agents.map((a) => (
                      <div key={a.id} className="px-5 py-3.5 flex items-center justify-between">
                        <div className="flex items-center gap-3">
                          <div className="w-8 h-8 rounded-full bg-amber-400/10 border border-amber-400/20 flex items-center justify-center text-xs font-medium text-amber-400">
                            {a.name?.[0]?.toUpperCase() || a.email?.[0]?.toUpperCase() || "?"}
                          </div>
                          <div>
                            <div className="text-sm text-white font-medium">{a.name || "—"}</div>
                            <div className="text-xs text-zinc-600">{a.email}</div>
                          </div>
                        </div>

                        <div className="flex items-center gap-4">
                          {/* Ticket load indicator */}
                          <div className="flex items-center gap-1.5 text-xs text-zinc-500">
                            <Activity size={12} />
                            <span>
                              {a.unresolved_count ?? "—"} open
                            </span>
                          </div>

                          {/* Active status badge */}
                          <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${
                            a.is_active ? "text-emerald-400 bg-emerald-400/10" : "text-zinc-500 bg-white/5"
                          }`}>
                            {a.is_active ? "Active" : "Inactive"}
                          </span>

                          {/* Toggle button */}
                          <button
                            onClick={() => toggleAgentActive(a)}
                            className={`text-xs px-3 py-1 rounded-lg border font-medium transition-colors ${
                              a.is_active
                                ? "border-red-500/20 text-red-400 hover:bg-red-500/10"
                                : "border-emerald-500/20 text-emerald-400 hover:bg-emerald-500/10"
                            }`}
                          >
                            {a.is_active ? "Deactivate" : "Activate"}
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* ── USERS TAB ──────────────────────────────────────────────────── */}
          {tab === "users" && (
            <div className="bg-white/3 border border-white/10 rounded-2xl overflow-hidden">
              <div className="px-5 py-4 border-b border-white/5 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">All Users</h3>
                <span className="text-xs text-zinc-500">{users.length} total</span>
              </div>
              <div className="divide-y divide-white/5">
                {users.map((u) => (
                  <div key={u.id} className="px-5 py-3.5 flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 rounded-full bg-white/5 flex items-center justify-center text-xs font-medium text-white">
                        {u.name?.[0]?.toUpperCase() || "?"}
                      </div>
                      <div>
                        <div className="text-sm text-white font-medium">{u.name || "—"}</div>
                        <div className="text-xs text-zinc-600">{u.email}</div>
                      </div>
                    </div>
                    <div className="flex items-center gap-4">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-medium capitalize ${
                        u.role === "admin" ? "text-purple-400 bg-purple-400/10"
                          : u.role === "agent" ? "text-amber-400 bg-amber-400/10"
                          : "text-blue-400 bg-blue-400/10"
                      }`}>
                        {u.role}
                      </span>
                      <button
                        onClick={() => toggleActive(u)}
                        disabled={u.id === currentUser?.id}
                        title={u.id === currentUser?.id ? "Cannot modify your own account" : undefined}
                        className={`text-xs px-3 py-1 rounded-lg border font-medium transition-colors disabled:opacity-30 disabled:cursor-not-allowed ${
                          u.is_active
                            ? "border-red-500/20 text-red-400 hover:bg-red-500/10"
                            : "border-emerald-500/20 text-emerald-400 hover:bg-emerald-500/10"
                        }`}
                      >
                        {u.is_active ? "Deactivate" : "Activate"}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
