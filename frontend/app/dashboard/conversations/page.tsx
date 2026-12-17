"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import RichText from "@/components/RichText";
import { api, ChatbotListItem, ChatMessage, Conversation, ConversationPage, ReplyStatus } from "@/lib/api";

const PAGE_SIZE = 25;

const STATUS_LABEL: Record<ReplyStatus, string> = {
  answered: "Answered",
  unanswered: "Not in knowledge – fallback sent",
  blocked: "Blocked by AI safety filter",
  error: "AI error – friendly error sent",
};
const CHANNEL_LABEL = { widget: "Website", playground: "Test chat" } as const;

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—");
const clock = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

export default function ConversationsPage() {
  const [bots, setBots] = useState<ChatbotListItem[]>([]);
  const [text, setText] = useState("");
  const [search, setSearch] = useState("");
  const [botId, setBotId] = useState("");
  const [channel, setChannel] = useState("");
  const [days, setDays] = useState("");
  const [unansweredOnly, setUnansweredOnly] = useState(false);

  const [items, setItems] = useState<Conversation[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");

  const [selected, setSelected] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [threadLoading, setThreadLoading] = useState(false);
  const [threadError, setThreadError] = useState("");

  const filtersActive = Boolean(search || botId || channel || days || unansweredOnly);
  const botName = (id: string) => bots.find((b) => b.id === id)?.name ?? "Deleted chatbot";

  useEffect(() => {
    api<ChatbotListItem[]>("/api/chatbots").then(setBots).catch(() => setBots([]));
  }, []);

  // Wait for a pause in typing before searching
  useEffect(() => {
    const t = setTimeout(() => setSearch(text.trim()), 350);
    return () => clearTimeout(t);
  }, [text]);

  const buildQuery = useCallback(
    (offset: number) => {
      const p = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
      if (search) p.set("q", search);
      if (botId) p.set("chatbot_id", botId);
      if (channel) p.set("channel", channel);
      if (days) p.set("days", days);
      if (unansweredOnly) p.set("unanswered_only", "true");
      return `/api/conversations?${p.toString()}`;
    },
    [search, botId, channel, days, unansweredOnly]
  );

  useEffect(() => {
    let live = true;
    setLoading(true);
    setError("");
    api<ConversationPage>(buildQuery(0))
      .then((page) => {
        if (!live) return;
        setItems(page.items);
        setTotal(page.total);
      })
      .catch((e) => live && setError(e.message))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [buildQuery]);

  async function loadMore() {
    setLoadingMore(true);
    try {
      const page = await api<ConversationPage>(buildQuery(items.length));
      setItems((cur) => {
        const seen = new Set(cur.map((c) => c.id));
        return [...cur, ...page.items.filter((c) => !seen.has(c.id))];
      });
      setTotal(page.total);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoadingMore(false);
    }
  }

  useEffect(() => {
    if (!selected) {
      setMessages([]);
      return;
    }
    let live = true;
    setThreadLoading(true);
    setThreadError("");
    api<ChatMessage[]>(`/api/conversations/${selected.id}/messages`)
      .then((m) => live && setMessages(m))
      .catch((e) => live && setThreadError(e.message))
      .finally(() => live && setThreadLoading(false));
    return () => {
      live = false;
    };
  }, [selected]);

  function clearFilters() {
    setText("");
    setSearch("");
    setBotId("");
    setChannel("");
    setDays("");
    setUnansweredOnly(false);
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Conversations</h1>
          <p className="muted">
            {loading ? "Loading…" : `${total.toLocaleString()} conversation${total === 1 ? "" : "s"}${filtersActive ? " match your filters" : ""}`}
          </p>
        </div>
      </div>

      <div className="card filters">
        <input
          className="input"
          type="search"
          placeholder="Search what visitors and the chatbot said…"
          value={text}
          maxLength={100}
          onChange={(e) => setText(e.target.value)}
          aria-label="Search conversations"
        />
        <select className="input" value={botId} onChange={(e) => setBotId(e.target.value)} aria-label="Chatbot">
          <option value="">All chatbots</option>
          {bots.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        </select>
        <select className="input" value={channel} onChange={(e) => setChannel(e.target.value)} aria-label="Where the chat happened">
          <option value="">Website and test chats</option>
          <option value="widget">Website visitors only</option>
          <option value="playground">Test chats only</option>
        </select>
        <select className="input" value={days} onChange={(e) => setDays(e.target.value)} aria-label="Time period">
          <option value="">Any time</option>
          <option value="7">Last 7 days</option>
          <option value="30">Last 30 days</option>
          <option value="90">Last 90 days</option>
        </select>
        <label className="check">
          <input type="checkbox" checked={unansweredOnly} onChange={(e) => setUnansweredOnly(e.target.checked)} />
          Has unanswered
        </label>
      </div>

      {error && <div className="form-error" style={{ marginTop: 14 }}>{error}</div>}

      {!loading && items.length === 0 ? (
        <div className="card empty" style={{ marginTop: 18 }}>
          <div className="empty-icon">💬</div>
          <h3>{filtersActive ? "No conversations match these filters" : "No conversations yet"}</h3>
          <p>
            {filtersActive
              ? "Try a different search word or a longer time period."
              : "Conversations appear here when visitors chat on your website, or when you try a chatbot in its test chat."}
          </p>
          {filtersActive ? (
            <button className="btn btn-outline" onClick={clearFilters}>Clear filters</button>
          ) : (
            bots[0] && <Link className="btn btn-primary" href={`/dashboard/chatbots/${bots[0].id}/playground`}>Open test chat</Link>
          )}
        </div>
      ) : (
        <div className="conv">
          <div className={`card conv-list ${loading ? "is-loading" : ""}`}>
            {items.map((c) => (
              <button
                key={c.id}
                type="button"
                className={`conv-item ${selected?.id === c.id ? "on" : ""}`}
                aria-current={selected?.id === c.id ? "true" : undefined}
                onClick={() => setSelected(c)}
              >
                <div className="conv-title">{c.title || "(empty)"}</div>
                <div className="conv-meta">
                  <span>{botName(c.chatbot_id)}</span>
                  <span className="badge">{CHANNEL_LABEL[c.channel]}</span>
                  {c.unanswered_count > 0 && <span className="badge badge-flag">{c.unanswered_count} unanswered</span>}
                </div>
                <div className="conv-meta">
                  <span>{when(c.last_message_at)}</span>
                  <span>·</span>
                  <span>{c.message_count} messages</span>
                </div>
              </button>
            ))}
            {items.length < total && (
              <button className="btn btn-outline btn-sm btn-block" style={{ marginTop: 8 }} onClick={loadMore} disabled={loadingMore}>
                {loadingMore ? "Loading…" : `Load more (${total - items.length} left)`}
              </button>
            )}
          </div>

          <div className="card thread-card">
            {!selected ? (
              <div className="empty">
                <div className="empty-icon">👈</div>
                <p>Select a conversation to read it.</p>
              </div>
            ) : (
              <>
                <div className="thread-head">
                  <div className="chip-row" style={{ marginBottom: 4 }}>
                    <b>{botName(selected.chatbot_id)}</b>
                    <span className="badge">{CHANNEL_LABEL[selected.channel]}</span>
                    {selected.unanswered_count > 0 && <span className="badge badge-flag">{selected.unanswered_count} unanswered</span>}
                  </div>
                  <div className="muted">
                    Started {when(selected.created_at)} · {selected.message_count} messages · {selected.total_tokens.toLocaleString()} tokens
                    {selected.origin && <> · {selected.origin}</>}
                    {selected.visitor_id && <> · visitor …{selected.visitor_id.slice(-6)}</>}
                  </div>
                  {selected.unanswered_count > 0 && (
                    <div style={{ marginTop: 8 }}>
                      <Link className="btn btn-outline btn-sm" href={`/dashboard/knowledge?chatbot=${selected.chatbot_id}`}>
                        Add the missing knowledge
                      </Link>
                    </div>
                  )}
                </div>

                <div className="thread" aria-live="polite">
                  {threadLoading && <p className="muted">Loading messages…</p>}
                  {threadError && <div className="form-error">{threadError}</div>}
                  {messages.map((m) =>
                    m.role === "user" ? (
                      <div key={m.id} className="pg-row pg-row-user">
                        <div className="pg-bubble pg-user">{m.content}</div>
                        <div className="pg-meta"><span>{clock(m.created_at)}</span></div>
                      </div>
                    ) : (
                      <div key={m.id} className="pg-row">
                        <div className={`pg-bubble pg-bot ${m.status !== "answered" ? "pg-bot-flag" : ""}`}>
                          <RichText text={m.content} />
                        </div>
                        <div className="pg-meta">
                          <span>{clock(m.created_at)}</span>
                          {m.status && m.status !== "answered" && <span className="badge badge-flag">{STATUS_LABEL[m.status]}</span>}
                          {m.total_tokens > 0 && <span>{m.total_tokens.toLocaleString()} tokens</span>}
                          {m.latency_ms != null && <span>{(m.latency_ms / 1000).toFixed(1)}s</span>}
                          {m.model && <span>{m.model}</span>}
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
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}
