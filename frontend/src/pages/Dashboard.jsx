import React, { useEffect, useState, useCallback, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { ticketsAPI } from "../services/api";
import { useAuth } from "../hooks/useAuth";
import Sidebar from "../components/Sidebar";
import { Loader2, PlusCircle, Search, AlertTriangle, TicketIcon } from "lucide-react";

const STATUS_COLORS = {
  open: "text-blue-400 bg-blue-400/10 border-blue-400/20",
  in_progress: "text-amber-400 bg-amber-400/10 border-amber-400/20",
  waiting: "text-purple-400 bg-purple-400/10 border-purple-400/20",
  resolved: "text-emerald-400 bg-emerald-400/10 border-emerald-400/20",
  closed: "text-zinc-400 bg-zinc-400/10 border-zinc-400/20",
};

const PRIORITY_COLORS = {
  low: "text-blue-400",
  medium: "text-amber-400",
  high: "text-orange-400",
  critical: "text-red-400",
};

export default function Dashboard() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const debounceTimer = useRef(null);

  // Debounce the search input — fire the query 350ms after the user stops typing.
  // Status/priority selects change infrequently so they update immediately.
  function handleSearchChange(e) {
    const val = e.target.value;
    setSearch(val);
    clearTimeout(debounceTimer.current);
    debounceTimer.current = setTimeout(() => setDebouncedSearch(val), 350);
  }

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = {};
      if (debouncedSearch) params.search = debouncedSearch;
      if (statusFilter) params.status = statusFilter;
      if (priorityFilter) params.priority = priorityFilter;
      const { data } = await ticketsAPI.list(params);
      setTickets(data);
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, [debouncedSearch, statusFilter, priorityFilter]);

  useEffect(() => { load(); }, [load]);

  const stats = {
    total: tickets.length,
    open: tickets.filter((t) => t.status === "open").length,
    in_progress: tickets.filter((t) => t.status === "in_progress").length,
    resolved: tickets.filter((t) => t.status === "resolved").length,
    critical: tickets.filter((t) => t.is_critical).length,
  };

  const roleLabel = user?.role === "customer" ? "My Tickets" : user?.role === "agent" ? "Ticket Queue" : "All Tickets";

  return (
    <div className="flex h-screen overflow-hidden bg-[#07070d]" style={{ fontFamily: "Outfit, sans-serif" }}>
      <Sidebar />
      <main className="flex-1 p-4 pt-16 md:p-8 overflow-auto">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-4 mb-8">
          <div>
            <h1 className="text-2xl font-bold text-white">Dashboard</h1>
            <p className="text-zinc-500 text-sm mt-0.5">Welcome back, {user?.name?.split(" ")[0] || "there"}</p>
          </div>
          {user?.role === "customer" && (
            <button
              onClick={() => navigate("/tickets/new")}
              className="flex items-center gap-2 px-4 py-2.5 bg-blue-600 hover:bg-blue-500 text-white text-sm font-semibold rounded-xl transition-colors"
            >
              <PlusCircle size={16} />
              New Ticket
            </button>
          )}
        </div>

        {/* Stats */}
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-8">
          {[
            { label: "Total", value: stats.total, color: "text-white" },
            { label: "Open", value: stats.open, color: "text-blue-400" },
            { label: "In Progress", value: stats.in_progress, color: "text-amber-400" },
            { label: "Resolved", value: stats.resolved, color: "text-emerald-400" },
            { label: "Critical", value: stats.critical, color: "text-red-400" },
          ].map(({ label, value, color }) => (
            <div key={label} className="bg-white/3 border border-white/10 rounded-xl p-4">
              <div className={`text-2xl font-bold ${color}`}>{value}</div>
              <div className="text-zinc-500 text-xs mt-1">{label}</div>
            </div>
          ))}
        </div>

        {/* Filters */}
        <div className="flex flex-wrap gap-3 mb-6">
          <div className="relative flex-1 min-w-[200px]">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" />
            <input
              type="text"
              value={search}
              onChange={handleSearchChange}
              placeholder="Search tickets…"
              className="w-full pl-9 pr-4 py-2.5 bg-white/5 border border-white/10 rounded-lg text-white placeholder-zinc-600 text-sm outline-none focus:border-blue-500/50 transition-colors"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-4 py-2.5 bg-white/5 border border-white/10 rounded-lg text-white text-sm outline-none focus:border-blue-500/50 transition-colors"
          >
            <option value="" className="bg-[#1a1a24]">All Statuses</option>
            {["open", "in_progress", "waiting", "resolved", "closed"].map((s) => (
              <option key={s} value={s} className="bg-[#1a1a24]">{s.replace("_", " ")}</option>
            ))}
          </select>
          <select
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
            className="px-4 py-2.5 bg-white/5 border border-white/10 rounded-lg text-white text-sm outline-none focus:border-blue-500/50 transition-colors"
          >
            <option value="" className="bg-[#1a1a24]">All Priorities</option>
            {["low", "medium", "high", "critical"].map((p) => (
              <option key={p} value={p} className="bg-[#1a1a24] capitalize">{p}</option>
            ))}
          </select>
        </div>

        {/* Ticket list */}
        <div className="bg-white/3 border border-white/10 rounded-2xl overflow-hidden">
          <div className="px-6 py-4 border-b border-white/5 flex items-center justify-between">
            <h2 className="font-semibold text-white text-sm">{roleLabel}</h2>
            <span className="text-xs text-zinc-500">{tickets.length} ticket{tickets.length !== 1 ? "s" : ""}</span>
          </div>

          {loading ? (
            <div className="flex items-center justify-center py-20">
              <Loader2 size={24} className="animate-spin text-zinc-600" />
            </div>
          ) : tickets.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-20 text-zinc-600">
              <TicketIcon size={40} className="mb-3 opacity-30" />
              <p className="text-sm">No tickets found</p>
              {user?.role === "customer" && (
                <button
                  onClick={() => navigate("/tickets/new")}
                  className="mt-4 text-xs text-blue-400 hover:text-blue-300 transition-colors"
                >
                  Create your first ticket →
                </button>
              )}
            </div>
          ) : (
            <div className="divide-y divide-white/5">
              {tickets.map((t) => (
                <div
                  key={t.id}
                  onClick={() => navigate(`/tickets/${t.id}`)}
                  className="px-6 py-4 hover:bg-white/3 cursor-pointer transition-colors group"
                >
                  <div className="flex items-start gap-4">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        {t.is_critical && (
                          <AlertTriangle size={13} className="text-red-400 flex-shrink-0" />
                        )}
                        <span className="font-medium text-white text-sm truncate group-hover:text-blue-300 transition-colors">
                          {t.title}
                        </span>
                      </div>
                      <p className="text-zinc-500 text-xs truncate">{t.description}</p>
                      <div className="flex items-center gap-3 mt-2">
                        <span className="text-[10px] text-zinc-600">#{t.id}</span>
                        <span className="text-[10px] text-zinc-600">{t.creator_name || t.creator_email}</span>
                        <span className="text-[10px] text-zinc-600">{new Date(t.created_at).toLocaleDateString()}</span>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 flex-shrink-0">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-medium border capitalize ${STATUS_COLORS[t.status]}`}>
                        {t.status.replace("_", " ")}
                      </span>
                      <span className={`text-[10px] font-semibold uppercase ${PRIORITY_COLORS[t.priority]}`}>
                        {t.priority}
                      </span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
