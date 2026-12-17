"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { api, Role, User } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const ROLE_LABEL: Record<Role, string> = {
  super_admin: "Super Admin",
  org_admin: "Admin",
  org_member: "Member",
};

export default function TeamPage() {
  const { user: me } = useAuth();
  const isAdmin = me?.role === "org_admin";
  const [users, setUsers] = useState<User[]>([]);
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ full_name: "", email: "", password: "", role: "org_member" });

  const load = useCallback(() => {
    api<User[]>("/api/users").then(setUsers).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  async function addUser(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api("/api/users", { method: "POST", body: JSON.stringify(form) });
      setForm({ full_name: "", email: "", password: "", role: "org_member" });
      setShowForm(false);
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function update(id: string, data: Partial<User>) {
    setError("");
    try {
      await api(`/api/users/${id}`, { method: "PUT", body: JSON.stringify(data) });
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function remove(u: User) {
    if (!confirm(`Delete ${u.email}?`)) return;
    setError("");
    try {
      await api(`/api/users/${u.id}`, { method: "DELETE" });
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <div className="page-head">
        <h1>Team</h1>
        {isAdmin && (
          <button className="btn btn-primary" onClick={() => setShowForm(!showForm)}>
            {showForm ? "Cancel" : "Add team member"}
          </button>
        )}
      </div>

      {error && <div className="form-error">{error}</div>}

      {showForm && (
        <form className="card" style={{ marginBottom: 18 }} onSubmit={addUser}>
          <div className="grid grid-2">
            <div className="field">
              <label>Full name</label>
              <input className="input" required minLength={2} value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
            </div>
            <div className="field">
              <label>Email</label>
              <input className="input" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            </div>
            <div className="field">
              <label>Temporary password</label>
              <input className="input" type="password" required minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
            </div>
            <div className="field">
              <label>Role</label>
              <select className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
                <option value="org_member">Member</option>
                <option value="org_admin">Admin</option>
              </select>
            </div>
          </div>
          <button className="btn btn-primary">Create user</button>
        </form>
      )}

      <div className="card table-wrap">
        <table className="table">
          <thead>
            <tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Last login</th>{isAdmin && <th></th>}</tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>{u.full_name}{u.id === me?.id && " (you)"}</td>
                <td>{u.email}</td>
                <td>
                  {isAdmin && u.id !== me?.id ? (
                    <select className="input" style={{ width: 120 }} value={u.role} onChange={(e) => update(u.id, { role: e.target.value as Role })}>
                      <option value="org_member">Member</option>
                      <option value="org_admin">Admin</option>
                    </select>
                  ) : ROLE_LABEL[u.role]}
                </td>
                <td><span className={`badge ${u.is_active ? "badge-on" : ""}`}>{u.is_active ? "Active" : "Disabled"}</span></td>
                <td>{u.last_login_at ? new Date(u.last_login_at).toLocaleString() : "—"}</td>
                {isAdmin && (
                  <td style={{ whiteSpace: "nowrap" }}>
                    {u.id !== me?.id && (
                      <>
                        <button className="btn btn-outline btn-sm" onClick={() => update(u.id, { is_active: !u.is_active })}>
                          {u.is_active ? "Disable" : "Enable"}
                        </button>{" "}
                        <button className="btn btn-outline btn-sm" onClick={() => remove(u)}>Delete</button>
                      </>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
