import React, { useEffect, useState } from "react";
import { kbAPI, aiAPI } from "../services/api";
import { useAuth } from "../hooks/useAuth";
import Sidebar from "../components/Sidebar";
import {
  Upload, Trash2, Loader2, Search, FileText, CheckCircle2, XCircle, Clock, Database
} from "lucide-react";
import { toast } from "sonner";

const STATUS_ICON = {
  ready: <CheckCircle2 size={13} className="text-emerald-400" />,
  processing: <Clock size={13} className="text-amber-400" />,
  error: <XCircle size={13} className="text-red-400" />,
};

export default function KnowledgeBase() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [docs, setDocs] = useState([]);
  const [stats, setStats] = useState(null);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState(null);
  const [searching, setSearching] = useState(false);

  async function load() {
    setLoadingDocs(true);
    // Use allSettled so a stats failure never prevents the document list from rendering.
    const [docsResult, statsResult] = await Promise.allSettled([
      kbAPI.list(),
      kbAPI.stats(),
    ]);

    if (docsResult.status === "fulfilled") {
      setDocs(docsResult.value.data);
    } else {
      console.error("[KB] docs load failed:", docsResult.reason);
      toast.error("Failed to load documents.");
    }

    if (statsResult.status === "fulfilled") {
      setStats(statsResult.value.data);
    } else {
      // Stats failure is non-critical — log it but don't block the page.
      console.error("[KB] stats load failed:", statsResult.reason);
    }

    setLoadingDocs(false);
  }

  useEffect(() => { load(); }, []);

  async function handleUpload(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    setUploading(true);
    try {
      await kbAPI.upload(fd);
      toast.success(`"${file.name}" uploaded and indexed.`);
      await load();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Upload failed.");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  async function handleDelete(doc) {
    if (!window.confirm(`Delete "${doc.original_filename}"? This cannot be undone.`)) return;
    try {
      await kbAPI.delete(doc.id);
      toast.success("Document removed.");
      await load();
    } catch {
      toast.error("Failed to delete document.");
    }
  }

  async function handleSearch(e) {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setSearching(true);
    setSearchResults(null);
    try {
      const { data } = await aiAPI.search(searchQuery.trim());
      setSearchResults(data.results);
    } catch {
      toast.error("Search failed.");
    } finally {
      setSearching(false);
    }
  }

  return (
    <div className="flex h-screen overflow-hidden bg-[#07070d]" style={{ fontFamily: "Outfit, sans-serif" }}>
      <Sidebar />
      <main className="flex-1 p-4 pt-16 md:p-8 overflow-auto">
        <div className="max-w-5xl mx-auto">
          <div className="flex flex-wrap items-center justify-between gap-4 mb-8">
            <div>
              <h1 className="text-2xl font-bold text-white">Knowledge Base</h1>
              <p className="text-zinc-500 text-sm mt-0.5">Upload documents to power AI-based answers</p>
            </div>
            {isAdmin && (
              <label className={`flex items-center gap-2 px-4 py-2.5 bg-blue-600 hover:bg-blue-500 text-white text-sm font-semibold rounded-xl cursor-pointer transition-colors ${uploading ? "opacity-50 cursor-not-allowed" : ""}`}>
                {uploading ? <Loader2 size={16} className="animate-spin" /> : <Upload size={16} />}
                {uploading ? "Uploading…" : "Upload Document"}
                <input type="file" accept=".pdf,.txt,.md" onChange={handleUpload} disabled={uploading} className="hidden" />
              </label>
            )}
          </div>

          {/* Stats */}
          {stats && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-8">
              {[
                { label: "Documents", value: stats.total_documents, icon: FileText },
                { label: "Chunks", value: stats.total_chunks, icon: Database },
                { label: "Vectors", value: stats.total_vectors, icon: Database },
              ].map(({ label, value, icon: Icon }) => (
                <div key={label} className="bg-white/3 border border-white/10 rounded-xl p-4 flex items-center gap-3">
                  <Icon size={20} className="text-zinc-600" />
                  <div>
                    <div className="text-xl font-bold text-white">{value}</div>
                    <div className="text-zinc-500 text-xs">{label}</div>
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="grid md:grid-cols-2 gap-6">
            {/* Document list */}
            <div className="bg-white/3 border border-white/10 rounded-2xl overflow-hidden">
              <div className="px-5 py-4 border-b border-white/5">
                <h2 className="font-semibold text-sm text-white">Documents</h2>
              </div>
              {loadingDocs ? (
                <div className="flex items-center justify-center py-16">
                  <Loader2 size={22} className="animate-spin text-zinc-600" />
                </div>
              ) : docs.length === 0 ? (
                <div className="flex flex-col items-center justify-center py-16 text-zinc-600 text-sm">
                  <FileText size={32} className="mb-3 opacity-30" />
                  <p>No documents yet</p>
                  <p className="text-xs mt-1">Upload a PDF or TXT file to get started</p>
                </div>
              ) : (
                <div className="divide-y divide-white/5">
                  {docs.map((doc) => (
                    <div key={doc.id} className="px-5 py-3.5 flex items-center justify-between hover:bg-white/2 transition-colors">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-0.5">
                          {STATUS_ICON[doc.status]}
                          <span className="text-sm text-white truncate">{doc.original_filename}</span>
                        </div>
                        <span className="text-xs text-zinc-600">
                          {doc.chunk_count > 0
                            ? `${doc.chunk_count} chunk${doc.chunk_count !== 1 ? 's' : ''} · ${doc.chunk_size} words/chunk`
                            : 'No chunks'}
                          {' · '}{new Date(doc.created_at).toLocaleDateString()}
                        </span>
                      </div>
                      {isAdmin && (
                        <button
                          onClick={() => handleDelete(doc)}
                          className="ml-3 text-zinc-600 hover:text-red-400 transition-colors"
                        >
                          <Trash2 size={14} />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Search tester */}
            <div className="bg-white/3 border border-white/10 rounded-2xl overflow-hidden">
              <div className="px-5 py-4 border-b border-white/5">
                <h2 className="font-semibold text-sm text-white">Test RAG Search</h2>
              </div>
              <div className="p-5">
                <form onSubmit={handleSearch} className="flex gap-2 mb-4">
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Test a search query…"
                    className="flex-1 px-3 py-2.5 bg-white/5 border border-white/10 rounded-lg text-white placeholder-zinc-600 text-sm outline-none focus:border-blue-500/50 transition-colors"
                  />
                  <button
                    type="submit"
                    disabled={searching || !searchQuery.trim()}
                    className="px-4 py-2.5 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-lg transition-colors"
                  >
                    {searching ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}
                  </button>
                </form>

                {searchResults !== null && (
                  <div className="space-y-3">
                    {searchResults.length === 0 ? (
                      <p className="text-zinc-600 text-sm text-center py-6">No results found.</p>
                    ) : (
                      searchResults.map((r, i) => (
                        <div key={i} className="p-3 rounded-xl bg-white/5 border border-white/5">
                          <div className="flex items-center justify-between mb-1.5">
                            <span className="text-xs font-medium text-zinc-300 truncate">{r.title}</span>
                            <span className="text-[10px] text-emerald-400 ml-2 flex-shrink-0">
                              {(r.score * 100).toFixed(0)}%
                            </span>
                          </div>
                          <p className="text-xs text-zinc-500 line-clamp-3 leading-relaxed">{r.chunk}</p>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
