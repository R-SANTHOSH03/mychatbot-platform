"use client";

import { FormEvent, useEffect, useState } from "react";
import { api, AuditLog, Organization } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function SettingsPage() {
  const { user, organization, refresh } = useAuth();
  const isAdmin = user?.role === "org_admin";
  const [form, setForm] = useState({ name: "", industry: "", website: "", contact_email: "" });
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [logs, setLogs] = useState<AuditLog[]>([]);

  useEffect(() => {
    if (organization) {
      setForm({
        name: organization.name,
        industry: organization.industry ?? "",
        website: organization.website ?? "",
        contact_email: organization.contact_email ?? "",
      });
    }
  }, [organization]);

  useEffect(() => {
    if (isAdmin) api<AuditLog[]>("/api/organizations/me/audit-logs").then(setLogs).catch(() => {});
  }, [isAdmin, message]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setMessage("");
    setError("");
    try {
      const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v === "" ? null : v]));
      if (!body.name) delete body.name;
      await api<Organization>("/api/organizations/me", { method: "PUT", body: JSON.stringify(body) });
      await refresh();
      setMessage("Company settings saved.");
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  return (
    <>
      <div className="page-head"><h1>Company Settings</h1></div>
      <div className="grid grid-2">
        <form className="card" onSubmit={onSubmit}>
          <h3>Company profile</h3>
          {!isAdmin && <p className="muted">Only company admins can edit these settings.</p>}
          {message && <div className="form-success">{message}</div>}
          {error && <div className="form-error">{error}</div>}
          <fieldset disabled={!isAdmin} style={{ border: 0, padding: 0, margin: 0 }}>
            <div className="field"><label>Company name</label><input className="input" required minLength={2} value={form.name} onChange={set("name")} /></div>
            <div className="field"><label>Industry</label><input className="input" value={form.industry} onChange={set("industry")} /></div>
            <div className="field"><label>Website</label><input className="input" value={form.website} onChange={set("website")} /></div>
            <div className="field"><label>Contact email</label><input className="input" type="email" value={form.contact_email} onChange={set("contact_email")} /></div>
            {isAdmin && <button className="btn btn-primary">Save changes</button>}
          </fieldset>
        </form>

        {isAdmin && (
          <div className="card">
            <h3>Recent activity</h3>
            <p className="muted">Audit log for your organization only.</p>
            <div className="table-wrap">
              <table className="table">
                <tbody>
                  {logs.map((l) => (
                    <tr key={l.id}>
                      <td>{l.action}</td>
                      <td className="muted">{new Date(l.created_at).toLocaleString()}</td>
                    </tr>
                  ))}
                  {logs.length === 0 && <tr><td className="muted">No activity yet.</td></tr>}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </>
  );
}
