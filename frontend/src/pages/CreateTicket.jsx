import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ticketsAPI } from "../services/api";
import { useBackNavigation } from "../hooks/useBackNavigation";
import Sidebar from "../components/Sidebar";
import { Loader2, AlertCircle, Ticket, ArrowLeft } from "lucide-react";
import { toast } from "sonner";

const CATEGORIES = ["general", "bug", "billing", "infrastructure", "account"];

export default function CreateTicket() {
  const navigate = useNavigate();
  const goBack = useBackNavigation("/dashboard");
  const [form, setForm] = useState({ title: "", description: "", category: "" });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  async function handleSubmit(e) {
    e.preventDefault();
    if (!form.title.trim() || !form.description.trim()) {
      setError("Title and description are required.");
      return;
    }
    setError("");
    setLoading(true);
    try {
      const { data } = await ticketsAPI.create({
        title: form.title.trim(),
        description: form.description.trim(),
        ...(form.category && { category: form.category }),
      });
      toast.success("Ticket created successfully.");
      navigate(`/tickets/${data.id}`);
    } catch (err) {
      setError(err?.response?.data?.detail || "Failed to create ticket.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex h-screen overflow-hidden bg-[#07070d]" style={{ fontFamily: "Outfit, sans-serif" }}>
      <Sidebar />
      <main className="flex-1 p-4 pt-16 md:p-8 overflow-y-auto">
        <div className="max-w-2xl mx-auto">
          <button
            onClick={goBack}
            className="flex items-center gap-2 text-zinc-500 hover:text-zinc-300 text-sm mb-8 transition-colors"
          >
            <ArrowLeft size={15} />
            Back
          </button>

          <div className="flex items-center gap-3 mb-8">
            <div className="w-10 h-10 rounded-xl bg-blue-600/20 flex items-center justify-center">
              <Ticket size={20} className="text-blue-400" />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-white">Create Ticket</h1>
              <p className="text-zinc-500 text-sm">Describe your issue and we'll connect you with the right agent</p>
            </div>
          </div>

          {error && (
            <div className="flex items-center gap-2 p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400 text-sm mb-6">
              <AlertCircle size={15} />
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-6">
            <div className="bg-white/3 border border-white/10 rounded-2xl p-6 space-y-5">
              <div>
                <label className="block text-xs font-medium text-zinc-400 mb-2">Issue Title <span className="text-red-500">*</span></label>
                <input
                  type="text"
                  value={form.title}
                  onChange={set("title")}
                  required
                  placeholder="e.g. Cannot log in to my account"
                  maxLength={255}
                  className="w-full px-4 py-3 bg-white/5 border border-white/10 rounded-lg text-white placeholder-zinc-600 text-sm outline-none focus:border-blue-500/50 transition-colors"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-zinc-400 mb-2">Description <span className="text-red-500">*</span></label>
                <textarea
                  value={form.description}
                  onChange={set("description")}
                  required
                  rows={6}
                  placeholder="Please describe the issue in detail. Include steps to reproduce, error messages, and what you expected to happen."
                  className="w-full px-4 py-3 bg-white/5 border border-white/10 rounded-lg text-white placeholder-zinc-600 text-sm outline-none focus:border-blue-500/50 transition-colors resize-none"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-zinc-400 mb-2">Category <span className="text-zinc-600">(optional)</span></label>
                <select
                  value={form.category}
                  onChange={set("category")}
                  className="w-full px-4 py-3 bg-white/5 border border-white/10 rounded-lg text-white text-sm outline-none focus:border-blue-500/50 transition-colors"
                >
                  <option value="" className="bg-[#1a1a24]">Let AI decide</option>
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c} className="bg-[#1a1a24] capitalize">{c.charAt(0).toUpperCase() + c.slice(1)}</option>
                  ))}
                </select>
                <p className="mt-1.5 text-xs text-zinc-600">
                  Leave blank to have the AI automatically classify your ticket.
                </p>
              </div>
            </div>

            <div className="flex gap-3">
              <button
                type="button"
                onClick={goBack}
                className="flex-1 py-3 border border-white/10 hover:border-white/20 text-zinc-400 hover:text-white rounded-xl text-sm font-medium transition-colors"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={loading}
                className="flex-1 flex items-center justify-center gap-2 py-3 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 disabled:cursor-not-allowed text-white font-semibold rounded-xl transition-colors text-sm"
              >
                {loading && <Loader2 size={15} className="animate-spin" />}
                {loading ? "Creating…" : "Submit Ticket"}
              </button>
            </div>
          </form>
        </div>
      </main>
    </div>
  );
}
