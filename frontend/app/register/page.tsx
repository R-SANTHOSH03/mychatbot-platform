"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { useAuth } from "@/lib/auth";

const INDUSTRIES = ["Education", "Travel", "E-commerce", "Healthcare", "Finance", "Other"];

export default function RegisterPage() {
  const { register } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState({
    organization_name: "",
    industry: "Education",
    website: "",
    full_name: "",
    email: "",
    password: "",
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm({ ...form, [k]: e.target.value });

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const payload: Record<string, string> = { ...form };
      if (!payload.website) delete payload.website;
      await register(payload);
      router.push("/dashboard");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-wrap">
      <div className="card auth-card">
        <Link href="/" className="logo">MY<span>CHATBOT</span></Link>
        <h1 style={{ marginTop: 18 }}>Register your company</h1>
        <p>You will be the company admin.</p>
        {error && <div className="form-error">{error}</div>}
        <form onSubmit={onSubmit}>
          <div className="field">
            <label htmlFor="org">Company name</label>
            <input id="org" className="input" required minLength={2} value={form.organization_name} onChange={set("organization_name")} placeholder="ABC Education" />
          </div>
          <div className="field">
            <label htmlFor="industry">Industry</label>
            <select id="industry" className="input" value={form.industry} onChange={set("industry")}>
              {INDUSTRIES.map((i) => <option key={i}>{i}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="website">Website (optional)</label>
            <input id="website" className="input" value={form.website} onChange={set("website")} placeholder="https://abc-education.com" />
          </div>
          <div className="field">
            <label htmlFor="name">Your full name</label>
            <input id="name" className="input" required minLength={2} value={form.full_name} onChange={set("full_name")} />
          </div>
          <div className="field">
            <label htmlFor="email">Work email</label>
            <input id="email" className="input" type="email" required value={form.email} onChange={set("email")} />
          </div>
          <div className="field">
            <label htmlFor="password">Password (min 8 characters)</label>
            <input id="password" className="input" type="password" required minLength={8} value={form.password} onChange={set("password")} />
          </div>
          <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Creating…" : "Create account"}</button>
        </form>
        <div className="auth-links">
          <span className="muted">Already registered?</span>
          <Link href="/login">Log in</Link>
        </div>
      </div>
    </main>
  );
}
