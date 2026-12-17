"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import DocStatus from "@/components/DocStatus";
import {
  api,
  apiUpload,
  ChatbotListItem,
  formatBytes,
  KnowledgeConfig,
  KnowledgeDocument,
  KnowledgeSearchResult,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface UploadItem {
  name: string;
  state: "uploading" | "done" | "error";
  message?: string;
}

function KnowledgeInner() {
  const params = useSearchParams();
  const { user } = useAuth();
  const isAdmin = user?.role === "org_admin";

  const [bots, setBots] = useState<ChatbotListItem[] | null>(null);
  const [chatbotId, setChatbotId] = useState(params.get("chatbot") || "");
  const [docs, setDocs] = useState<KnowledgeDocument[]>([]);
  const [config, setConfig] = useState<KnowledgeConfig | null>(null);
  const [error, setError] = useState("");

  const [mode, setMode] = useState<"file" | "text">("file");
  const [uploads, setUploads] = useState<UploadItem[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const [textForm, setTextForm] = useState({ title: "", content: "" });
  const [savingText, setSavingText] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const [query, setQuery] = useState("");
  const [results, setResults] = useState<KnowledgeSearchResult[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState("");

  const botName = useMemo(() => Object.fromEntries((bots ?? []).map((b) => [b.id, b.name])), [bots]);
  const selectedBot = bots?.find((b) => b.id === chatbotId);

  useEffect(() => {
    api<KnowledgeConfig>("/api/knowledge/config").then(setConfig).catch(() => {});
    api<ChatbotListItem[]>("/api/chatbots")
      .then((list) => {
        setBots(list);
        setChatbotId((current) => current || list[0]?.id || "");
      })
      .catch((e) => setError(e.message));
  }, []);

  const loadDocs = useCallback(() => {
    const qs = chatbotId ? `?chatbot_id=${encodeURIComponent(chatbotId)}` : "";
    api<KnowledgeDocument[]>(`/api/knowledge${qs}`).then(setDocs).catch((e) => setError(e.message));
  }, [chatbotId]);
  useEffect(loadDocs, [loadDocs]);

  // Poll while any document is still being processed
  const busy = docs.some((d) => d.status === "pending" || d.status === "processing");
  useEffect(() => {
    if (!busy) return;
    const t = setTimeout(loadDocs, 3000);
    return () => clearTimeout(t);
  }, [busy, docs, loadDocs]);

  useEffect(() => {
    setResults(null);
    setSearchError("");
  }, [chatbotId]);

  async function uploadFiles(files: FileList | File[]) {
    if (!chatbotId || !config) return;
    const list = Array.from(files);
    for (const file of list) {
      const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
      const push = (item: UploadItem) => setUploads((u) => [item, ...u.filter((x) => x.name !== item.name)]);
      if (!config.allowed_extensions.includes(ext)) {
        push({ name: file.name, state: "error", message: "Unsupported type (PDF, DOCX, TXT only)" });
        continue;
      }
      if (file.size > config.max_upload_mb * 1024 * 1024) {
        push({ name: file.name, state: "error", message: `Larger than ${config.max_upload_mb} MB` });
        continue;
      }
      push({ name: file.name, state: "uploading" });
      try {
        const form = new FormData();
        form.append("chatbot_id", chatbotId);
        form.append("file", file);
        await apiUpload<KnowledgeDocument>("/api/knowledge/upload", form);
        push({ name: file.name, state: "done" });
      } catch (err) {
        push({ name: file.name, state: "error", message: (err as Error).message });
      }
      loadDocs();
    }
  }

  async function addText(e: FormEvent) {
    e.preventDefault();
    setError("");
    setSavingText(true);
    try {
      await api("/api/knowledge/text", {
        method: "POST",
        body: JSON.stringify({ chatbot_id: chatbotId, ...textForm }),
      });
      setTextForm({ title: "", content: "" });
      loadDocs();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSavingText(false);
    }
  }

  async function reprocess(d: KnowledgeDocument) {
    setError("");
    try {
      await api(`/api/knowledge/${d.id}/reprocess`, { method: "POST" });
      loadDocs();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function remove(d: KnowledgeDocument) {
    if (!confirm(`Delete "${d.title}"? The chatbot will no longer use this knowledge.`)) return;
    setError("");
    try {
      await api(`/api/knowledge/${d.id}`, { method: "DELETE" });
      loadDocs();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function search(e: FormEvent) {
    e.preventDefault();
    if (!chatbotId) return;
    setSearching(true);
    setSearchError("");
    try {
      setResults(await api<KnowledgeSearchResult[]>("/api/knowledge/search", {
        method: "POST",
        body: JSON.stringify({ chatbot_id: chatbotId, query, top_k: 5 }),
      }));
    } catch (err) {
      setSearchError((err as Error).message);
      setResults(null);
    } finally {
      setSearching(false);
    }
  }

  if (bots && bots.length === 0) {
    return (
      <>
        <div className="page-head"><h1>Knowledge Base</h1></div>
        <div className="card empty">
          <div className="empty-icon">📚</div>
          <h3>Create a chatbot first</h3>
          <p>Knowledge documents belong to a chatbot.</p>
          {isAdmin && <Link href="/dashboard/chatbots/new" className="btn btn-primary">Create chatbot</Link>}
        </div>
      </>
    );
  }

  const readyCount = docs.filter((d) => d.status === "ready").length;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Knowledge Base</h1>
          <p className="muted">Upload the documents your chatbot should answer from. Each chatbot only searches its own documents.</p>
        </div>
        <div className="field" style={{ margin: 0, minWidth: 240 }}>
          <label htmlFor="bot">Chatbot</label>
          <select id="bot" className="input" value={chatbotId} onChange={(e) => setChatbotId(e.target.value)}>
            <option value="">All chatbots</option>
            {bots?.map((b) => <option key={b.id} value={b.id}>{b.name}{b.is_active ? "" : " (inactive)"}</option>)}
          </select>
        </div>
      </div>

      {config && !config.embeddings_configured && (
        <div className="form-error">
          AI embeddings are not configured on the server (GEMINI_API_KEY is missing). Uploads will be stored but cannot be processed until it is set.
        </div>
      )}
      {error && <div className="form-error">{error}</div>}

      <div className="grid grid-2" style={{ marginBottom: 18 }}>
        {/* Add knowledge */}
        <div className="card">
          <div className="tabs">
            <button type="button" className={`tab ${mode === "file" ? "tab-active" : ""}`} onClick={() => setMode("file")}>Upload files</button>
            <button type="button" className={`tab ${mode === "text" ? "tab-active" : ""}`} onClick={() => setMode("text")}>Paste text</button>
          </div>

          {!isAdmin ? (
            <p className="muted">Only company admins can add knowledge.</p>
          ) : !chatbotId ? (
            <p className="muted">Select a chatbot above to add knowledge to it.</p>
          ) : mode === "file" ? (
            <>
              <div
                className={`dropzone ${dragOver ? "dropzone-over" : ""}`}
                onClick={() => fileInput.current?.click()}
                onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(e) => { e.preventDefault(); setDragOver(false); uploadFiles(e.dataTransfer.files); }}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") fileInput.current?.click(); }}
              >
                <div className="empty-icon">⬆️</div>
                <b>Drop files here or click to browse</b>
                <div className="muted">PDF, DOCX or TXT · up to {config?.max_upload_mb ?? 10} MB each</div>
                <div className="muted">Adding to: <b>{selectedBot?.name}</b></div>
              </div>
              <input
                ref={fileInput}
                type="file"
                multiple
                hidden
                accept=".pdf,.docx,.txt,.md"
                onChange={(e) => { if (e.target.files) uploadFiles(e.target.files); e.target.value = ""; }}
              />
              {uploads.length > 0 && (
                <div className="upload-list">
                  {uploads.slice(0, 6).map((u) => (
                    <div key={u.name} className="upload-item">
                      <span>{u.name}</span>
                      <span className="muted">
                        {u.state === "uploading" ? "Uploading…" : u.state === "done" ? "Uploaded ✓" : `✕ ${u.message}`}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : (
            <form onSubmit={addText}>
              <div className="field">
                <label>Title</label>
                <input className="input" required minLength={2} maxLength={200} value={textForm.title}
                  onChange={(e) => setTextForm({ ...textForm, title: e.target.value })} placeholder="Return policy FAQ" />
              </div>
              <div className="field">
                <label>Content</label>
                <textarea className="input" rows={8} required minLength={20} maxLength={200000} value={textForm.content}
                  onChange={(e) => setTextForm({ ...textForm, content: e.target.value })}
                  placeholder={"Q: How many days do I have to return an item?\nA: You can return any unused item within 30 days of delivery."} />
              </div>
              <button className="btn btn-primary" disabled={savingText}>{savingText ? "Saving…" : "Add to knowledge"}</button>
            </form>
          )}
        </div>

        {/* Test retrieval */}
        <div className="card">
          <h3>Test knowledge search</h3>
          <p className="muted">Ask a question to see which passages the chatbot would use to answer it.</p>
          {!chatbotId ? (
            <p className="muted">Select a chatbot above.</p>
          ) : (
            <>
              <form onSubmit={search} className="inline-form">
                <input className="input" required minLength={2} maxLength={1000} value={query}
                  onChange={(e) => setQuery(e.target.value)} placeholder="How can I apply for admission?" />
                <button className="btn btn-primary" disabled={searching}>{searching ? "Searching…" : "Search"}</button>
              </form>
              {searchError && <div className="form-error">{searchError}</div>}
              {results && results.length === 0 && (
                <p className="muted">No matching passages. Upload documents that cover this question.</p>
              )}
              <div className="result-list">
                {results?.map((r) => (
                  <div key={r.chunk_id} className="result-item">
                    <div className="result-head">
                      <Link href={`/dashboard/knowledge/${r.document_id}`}>{r.document_title}</Link>
                      <span className="muted">
                        {r.page_number ? `Page ${r.page_number} · ` : ""}match {(r.score * 100).toFixed(0)}%
                      </span>
                    </div>
                    <p className="result-text">{r.content.length > 400 ? r.content.slice(0, 400) + "…" : r.content}</p>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>

      {/* Documents */}
      <div className="card table-wrap">
        <div className="page-head" style={{ marginBottom: 10 }}>
          <h3 style={{ margin: 0 }}>Documents</h3>
          <span className="muted">
            {docs.length} total · {readyCount} ready
            {selectedBot && config ? ` · limit ${config.max_documents_per_chatbot} per chatbot` : ""}
          </span>
        </div>
        <table className="table">
          <thead>
            <tr>
              <th>Document</th>
              {!chatbotId && <th>Chatbot</th>}
              <th>Size</th>
              <th>Status</th>
              <th>Chunks</th>
              <th>Added</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {docs.map((d) => (
              <tr key={d.id}>
                <td>
                  <Link href={`/dashboard/knowledge/${d.id}`}><b>{d.title}</b></Link>
                  <div className="muted">
                    {d.file_type.toUpperCase()}{d.page_count ? ` · ${d.page_count} pages` : ""}
                  </div>
                  {d.status === "failed" && d.error_message && <div className="doc-error">{d.error_message}</div>}
                </td>
                {!chatbotId && <td>{botName[d.chatbot_id] ?? "—"}</td>}
                <td>{formatBytes(d.file_size)}</td>
                <td><DocStatus status={d.status} /></td>
                <td>{d.status === "ready" ? d.chunk_count : "—"}</td>
                <td>{new Date(d.created_at).toLocaleDateString()}</td>
                <td style={{ whiteSpace: "nowrap" }}>
                  {isAdmin && (d.status === "failed" || d.status === "ready") && (
                    <button className="btn btn-outline btn-sm" onClick={() => reprocess(d)}>Reprocess</button>
                  )}{" "}
                  {isAdmin && <button className="btn btn-outline btn-sm" onClick={() => remove(d)}>Delete</button>}
                </td>
              </tr>
            ))}
            {docs.length === 0 && (
              <tr><td colSpan={7} className="muted">No documents yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}

export default function KnowledgePage() {
  return (
    <Suspense fallback={<p>Loading…</p>}>
      <KnowledgeInner />
    </Suspense>
  );
}
