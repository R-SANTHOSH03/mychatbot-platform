"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import RichText from "@/components/RichText";
import { api, Chatbot, ChatMessage, ChatTurn, KnowledgeDocument, PlaygroundConfig, ReplyStatus } from "@/lib/api";

const STATUS_LABEL: Record<ReplyStatus, string> = {
  answered: "Answered",
  unanswered: "Not in knowledge – fallback sent",
  blocked: "Blocked by AI safety filter",
  error: "AI error – friendly error sent",
};

const TRY_ASKING = [
  "Hi!",
  "How can I contact you?",
  "What are your fees or prices?",
  "What is the capital of France?",
];

export default function PlaygroundPage() {
  const { id } = useParams<{ id: string }>();
  const storageKey = `mychatbot:playground:${id}`;

  const [bot, setBot] = useState<Chatbot | null>(null);
  const [config, setConfig] = useState<PlaygroundConfig | null>(null);
  const [readyDocs, setReadyDocs] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api<Chatbot>(`/api/chatbots/${id}`).then(setBot).catch((e) => setError(e.message));
    api<PlaygroundConfig>("/api/playground/config").then(setConfig).catch(() => {});
    api<KnowledgeDocument[]>(`/api/knowledge?chatbot_id=${id}`)
      .then((docs) => setReadyDocs(docs.filter((d) => d.status === "ready").length))
      .catch(() => {});
    const saved = sessionStorage.getItem(storageKey);
    if (saved) {
      api<ChatMessage[]>(`/api/conversations/${saved}/messages`)
        .then((msgs) => {
          setConversationId(saved);
          setMessages(msgs);
        })
        .catch(() => sessionStorage.removeItem(storageKey));
    }
  }, [id, storageKey]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  async function send(text: string) {
    const message = text.trim();
    if (!message || sending) return;
    setInput("");
    setError("");
    setSending(true);
    const tempId = `pending-${Date.now()}`;
    const pending = { id: tempId, role: "user", content: message, status: null, sources: null } as ChatMessage;
    setMessages((m) => [...m, pending]);
    try {
      const turn = await api<ChatTurn>("/api/playground/chat", {
        method: "POST",
        body: JSON.stringify({ chatbot_id: id, message, conversation_id: conversationId }),
      });
      setConversationId(turn.conversation_id);
      sessionStorage.setItem(storageKey, turn.conversation_id);
      setMessages((m) => [...m.filter((x) => x.id !== tempId), turn.user_message, turn.reply]);
    } catch (err) {
      setMessages((m) => m.filter((x) => x.id !== tempId));
      setInput(message);
      setError((err as Error).message);
    } finally {
      setSending(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    send(input);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send(input);
    }
  }

  function newConversation() {
    setMessages([]);
    setConversationId(null);
    setError("");
    sessionStorage.removeItem(storageKey);
  }

  if (error && !bot) return <div className="form-error">{error}</div>;
  if (!bot) return <p>Loading…</p>;

  const brand = { background: bot.brand_color, color: bot.text_color };
  const replies = messages.filter((m) => m.role === "assistant");
  const tokens = replies.reduce((sum, m) => sum + (m.total_tokens || 0), 0);
  const unanswered = replies.filter((m) => m.status === "unanswered").length;

  return (
    <>
      <div className="page-head">
        <div>
          <Link href={`/dashboard/chatbots/${bot.id}`} className="muted">← {bot.name}</Link>
          <h1>Test chat</h1>
        </div>
        <div className="chip-row">
          <button className="btn btn-outline" onClick={newConversation}>New conversation</button>
          <Link href={`/dashboard/knowledge?chatbot=${bot.id}`} className="btn btn-outline">Knowledge</Link>
        </div>
      </div>

      {config && !config.ai_configured && (
        <div className="form-error">AI is not configured on the server (GEMINI_API_KEY is missing). Replies will show an error.</div>
      )}
      {!bot.is_active && (
        <div className="form-success">This chatbot is inactive. Website visitors can&apos;t use it, but you can still test it here.</div>
      )}
      {readyDocs === 0 && (
        <div className="form-success">
          This chatbot has no ready knowledge yet, so most questions will get the fallback message.{" "}
          <Link href={`/dashboard/knowledge?chatbot=${bot.id}`}>Upload documents</Link>
        </div>
      )}

      <div className="pg">
        <div className="card pg-chat">
          <div className="pg-head" style={brand}>
            {bot.avatar_url ? <img src={bot.avatar_url} alt="" className="wp-avatar" /> : <span className="wp-avatar wp-avatar-empty">🤖</span>}
            <b>{bot.widget_title || bot.name}</b>
            <span className="pg-tag">Test mode</span>
          </div>

          <div className="pg-messages" aria-live="polite">
            <div className="pg-row">
              <div className="pg-bubble pg-bot"><RichText text={bot.welcome_message} /></div>
            </div>

            {messages.map((m) =>
              m.role === "user" ? (
                <div key={m.id} className="pg-row pg-row-user">
                  <div className="pg-bubble pg-user" style={brand}>{m.content}</div>
                </div>
              ) : (
                <div key={m.id} className="pg-row">
                  <div className={`pg-bubble pg-bot ${m.status !== "answered" ? "pg-bot-flag" : ""}`}>
                    <RichText text={m.content} />
                  </div>
                  <div className="pg-meta">
                    {m.status && m.status !== "answered" && <span className="badge">{STATUS_LABEL[m.status]}</span>}
                    {m.total_tokens > 0 && <span>{m.total_tokens.toLocaleString()} tokens</span>}
                    {m.latency_ms != null && <span>{(m.latency_ms / 1000).toFixed(1)}s</span>}
                    {m.error_code && <span>code: {m.error_code}</span>}
                  </div>
                  {m.sources && m.sources.length > 0 && (
                    <details className="pg-sources">
                      <summary>Knowledge used ({m.sources.length})</summary>
                      {m.sources.map((s) => (
                        <div key={s.document_id} className="pg-source">
                          <Link href={`/dashboard/knowledge/${s.document_id}`}>{s.title}</Link>
                          <span className="muted">
                            {s.pages.length ? `p. ${s.pages.join(", ")} · ` : ""}match {(s.score * 100).toFixed(0)}%
                          </span>
                        </div>
                      ))}
                    </details>
                  )}
                </div>
              )
            )}

            {sending && (
              <div className="pg-row">
                <div className="pg-bubble pg-bot pg-typing" aria-label="Chatbot is typing">
                  <span /><span /><span />
                </div>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {error && <div className="form-error pg-error">{error}</div>}

          <form className="pg-input" onSubmit={onSubmit}>
            <textarea
              className="input"
              rows={2}
              value={input}
              maxLength={config?.max_message_chars ?? 2000}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder={bot.input_placeholder}
              disabled={sending}
            />
            <button className="btn btn-primary" disabled={sending || !input.trim()}>Send</button>
          </form>
          <div className="pg-hint muted">Enter to send · Shift+Enter for a new line</div>
        </div>

        <aside className="pg-side">
          <div className="card">
            <h3>This conversation</h3>
            <div className="kv"><span>Replies</span><b>{replies.length}</b></div>
            <div className="kv"><span>Not answered</span><b>{unanswered}</b></div>
            <div className="kv"><span>AI tokens used</span><b>{tokens.toLocaleString()}</b></div>
            <div className="kv"><span>Model</span><b>{config?.chat_model ?? "—"}</b></div>
            <div className="kv"><span>Ready documents</span><b>{readyDocs ?? "—"}</b></div>
          </div>
          <div className="card">
            <h3>Try asking</h3>
            <p className="muted">The last one checks that the bot stays on-topic.</p>
            <div className="pg-suggest">
              {TRY_ASKING.map((q) => (
                <button key={q} type="button" className="btn btn-outline btn-sm" disabled={sending} onClick={() => send(q)}>{q}</button>
              ))}
            </div>
          </div>
          <div className="card">
            <h3>How replies work</h3>
            <p className="muted">
              1. Your question is searched in <b>this chatbot&apos;s</b> documents only. 2. The best passages, your instructions and
              recent messages go to Gemini. 3. If the answer isn&apos;t in the knowledge, the fallback message is sent and the question
              is marked unanswered.
            </p>
          </div>
        </aside>
      </div>
    </>
  );
}
