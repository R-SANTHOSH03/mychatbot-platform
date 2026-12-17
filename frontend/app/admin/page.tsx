"use client";

import { useCallback, useEffect, useState } from "react";
import { api, Organization, PlatformUsage } from "@/lib/api";

interface Stats {
  total_organizations: number;
  active_organizations: number;
  total_users: number;
  total_chatbots: number;
  active_chatbots: number;
  total_documents: number;
  failed_documents: number;
  total_chunks: number;
  total_conversations: number;
  total_replies: number;
  unanswered_replies: number;
  failed_replies: number;
  total_tokens: number;
}

export default function AdminPage() {
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [usage, setUsage] = useState<PlatformUsage | null>(null);
  const [days, setDays] = useState(30);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<Organization[]>("/api/admin/organizations").then(setOrgs).catch((e) => setError(e.message));
    api<Stats>("/api/admin/stats").then(setStats).catch(() => {});
  }, []);
  useEffect(load, [load]);

  useEffect(() => {
    let live = true;
    api<PlatformUsage>(`/api/admin/usage?days=${days}`).then((u) => live && setUsage(u)).catch(() => live && setUsage(null));
    return () => {
      live = false;
    };
  }, [days]);

  async function toggle(org: Organization) {
    const action = org.is_active ? "Deactivate" : "Activate";
    if (!confirm(`${action} ${org.name}? ${org.is_active ? "Its users will be blocked from logging in." : ""}`)) return;
    try {
      await api(`/api/admin/organizations/${org.id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !org.is_active }),
      });
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <div className="page-head"><h1>Registered Companies</h1></div>
      {error && <div className="form-error">{error}</div>}

      <div className="grid grid-auto" style={{ marginBottom: 18 }}>
        <div className="card"><div className="stat-value">{stats?.total_organizations ?? "–"}</div><div className="stat-label">Total companies</div></div>
        <div className="card"><div className="stat-value">{stats?.active_organizations ?? "–"}</div><div className="stat-label">Active companies</div></div>
        <div className="card"><div className="stat-value">{stats?.total_users ?? "–"}</div><div className="stat-label">Company users</div></div>
        <div className="card"><div className="stat-value">{stats?.total_chatbots ?? "–"}</div><div className="stat-label">Chatbots ({stats?.active_chatbots ?? 0} active)</div></div>
        <div className="card"><div className="stat-value">{stats?.total_documents ?? "–"}</div><div className="stat-label">Documents ({stats?.failed_documents ?? 0} failed)</div></div>
        <div className="card"><div className="stat-value">{stats?.total_chunks ?? "–"}</div><div className="stat-label">Indexed chunks</div></div>
        <div className="card"><div className="stat-value">{stats?.total_conversations ?? "–"}</div><div className="stat-label">Conversations</div></div>
        <div className="card"><div className="stat-value">{stats?.total_replies ?? "–"}</div><div className="stat-label">AI replies ({stats?.unanswered_replies ?? 0} unanswered, {stats?.failed_replies ?? 0} failed)</div></div>
        <div className="card"><div className="stat-value">{stats ? stats.total_tokens.toLocaleString() : "–"}</div><div className="stat-label">AI tokens used</div></div>
      </div>

      <div className="card table-wrap">
        <table className="table">
          <thead>
            <tr><th>Company</th><th>Industry</th><th>Contact</th><th>Users</th><th>Chatbots</th><th>Registered</th><th>Status</th><th></th></tr>
          </thead>
          <tbody>
            {orgs.map((o) => (
              <tr key={o.id}>
                <td><b>{o.name}</b><div className="muted">{o.slug}</div></td>
                <td>{o.industry ?? "—"}</td>
                <td>{o.contact_email ?? "—"}</td>
                <td>{o.user_count ?? 0}</td>
                <td>{o.chatbot_count ?? 0}</td>
                <td>{new Date(o.created_at).toLocaleDateString()}</td>
                <td><span className={`badge ${o.is_active ? "badge-on" : ""}`}>{o.is_active ? "Active" : "Inactive"}</span></td>
                <td><button className="btn btn-outline btn-sm" onClick={() => toggle(o)}>{o.is_active ? "Deactivate" : "Activate"}</button></td>
              </tr>
            ))}
            {orgs.length === 0 && <tr><td colSpan={8} className="muted">No companies registered yet.</td></tr>}
          </tbody>
        </table>
      </div>

      <div className="toolbar" style={{ marginTop: 28 }}>
        <h2 className="section-title">AI usage by company</h2>
        <div className="seg" role="group" aria-label="Period">
          {[7, 30, 90].map((d) => (
            <button key={d} type="button" className={days === d ? "on" : ""} aria-pressed={days === d} onClick={() => setDays(d)}>
              {d} days
            </button>
          ))}
        </div>
      </div>
      <div className="card table-wrap">
        <table className="table">
          <thead>
            <tr><th>Company</th><th>Conversations</th><th>Questions</th><th>Unanswered</th><th>Chat tokens</th><th>Embedding tokens</th><th>Total tokens</th></tr>
          </thead>
          <tbody>
            {(usage?.organizations ?? []).map((u) => (
              <tr key={u.organization_id}>
                <td><b>{u.name}</b>{!u.is_active && <> <span className="badge">Inactive</span></>}</td>
                <td>{u.conversations.toLocaleString()}</td>
                <td>{u.questions.toLocaleString()}</td>
                <td>{u.unanswered.toLocaleString()}</td>
                <td>{u.tokens_chat.toLocaleString()}</td>
                <td>{u.tokens_embedding.toLocaleString()}</td>
                <td><b>{u.tokens_total.toLocaleString()}</b></td>
              </tr>
            ))}
            {(usage?.organizations ?? []).length === 0 && <tr><td colSpan={7} className="muted">{usage ? "No companies yet." : "Loading usage…"}</td></tr>}
          </tbody>
        </table>
        <p className="muted" style={{ margin: "10px 0 0" }}>
          Counts only: platform admins never see conversation content. Embedding tokens are estimates (about 4 characters per token).
          Prices are not stored; billing will multiply these token counts by the current model rates.
        </p>
      </div>
    </>
  );
}
