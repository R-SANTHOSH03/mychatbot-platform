"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, ChatbotListItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function ChatbotsPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "org_admin";
  const [bots, setBots] = useState<ChatbotListItem[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<ChatbotListItem[]>("/api/chatbots").then(setBots).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  async function toggle(b: ChatbotListItem) {
    setError("");
    try {
      await api(`/api/chatbots/${b.id}/status`, { method: "PATCH", body: JSON.stringify({ is_active: !b.is_active }) });
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Chatbots</h1>
          <p className="muted">Each chatbot has its own instructions, appearance, allowed websites and knowledge.</p>
        </div>
        {isAdmin && <Link href="/dashboard/chatbots/new" className="btn btn-primary">+ New chatbot</Link>}
      </div>

      {error && <div className="form-error">{error}</div>}

      {bots && bots.length === 0 && (
        <div className="card empty">
          <div className="empty-icon">🤖</div>
          <h3>No chatbots yet</h3>
          <p>Create your first chatbot to get a unique chatbot ID for your website.</p>
          {isAdmin && <Link href="/dashboard/chatbots/new" className="btn btn-primary">Create chatbot</Link>}
        </div>
      )}

      <div className="bot-grid">
        {bots?.map((b) => (
          <div key={b.id} className="card bot-card">
            <div className="bot-card-head">
              <span className="bot-dot" style={{ background: b.brand_color }} />
              <h3>{b.name}</h3>
              <span className={`badge ${b.is_active ? "badge-on" : ""}`}>{b.is_active ? "Active" : "Inactive"}</span>
            </div>
            <p>{b.description || "No description"}</p>
            <div className="kv"><span>Chatbot ID</span><code>{b.public_id}</code></div>
            <div className="kv"><span>Allowed websites</span><b>{b.domain_count}</b></div>
            <div className="kv"><span>Language</span><b>{b.language.toUpperCase()}</b></div>
            <div className="bot-actions">
              <Link href={`/dashboard/chatbots/${b.id}`} className="btn btn-outline btn-sm">{isAdmin ? "Configure" : "View"}</Link>
              <Link href={`/dashboard/chatbots/${b.id}/playground`} className="btn btn-outline btn-sm">Test chat</Link>
              {isAdmin && (
                <button className="btn btn-outline btn-sm" onClick={() => toggle(b)}>
                  {b.is_active ? "Deactivate" : "Activate"}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </>
  );
}
