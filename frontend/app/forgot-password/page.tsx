"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { api } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const res = await api<{ message: string }>("/api/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setMessage(res.message);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <main className="auth-wrap">
      <div className="card auth-card">
        <Link href="/" className="logo">MY<span>CHATBOT</span></Link>
        <h1 style={{ marginTop: 18 }}>Reset your password</h1>
        <p>Enter your email and we&apos;ll send you a reset link.</p>
        {message && <div className="form-success">{message}</div>}
        {error && <div className="form-error">{error}</div>}
        <form onSubmit={onSubmit}>
          <div className="field">
            <label htmlFor="email">Email</label>
            <input id="email" className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <button className="btn btn-primary btn-block">Send reset link</button>
        </form>
        <div className="auth-links"><Link href="/login">Back to login</Link></div>
      </div>
    </main>
  );
}
