import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Zap, MessageSquare, BookOpen, ShieldCheck, ArrowRight, Loader2, Sparkles } from "lucide-react";
import { chatAPI } from "../services/api";

export default function LandingPage() {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [answer, setAnswer] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleAsk(e) {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    setAnswer("");
    try {
      const { data } = await chatAPI.query(query.trim());
      setAnswer(data.answer);
    } catch (err) {
      // Backend sends a user-friendly "answer" in 503 (starting up) and 504
      // (pipeline timeout) responses — surface that instead of a generic message.
      const backendAnswer = err.response?.data?.answer;
      if (backendAnswer) {
        setAnswer(backendAnswer);
      } else {
        const msg = err.code === "ECONNABORTED"
          ? "Request timed out. The AI service is taking too long — please try again."
          : "Unable to reach the support service. Please try again.";
        setError(msg);
      }
      // Intentionally no console.error — avoid leaking HTTP status/error details to DevTools.
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#07070d] text-white" style={{ fontFamily: "Outfit, sans-serif" }}>
      {/* ── Navbar ── */}
      <nav className="border-b border-white/5 px-6 py-4 flex items-center justify-between max-w-7xl mx-auto">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center">
            <Zap size={16} className="text-white" strokeWidth={2.5} />
          </div>
          <span className="font-bold text-lg tracking-tight">SupportAI</span>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={() => navigate("/login")}
            className="px-4 py-2 text-sm text-zinc-300 hover:text-white transition-colors"
          >
            Login
          </button>
          <button
            onClick={() => navigate("/register")}
            className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded-lg transition-colors font-medium"
          >
            Get Started
          </button>
        </div>
      </nav>

      {/* ── Hero ── */}
      <section className="relative overflow-hidden pt-24 pb-20 px-6">
        {/* Background glow */}
        <div className="absolute inset-0 pointer-events-none">
          <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[800px] h-[400px] bg-blue-600/10 rounded-full blur-[120px]" />
        </div>

        <div className="relative max-w-4xl mx-auto text-center">
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-blue-600/10 border border-blue-600/20 text-blue-400 text-xs font-medium mb-8">
            <Sparkles size={12} />
            AI-Powered Support Platform
          </div>

          <h1 className="text-5xl md:text-6xl font-extrabold tracking-tight leading-tight mb-6">
            Smart Customer{" "}
            <span className="bg-gradient-to-r from-blue-400 to-indigo-400 bg-clip-text text-transparent">
              Support System
            </span>
          </h1>

          <p className="text-xl text-zinc-400 max-w-2xl mx-auto mb-12 leading-relaxed">
            Get instant, accurate answers from our AI-powered knowledge base.
            No more waiting in queues — your questions answered in seconds.
          </p>

          {/* Ask box */}
          <form onSubmit={handleAsk} className="max-w-2xl mx-auto">
            <div className="flex gap-3 p-2 bg-white/5 border border-white/10 rounded-xl backdrop-blur-sm">
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Ask your issue…"
                className="flex-1 bg-transparent px-4 py-3 text-white placeholder-zinc-500 text-sm outline-none"
              />
              <button
                type="submit"
                disabled={loading || !query.trim()}
                className="flex items-center gap-2 px-6 py-3 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 disabled:cursor-not-allowed text-white text-sm font-semibold rounded-lg transition-colors"
              >
                {loading ? (
                  <Loader2 size={16} className="animate-spin" />
                ) : (
                  <>Ask Now <ArrowRight size={14} /></>
                )}
              </button>
            </div>
          </form>

          {/* Answer box */}
          {(answer || error) && (
            <div className="mt-6 max-w-2xl mx-auto text-left animate-fadeIn">
              {error ? (
                <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400 text-sm">
                  {error}
                </div>
              ) : (
                <div className="p-5 rounded-xl bg-white/5 border border-white/10">
                  <div className="flex items-center gap-2 mb-3 text-xs text-blue-400 font-medium">
                    <Sparkles size={12} />
                    AI Response from Knowledge Base
                  </div>
                  <p className="text-zinc-200 text-sm leading-relaxed whitespace-pre-wrap">{answer}</p>
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      {/* ── Features ── */}
      <section className="py-20 px-6 border-t border-white/5">
        <div className="max-w-6xl mx-auto">
          <div className="text-center mb-16">
            <h2 className="text-3xl font-bold mb-4">Everything you need for great support</h2>
            <p className="text-zinc-400 text-lg">Built for teams that care about customer experience</p>
          </div>

          <div className="grid md:grid-cols-3 gap-6">
            {[
              {
                icon: Zap,
                color: "text-blue-400",
                bg: "bg-blue-400/10",
                border: "border-blue-400/20",
                title: "AI-Powered Support",
                desc: "Tickets are automatically classified by priority and category using Groq LLM, ensuring they reach the right agent instantly.",
              },
              {
                icon: MessageSquare,
                color: "text-indigo-400",
                bg: "bg-indigo-400/10",
                border: "border-indigo-400/20",
                title: "Instant Answers",
                desc: "Ask any question and get an immediate answer from our curated knowledge base — no login required.",
              },
              {
                icon: BookOpen,
                color: "text-emerald-400",
                bg: "bg-emerald-400/10",
                border: "border-emerald-400/20",
                title: "Knowledge-Driven",
                desc: "All responses are strictly grounded in verified KB documents. Zero hallucination — only trusted, accurate information.",
              },
            ].map(({ icon: Icon, color, bg, border, title, desc }) => (
              <div
                key={title}
                className={`p-6 rounded-2xl bg-white/3 border ${border} hover:bg-white/5 transition-colors`}
              >
                <div className={`w-11 h-11 rounded-xl ${bg} flex items-center justify-center mb-5`}>
                  <Icon size={20} className={color} />
                </div>
                <h3 className="font-semibold text-lg mb-2">{title}</h3>
                <p className="text-zinc-400 text-sm leading-relaxed">{desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── How it works ── */}
      <section className="py-20 px-6 bg-white/2">
        <div className="max-w-4xl mx-auto text-center">
          <h2 className="text-3xl font-bold mb-4">How it works</h2>
          <p className="text-zinc-400 mb-16">From question to resolution in minutes</p>

          <div className="grid md:grid-cols-3 gap-8">
            {[
              { step: "01", title: "Ask a Question", desc: "Type your issue in the search box — no account needed for basic queries." },
              { step: "02", title: "Get AI Answer", desc: "Our RAG system retrieves relevant KB articles and generates a precise answer via Groq." },
              { step: "03", title: "Create a Ticket", desc: "Still need help? Create a ticket and an agent will follow up with a personalised solution." },
            ].map(({ step, title, desc }) => (
              <div key={step} className="flex flex-col items-center text-center">
                <div className="text-5xl font-extrabold text-white/5 mb-4">{step}</div>
                <h3 className="font-semibold text-lg mb-2">{title}</h3>
                <p className="text-zinc-400 text-sm leading-relaxed">{desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── CTA ── */}
      <section className="py-24 px-6">
        <div className="max-w-3xl mx-auto text-center">
          <div className="p-12 rounded-3xl bg-gradient-to-br from-blue-600/20 to-indigo-600/10 border border-blue-600/20">
            <ShieldCheck size={40} className="text-blue-400 mx-auto mb-6" />
            <h2 className="text-4xl font-extrabold mb-4">Ready to get started?</h2>
            <p className="text-zinc-400 text-lg mb-10">
              Join thousands of customers getting faster, smarter support every day.
            </p>
            <div className="flex flex-col sm:flex-row gap-4 justify-center">
              <button
                onClick={() => navigate("/login")}
                className="flex items-center justify-center gap-2 px-8 py-4 bg-blue-600 hover:bg-blue-500 text-white text-base font-semibold rounded-xl transition-colors"
              >
                Create Ticket
                <ArrowRight size={18} />
              </button>
              <button
                onClick={() => navigate("/login")}
                className="flex items-center justify-center gap-2 px-8 py-4 bg-transparent border border-white/20 hover:border-white/40 text-white text-base font-semibold rounded-xl transition-colors"
              >
                Login
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* ── Footer ── */}
      <footer className="border-t border-white/5 py-8 px-6 text-center text-zinc-600 text-sm">
        <div className="flex items-center justify-center gap-2 mb-2">
          <Zap size={14} className="text-blue-600" />
          <span className="font-semibold text-zinc-400">SupportAI</span>
        </div>
        <p>© {new Date().getFullYear()} SupportAI. All rights reserved.</p>
      </footer>
    </div>
  );
}
