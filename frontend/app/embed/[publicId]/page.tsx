"use client";

/**
 * Chat UI shown inside the website widget iframe. It receives a short-lived session token from
 * widget.js (via postMessage) and talks only to the public /api/widget endpoints.
 */

import { useParams } from "next/navigation";
import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import RichText from "@/components/RichText";
import { API_URL } from "@/lib/api";

interface WidgetConfig {
  public_id: string;
  name: string;
  welcome_message: string;
  brand_color: string;
  text_color: string;
  position: string;
  launcher_text: string;
  input_placeholder: string;
  avatar_url: string | null;
  language: string;
}

interface WidgetMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  status: string | null;
}

const toParent = (data: object) => window.parent?.postMessage(data, "*"); // never contains secrets

export default function EmbedChatPage() {
  const { publicId } = useParams<{ publicId: string }>();
  const [config, setConfig] = useState<WidgetConfig | null>(null);
  const [visitorId, setVisitorId] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<WidgetMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const token = useRef<string | null>(null);
  const restored = useRef(false);
  const endRef = useRef<HTMLDivElement>(null);

  const storageKey = visitorId ? `mychatbot:conversation:${publicId}:${visitorId}` : null;
  const store = {
    get: () => { try { return storageKey ? localStorage.getItem(storageKey) : null; } catch { return null; } },
    set: (v: string) => { try { if (storageKey) localStorage.setItem(storageKey, v); } catch {} },
    clear: () => { try { if (storageKey) localStorage.removeItem(storageKey); } catch {} },
  };

  // Session arrives from widget.js on the host page
  useEffect(() => {
    function onMessage(event: MessageEvent) {
      if (event.source !== window.parent || !event.data || typeof event.data !== "object") return;
      if (event.data.type === "mychatbot:init") {
        token.current = event.data.token;
        setConfig(event.data.config);
        setVisitorId(event.data.visitorId);
        setError("");
      } else if (event.data.type === "mychatbot:error") {
        setError(event.data.message || "Chat is not available on this website.");
      }
    }
    window.addEventListener("message", onMessage);
    toParent({ type: "mychatbot:ready" });
    return () => window.removeEventListener("message", onMessage);
  }, []);

  // Restore this visitor's conversation after a page change
  useEffect(() => {
    if (!storageKey || !token.current || restored.current) return;
    restored.current = true;
    const saved = store.get();
    if (!saved) return;
    fetch(`${API_URL}/api/widget/messages?conversation_id=${encodeURIComponent(saved)}`, {
      headers: { Authorization: `Bearer ${token.current}` },
    })
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((msgs: WidgetMessage[]) => {
        setConversationId(saved);
        setMessages(msgs);
      })
      .catch(() => store.clear());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [storageKey]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  async function send(text: string) {
    const message = text.trim();
    if (!message || sending || !token.current) return;
    setInput("");
    setError("");
    setSending(true);
    const tempId = `pending-${Date.now()}`;
    setMessages((m) => [...m, { id: tempId, role: "user", content: message, status: null }]);
    try {
      const res = await fetch(`${API_URL}/api/widget/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token.current}` },
        body: JSON.stringify({ message, conversation_id: conversationId }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401) {
        toParent({ type: "mychatbot:refresh" });
        throw new Error("Your chat session expired. Please send your message again.");
      }
      if (res.status === 404 && conversationId) {
        setConversationId(null);
        store.clear();
        throw new Error("This conversation has ended. Please send your message again to start a new one.");
      }
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");
      setConversationId(data.conversation_id);
      store.set(data.conversation_id);
      setMessages((m) => [...m, data.reply]);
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

  if (!config) {
    return (
      <div className="wg wg-center">
        {error ? <p className="wg-error">{error}</p> : <div className="pg-typing" aria-label="Loading"><span /><span /><span /></div>}
      </div>
    );
  }

  const brand = { background: config.brand_color, color: config.text_color };

  return (
    <div className="wg">
      <header className="wg-head" style={brand}>
        {config.avatar_url ? <img src={config.avatar_url} alt="" className="wp-avatar" /> : <span className="wp-avatar wp-avatar-empty">🤖</span>}
        <b className="wg-title">{config.name}</b>
        <button type="button" className="wg-close" style={{ color: config.text_color }} aria-label="Close chat"
          onClick={() => toParent({ type: "mychatbot:close" })}>✕</button>
      </header>

      <div className="wg-messages" aria-live="polite">
        <div className="pg-row">
          <div className="pg-bubble pg-bot"><RichText text={config.welcome_message} /></div>
        </div>
        {messages.map((m) =>
          m.role === "user" ? (
            <div key={m.id} className="pg-row pg-row-user">
              <div className="pg-bubble pg-user" style={brand}>{m.content}</div>
            </div>
          ) : (
            <div key={m.id} className="pg-row">
              <div className="pg-bubble pg-bot"><RichText text={m.content} /></div>
            </div>
          )
        )}
        {sending && (
          <div className="pg-row">
            <div className="pg-bubble pg-bot pg-typing" aria-label="Typing"><span /><span /><span /></div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      {error && <div className="wg-error">{error}</div>}

      <form className="wg-input" onSubmit={onSubmit}>
        <textarea
          rows={1}
          value={input}
          maxLength={2000}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={config.input_placeholder}
          aria-label="Your message"
        />
        <button className="wg-send" style={brand} disabled={sending || !input.trim()} aria-label="Send">➤</button>
      </form>
      <div className="wg-foot">Powered by MYCHATBOT</div>
    </div>
  );
}
