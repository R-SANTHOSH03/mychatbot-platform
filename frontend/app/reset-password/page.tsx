"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useState } from "react";
import { api } from "@/lib/api";

function ResetForm() {
  const token = useSearchParams().get("token") || "";
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const res = await api<{ message: string }>("/api/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token, new_password: password }),
      });
      setMessage(res.message);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      {message && <div className="form-success">{message} <Link href="/login">Log in</Link></div>}
      {error && <div className="form-error">{error}</div>}
      {!token && <div className="form-error">Missing reset token. Use the link from your email.</div>}
      <form onSubmit={onSubmit}>
        <div className="field">
          <label htmlFor="password">New password (min 8 characters)</label>
          <input id="password" className="input" type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>
        <button className="btn btn-primary btn-block" disabled={!token}>Update password</button>
      </form>
    </>
  );
}

export default function ResetPasswordPage() {
  return (
    <main className="auth-wrap">
      <div className="card auth-card">
        <Link href="/" className="logo">MY<span>CHATBOT</span></Link>
        <h1 style={{ marginTop: 18 }}>Choose a new password</h1>
        <Suspense fallback={<p>Loading…</p>}>
          <ResetForm />
        </Suspense>
      </div>
    </main>
  );
}
