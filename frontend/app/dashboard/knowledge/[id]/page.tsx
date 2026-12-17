"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import DocStatus from "@/components/DocStatus";
import { api, DocumentChunk, formatBytes, KnowledgeDocument } from "@/lib/api";

const PAGE = 20;

export default function DocumentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [doc, setDoc] = useState<KnowledgeDocument | null>(null);
  const [chunks, setChunks] = useState<DocumentChunk[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState("");

  const loadDoc = useCallback(() => {
    api<KnowledgeDocument>(`/api/knowledge/${id}`).then(setDoc).catch((e) => setError(e.message));
  }, [id]);

  const loadChunks = useCallback((offset: number) => {
    api<{ total: number; items: DocumentChunk[] }>(`/api/knowledge/${id}/chunks?offset=${offset}&limit=${PAGE}`)
      .then((page) => {
        setTotal(page.total);
        setChunks((prev) => (offset === 0 ? page.items : [...prev, ...page.items]));
      })
      .catch((e) => setError(e.message));
  }, [id]);

  useEffect(loadDoc, [loadDoc]);

  // Poll while processing; load chunks once ready
  useEffect(() => {
    if (!doc) return;
    if (doc.status === "pending" || doc.status === "processing") {
      const t = setTimeout(loadDoc, 3000);
      return () => clearTimeout(t);
    }
    loadChunks(0);
  }, [doc, loadDoc, loadChunks]);

  if (error && !doc) return <div className="form-error">{error}</div>;
  if (!doc) return <p>Loading…</p>;

  return (
    <>
      <div className="page-head">
        <div>
          <Link href={`/dashboard/knowledge?chatbot=${doc.chatbot_id}`} className="muted">← Knowledge Base</Link>
          <h1>{doc.title} <DocStatus status={doc.status} /></h1>
        </div>
      </div>

      {doc.status === "failed" && <div className="form-error">{doc.error_message}</div>}

      <div className="grid grid-4" style={{ marginBottom: 18 }}>
        <div className="card"><div className="stat-value">{doc.chunk_count}</div><div className="stat-label">Searchable chunks</div></div>
        <div className="card"><div className="stat-value">{doc.page_count ?? "—"}</div><div className="stat-label">Pages</div></div>
        <div className="card"><div className="stat-value">{doc.char_count.toLocaleString()}</div><div className="stat-label">Characters</div></div>
        <div className="card"><div className="stat-value">~{doc.token_estimate.toLocaleString()}</div><div className="stat-label">Estimated tokens</div></div>
      </div>

      <div className="card" style={{ marginBottom: 18 }}>
        <div className="kv"><span>File</span><b>{doc.original_filename}</b></div>
        <div className="kv"><span>Type / size</span><b>{doc.file_type.toUpperCase()} · {formatBytes(doc.file_size)}</b></div>
        <div className="kv"><span>Embedding model</span><b>{doc.embedding_model ?? "—"}</b></div>
        <div className="kv"><span>Uploaded</span><b>{new Date(doc.created_at).toLocaleString()}</b></div>
        <div className="kv"><span>Processed</span><b>{doc.processed_at ? new Date(doc.processed_at).toLocaleString() : "—"}</b></div>
      </div>

      <h2 className="section-title">Extracted chunks</h2>
      <p className="muted">This is the exact text the chatbot searches. If something looks wrong here, fix the source file and re-upload it.</p>
      <div className="chunk-list">
        {chunks.map((c) => (
          <div key={c.id} className="card chunk">
            <div className="chunk-head">
              <b>#{c.chunk_index + 1}</b>
              <span className="muted">{c.page_number ? `Page ${c.page_number} · ` : ""}{c.char_count} chars</span>
            </div>
            <p className="chunk-text">{c.content}</p>
          </div>
        ))}
        {doc.status === "ready" && chunks.length === 0 && <p className="muted">No chunks.</p>}
      </div>
      {chunks.length < total && (
        <button className="btn btn-outline" style={{ marginTop: 12 }} onClick={() => loadChunks(chunks.length)}>
          Load more ({total - chunks.length} remaining)
        </button>
      )}
    </>
  );
}
