"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useCallback, useEffect, useState } from "react";
import ChatbotForm from "@/components/ChatbotForm";
import { api, Chatbot, ChatbotDomain, ChatbotSettings, embedCode } from "@/lib/api";
import { useAuth } from "@/lib/auth";

function pickSettings(b: Chatbot): ChatbotSettings {
  const {
    name, description, welcome_message, instructions, language, tone, response_length, temperature,
    fallback_message, strict_knowledge_only, max_history_messages, widget_title, brand_color, text_color,
    position, avatar_url, launcher_text, input_placeholder,
  } = b;
  return {
    name, description, welcome_message, instructions, language, tone, response_length, temperature,
    fallback_message, strict_knowledge_only, max_history_messages, widget_title, brand_color, text_color,
    position, avatar_url, launcher_text, input_placeholder,
  };
}

function ChatbotDetail() {
  const { id } = useParams<{ id: string }>();
  const created = useSearchParams().get("created") === "1";
  const router = useRouter();
  const { user } = useAuth();
  const isAdmin = user?.role === "org_admin";

  const [bot, setBot] = useState<Chatbot | null>(null);
  const [error, setError] = useState("");
  const [domain, setDomain] = useState("");
  const [copied, setCopied] = useState(false);

  const load = useCallback(() => {
    api<Chatbot>(`/api/chatbots/${id}`).then(setBot).catch((e) => setError(e.message));
  }, [id]);
  useEffect(load, [load]);

  async function toggleStatus() {
    if (!bot) return;
    setError("");
    try {
      setBot(await api<Chatbot>(`/api/chatbots/${bot.id}/status`, {
        method: "PATCH", body: JSON.stringify({ is_active: !bot.is_active }),
      }));
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function remove() {
    if (!bot) return;
    if (!confirm(`Delete "${bot.name}"? The widget will stop working on all websites. This cannot be undone.`)) return;
    try {
      await api(`/api/chatbots/${bot.id}`, { method: "DELETE" });
      router.push("/dashboard/chatbots");
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function addDomain(e: FormEvent) {
    e.preventDefault();
    if (!bot) return;
    setError("");
    try {
      await api<ChatbotDomain>(`/api/chatbots/${bot.id}/domains`, { method: "POST", body: JSON.stringify({ domain }) });
      setDomain("");
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function removeDomain(d: ChatbotDomain) {
    if (!bot) return;
    setError("");
    try {
      await api(`/api/chatbots/${bot.id}/domains/${d.id}`, { method: "DELETE" });
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function copyEmbed() {
    if (!bot) return;
    await navigator.clipboard.writeText(embedCode(bot.public_id));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  if (error && !bot) return <div className="form-error">{error}</div>;
  if (!bot) return <p>Loading…</p>;

  return (
    <>
      <div className="page-head">
        <div>
          <Link href="/dashboard/chatbots" className="muted">← Chatbots</Link>
          <h1>{bot.name} <span className={`badge ${bot.is_active ? "badge-on" : ""}`}>{bot.is_active ? "Active" : "Inactive"}</span></h1>
        </div>
        <div className="chip-row">
          <Link href={`/dashboard/chatbots/${bot.id}/playground`} className="btn btn-primary">Test chat</Link>
          {isAdmin && (
            <>
              <button className="btn btn-outline" onClick={toggleStatus}>{bot.is_active ? "Deactivate" : "Activate"}</button>
              <button className="btn btn-outline" onClick={remove}>Delete</button>
            </>
          )}
        </div>
      </div>

      {created && <div className="form-success">Chatbot created. Add your website domains below, then upload its knowledge.</div>}
      {error && <div className="form-error">{error}</div>}

      <div className="grid grid-2" style={{ marginBottom: 18 }}>
        <div className="card">
          <h3>Chatbot ID & embed code</h3>
          <div className="kv"><span>Public chatbot ID</span><code>{bot.public_id}</code></div>
          <p className="muted" style={{ marginTop: 10 }}>
            This ID identifies your chatbot on websites. It is not a password: the platform also checks that the chatbot is active
            and that the website is on your allowed list.
          </p>
          <pre className="code-block">{embedCode(bot.public_id)}</pre>
          <button className="btn btn-outline btn-sm" onClick={copyEmbed}>{copied ? "Copied ✓" : "Copy embed code"}</button>
          <p className="muted" style={{ marginTop: 10 }}>Paste this just before <code>&lt;/body&gt;</code> on every page where the chat should appear. Add the website under <b>Allowed websites</b> first, or the widget will not show.</p>
          <Link href={`/dashboard/knowledge?chatbot=${bot.id}`} className="btn btn-primary btn-sm" style={{ marginTop: 6 }}>Manage knowledge →</Link>
        </div>

        <div className="card">
          <h3>Allowed websites</h3>
          <p className="muted">The widget will only work on these domains. Use <code>*.example.com</code> to allow all subdomains.</p>
          {isAdmin && (
            <form onSubmit={addDomain} className="inline-form">
              <input className="input" required value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="abc-education.com" />
              <button className="btn btn-primary">Add</button>
            </form>
          )}
          <div className="domain-list">
            {bot.domains.length === 0 && <p className="muted">No domains yet. Add at least one before going live.</p>}
            {bot.domains.map((d) => (
              <div key={d.id} className="domain-item">
                <span>🌐 {d.domain}</span>
                {isAdmin && <button className="btn btn-outline btn-sm" onClick={() => removeDomain(d)}>Remove</button>}
              </div>
            ))}
          </div>
        </div>
      </div>

      <h2 className="section-title">Settings</h2>
      <ChatbotForm
        initial={pickSettings(bot)}
        submitLabel="Save changes"
        readOnly={!isAdmin}
        onSubmit={async (s) => {
          setBot(await api<Chatbot>(`/api/chatbots/${bot.id}`, { method: "PUT", body: JSON.stringify(s) }));
        }}
      />
    </>
  );
}

export default function ChatbotDetailPage() {
  return (
    <Suspense fallback={<p>Loading…</p>}>
      <ChatbotDetail />
    </Suspense>
  );
}
