import React, { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { ticketsAPI, aiAPI, usersAPI } from "../services/api";
import { useAuth } from "../hooks/useAuth";
import { useBackNavigation } from "../hooks/useBackNavigation";
import Sidebar from "../components/Sidebar";
import {
  Loader2, Send, Sparkles, ArrowLeft, AlertTriangle, Copy, CheckCheck
} from "lucide-react";
import { toast } from "sonner";

// Forward-only state machine — must stay in sync with TicketUpdateSerializer.VALID_TRANSITIONS.
// Backend enforces these same rules; frontend mirrors them so invalid options never appear.
const STATUS_OPTIONS = {
  open:        ["in_progress"],
  in_progress: ["waiting", "resolved"],
  waiting:     ["resolved"],
  resolved:    [],   // terminal — no further transitions
  closed:      [],   // terminal
};

const STATUS_COLORS = {
  open: "text-blue-400 bg-blue-400/10",
  in_progress: "text-amber-400 bg-amber-400/10",
  waiting: "text-purple-400 bg-purple-400/10",
  resolved: "text-emerald-400 bg-emerald-400/10",
  closed: "text-zinc-400 bg-zinc-400/10",
};

const PRIORITY_COLORS = {
  low: "text-blue-400", medium: "text-amber-400", high: "text-orange-400", critical: "text-red-400",
};

export default function TicketDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const goBack = useBackNavigation("/dashboard");
  const [ticket, setTicket] = useState(null);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");
  const [sending, setSending] = useState(false);
  const [suggestion, setSuggestion] = useState("");
  const [sugLoading, setSugLoading] = useState(false);
  const [agents, setAgents] = useState([]);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    ticketsAPI.get(id).then(({ data }) => setTicket(data)).catch(() => navigate("/dashboard")).finally(() => setLoading(false));
    if (user?.role !== "customer") {
      usersAPI.agents().then(({ data }) => setAgents(data)).catch(() => {});
    }
  }, [id, user, navigate]);

  async function sendMessage() {
    if (!message.trim()) return;
    setSending(true);
    try {
      const { data } = await ticketsAPI.addMessage(id, message.trim());
      setTicket((t) => ({ ...t, messages: [...(t.messages || []), data] }));
      setMessage("");
    } catch {
      toast.error("Failed to send message.");
    } finally {
      setSending(false);
    }
  }

  async function getSuggestion() {
    setSugLoading(true);
    setSuggestion("");
    try {
      const { data } = await aiAPI.suggest(parseInt(id));
      setSuggestion(data.suggestion);
    } catch (err) {
      // Backend returns {"suggestion": "<graceful message>"} even on 503/504.
      // Surface that message in the suggestion panel rather than a toast so the
      // agent can see the reason without a toast disappearing on them.
      const backendSuggestion = err.response?.data?.suggestion;
      if (backendSuggestion) {
        setSuggestion(backendSuggestion);
      } else {
        toast.error(
          err.response?.data?.detail || "Failed to generate suggestion."
        );
      }
    } finally {
      setSugLoading(false);
    }
  }

  async function updateTicket(field, value) {
    try {
      const { data } = await ticketsAPI.update(id, { [field]: value });
      setTicket(data);
      toast.success("Ticket updated.");
    } catch (err) {
      toast.error(err?.response?.data?.detail || err?.response?.data?.[field]?.[0] || "Update failed.");
    }
  }

  function copySuggestion() {
    navigator.clipboard.writeText(suggestion).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  }

  function useSuggestion() {
    setMessage(suggestion);
    setSuggestion("");
  }

  if (loading) return (
    <div className="flex h-screen overflow-hidden bg-[#07070d]">
      <Sidebar />
      <main className="flex-1 flex items-center justify-center">
        <Loader2 size={28} className="animate-spin text-zinc-600" />
      </main>
    </div>
  );

  const isAgent = user?.role !== "customer";
  const isAdmin = user?.role === "admin";
  const isMyTicket = ticket?.assignee_id === user?.id;
  const isUnassigned = !ticket?.assignee_id;
  const nextStatuses = STATUS_OPTIONS[ticket?.status] || [];

  return (
    <div className="flex h-screen overflow-hidden bg-[#07070d]" style={{ fontFamily: "Outfit, sans-serif" }}>
      <Sidebar />
      <main className="flex-1 flex overflow-hidden">
        {/* Thread */}
        <div className="flex-1 flex flex-col min-w-0 p-4 pt-16 md:p-6">
          <button
            onClick={goBack}
            className="flex items-center gap-2 text-zinc-500 hover:text-zinc-300 text-sm mb-6 transition-colors self-start"
          >
            <ArrowLeft size={14} />
            Back
          </button>

          <div className="flex items-start gap-3 mb-6">
            <div className="flex-1">
              <div className="flex items-center gap-2 mb-1">
                {ticket.is_critical && <AlertTriangle size={16} className="text-red-400" />}
                <h1 className="text-xl font-bold text-white">{ticket.title}</h1>
              </div>
              <p className="text-zinc-400 text-sm">{ticket.description}</p>
              <div className="flex items-center gap-3 mt-3">
                <span className={`px-2.5 py-1 rounded-full text-xs font-medium capitalize ${STATUS_COLORS[ticket.status]}`}>
                  {ticket.status.replace("_", " ")}
                </span>
                <span className={`text-xs font-semibold uppercase ${PRIORITY_COLORS[ticket.priority]}`}>
                  {ticket.priority}
                </span>
                <span className="text-xs text-zinc-600 capitalize">{ticket.category}</span>
                <span className="text-xs text-zinc-600">#{ticket.id}</span>
              </div>
            </div>
          </div>

          {/* Messages */}
          <div className="flex-1 overflow-y-auto space-y-4 mb-4 min-h-0 max-h-[45vh] pr-1">
            {(ticket.messages || []).length === 0 && (
              <p className="text-zinc-600 text-sm text-center py-8">No messages yet. Start the conversation.</p>
            )}
            {(ticket.messages || []).map((m) => {
              const isMe = m.sender_email === user?.email;
              return (
                <div key={m.id} className={`flex ${isMe ? "justify-end" : "justify-start"}`}>
                  <div className={`max-w-[75%] ${isMe ? "items-end" : "items-start"} flex flex-col gap-1`}>
                    <div className={`px-4 py-3 rounded-2xl text-sm leading-relaxed ${
                      isMe
                        ? "bg-blue-600 text-white rounded-br-sm"
                        : m.is_ai_suggestion
                        ? "bg-amber-500/10 border border-amber-500/20 text-amber-100"
                        : "bg-white/7 border border-white/10 text-zinc-200"
                    }`}>
                      {m.content}
                    </div>
                    <span className="text-[10px] text-zinc-600">
                      {m.sender_name || m.sender_email} · {new Date(m.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>

          {/* AI suggestion panel */}
          {isAgent && suggestion && (
            <div className="mb-4 p-4 rounded-xl bg-amber-500/10 border border-amber-500/20 animate-fadeIn">
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-1.5 text-amber-400 text-xs font-medium">
                  <Sparkles size={12} />
                  AI Suggestion
                </div>
                <div className="flex gap-2">
                  <button onClick={copySuggestion} className="text-xs text-zinc-400 hover:text-white flex items-center gap-1 transition-colors">
                    {copied ? <CheckCheck size={12} className="text-emerald-400" /> : <Copy size={12} />}
                    {copied ? "Copied" : "Copy"}
                  </button>
                  <button onClick={useSuggestion} className="text-xs text-amber-400 hover:text-amber-300 font-medium transition-colors">
                    Use →
                  </button>
                </div>
              </div>
              <p className="text-sm text-zinc-200 leading-relaxed">{suggestion}</p>
            </div>
          )}

          {/* Input */}
          <div className="flex gap-2">
            {isAgent && (
              <button
                onClick={getSuggestion}
                disabled={sugLoading}
                className="flex items-center gap-1.5 px-3 py-2.5 bg-amber-500/10 border border-amber-500/20 hover:bg-amber-500/20 text-amber-400 text-xs font-medium rounded-xl transition-colors disabled:opacity-50"
              >
                {sugLoading ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
                AI
              </button>
            )}
            <div className="flex-1 flex gap-2">
              <input
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && (e.preventDefault(), sendMessage())}
                placeholder="Type a message…"
                className="flex-1 px-4 py-2.5 bg-white/5 border border-white/10 rounded-xl text-white placeholder-zinc-600 text-sm outline-none focus:border-blue-500/50 transition-colors"
              />
              <button
                onClick={sendMessage}
                disabled={!message.trim() || sending}
                className="px-4 py-2.5 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-xl transition-colors"
              >
                {sending ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}
              </button>
            </div>
          </div>
        </div>

        {/* Sidebar meta panel */}
        {isAgent && (
          <aside className="hidden md:flex w-64 border-l border-white/5 p-5 flex-col gap-5 bg-white/1">
            {/* Agents can only edit controls on tickets assigned to them or (admin) any ticket */}
            {(!isAdmin && !isMyTicket) && (
              <p className="text-xs text-amber-400/80 bg-amber-400/5 border border-amber-400/20 rounded-lg px-3 py-2">
                View only — claim this ticket to make changes.
              </p>
            )}
            <div>
              <p className="text-xs text-zinc-600 mb-2 uppercase tracking-wider">Status</p>
              <select
                value={ticket.status}
                onChange={(e) => updateTicket("status", e.target.value)}
                disabled={nextStatuses.length === 0 || (!isAdmin && !isMyTicket)}
                className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-lg text-white text-xs outline-none focus:border-blue-500/50 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <option value={ticket.status} className="bg-[#1a1a24]">{ticket.status.replace("_", " ")} (current)</option>
                {nextStatuses.map((s) => (
                  <option key={s} value={s} className="bg-[#1a1a24]">{s.replace("_", " ")}</option>
                ))}
              </select>
            </div>

            <div>
              <p className="text-xs text-zinc-600 mb-2 uppercase tracking-wider">Priority</p>
              <select
                value={ticket.priority}
                onChange={(e) => updateTicket("priority", e.target.value)}
                disabled={!isAdmin && !isMyTicket}
                className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-lg text-white text-xs outline-none focus:border-blue-500/50 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
              >
                {["low", "medium", "high", "critical"].map((p) => (
                  <option key={p} value={p} className="bg-[#1a1a24] capitalize">{p}</option>
                ))}
              </select>
            </div>

            <div>
              <p className="text-xs text-zinc-600 mb-2 uppercase tracking-wider">Category</p>
              <select
                value={ticket.category}
                onChange={(e) => updateTicket("category", e.target.value)}
                disabled={!isAdmin && !isMyTicket}
                className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-lg text-white text-xs outline-none focus:border-blue-500/50 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
              >
                {["general", "bug", "billing", "infrastructure", "account"].map((c) => (
                  <option key={c} value={c} className="bg-[#1a1a24] capitalize">{c}</option>
                ))}
              </select>
            </div>

            <div>
              <p className="text-xs text-zinc-600 mb-2 uppercase tracking-wider">Assign To</p>
              {isAdmin ? (
                // Admins can freely reassign to any agent/admin.
                <select
                  value={ticket.assignee_id || ""}
                  onChange={(e) => updateTicket("assignee_id", e.target.value || null)}
                  className="w-full px-3 py-2 bg-white/5 border border-white/10 rounded-lg text-white text-xs outline-none focus:border-blue-500/50 transition-colors"
                >
                  <option value="" className="bg-[#1a1a24]">Unassigned</option>
                  {agents.map((a) => (
                    <option key={a.id} value={a.id} className="bg-[#1a1a24]">{a.name || a.email}</option>
                  ))}
                </select>
              ) : isUnassigned ? (
                // Agent: claim this unassigned ticket.
                <button
                  onClick={() => updateTicket("assignee_id", user.id)}
                  className="w-full px-3 py-2 bg-blue-600/20 border border-blue-500/30 hover:bg-blue-600/30 text-blue-400 text-xs font-medium rounded-lg transition-colors"
                >
                  Claim Ticket
                </button>
              ) : isMyTicket ? (
                <p className="text-xs text-zinc-400">Assigned to you</p>
              ) : (
                <p className="text-xs text-zinc-400">
                  {ticket.assignee_name || ticket.assignee_email || "Another agent"}
                </p>
              )}
            </div>

            <div className="mt-auto pt-4 border-t border-white/5 text-xs text-zinc-600 space-y-1">
              <p>Created by: {ticket.creator_name || ticket.creator_email}</p>
              <p>Created: {new Date(ticket.created_at).toLocaleDateString()}</p>
              <p>Updated: {new Date(ticket.updated_at).toLocaleDateString()}</p>
            </div>
          </aside>
        )}
      </main>
    </div>
  );
}
