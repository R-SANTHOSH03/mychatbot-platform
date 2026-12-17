"use client";

import { ReactNode, useEffect, useState } from "react";
import Link from "next/link";
import {
  AnalyticsOverview,
  api,
  ChatbotListItem,
  ConversationPage,
  DailyPoint,
  formatCompact,
  formatCount,
  KnowledgeDocument,
  PopularQuestion,
  User,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

type Metric = "conversations" | "questions" | "unanswered" | "tokens";

const METRICS: { key: Metric; label: string }[] = [
  { key: "conversations", label: "Conversations" },
  { key: "questions", label: "Questions" },
  { key: "unanswered", label: "Unanswered" },
  { key: "tokens", label: "AI tokens" },
];
const PERIODS = [7, 30, 90];

/** Axis with 2-5 round gridlines (whole numbers for small counts). */
function niceScale(max: number): { top: number; ticks: number[] } {
  if (max <= 2) return { top: 2, ticks: [0, 1, 2] };
  if (max <= 4) return { top: 4, ticks: [0, 2, 4] };
  const raw = max / 4;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw) as number;
  const top = Math.ceil(max / step) * step;
  const ticks: number[] = [];
  for (let v = 0; v <= top + 1e-9; v += step) ticks.push(v);
  return { top, ticks };
}

function dayLabel(iso: string, long = false) {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString(
    undefined,
    long ? { weekday: "short", month: "short", day: "numeric", year: "numeric", timeZone: "UTC" } : { month: "short", day: "numeric", timeZone: "UTC" }
  );
}

/** Daily bar chart: one hue (theme variable), hover tooltip, peak label, and a table view for exact values. */
function TrendChart({ points }: { points: DailyPoint[] }) {
  const [metric, setMetric] = useState<Metric>("conversations");
  const [view, setView] = useState<"chart" | "table">("chart");
  const [hover, setHover] = useState<number | null>(null);

  const n = points.length;
  const values = points.map((p) => p[metric]);
  const total = values.reduce((a, b) => a + b, 0);
  const peak = Math.max(0, ...values);
  const peakIndex = peak > 0 ? values.indexOf(peak) : -1;
  const { top, ticks } = niceScale(peak);
  const step = Math.max(1, Math.ceil(n / 7));
  const label = METRICS.find((m) => m.key === metric)?.label ?? "";
  const active = hover !== null && hover < n ? hover : null;
  const tip = active !== null ? points[active] : null;
  const summary =
    peakIndex >= 0
      ? `Total ${total.toLocaleString()} · Peak ${peak.toLocaleString()} on ${dayLabel(points[peakIndex].date)}`
      : "No activity in this period";

  return (
    <div className="card">
      <div className="toolbar">
        <div>
          <h3 style={{ margin: 0 }}>{label} per day</h3>
          <p className="muted" style={{ margin: 0 }}>{summary}</p>
        </div>
        <div className="toolbar-group">
          <div className="seg" role="group" aria-label="Measure">
            {METRICS.map((m) => (
              <button key={m.key} type="button" className={metric === m.key ? "on" : ""} aria-pressed={metric === m.key} onClick={() => setMetric(m.key)}>
                {m.label}
              </button>
            ))}
          </div>
          <div className="seg" role="group" aria-label="View">
            {(["chart", "table"] as const).map((v) => (
              <button key={v} type="button" className={view === v ? "on" : ""} aria-pressed={view === v} onClick={() => setView(v)}>
                {v === "chart" ? "Chart" : "Table"}
              </button>
            ))}
          </div>
        </div>
      </div>

      {view === "chart" ? (
        <div className="chart" role="img" aria-label={`${label} per day over the last ${n} days. ${summary}. Use the table view to read every day.`}>
          <div className="chart-y" aria-hidden="true">
            {ticks.map((t) => (
              <span key={t} style={{ bottom: `${(t / top) * 100}%` }}>{formatCompact(t)}</span>
            ))}
          </div>
          <div className="chart-plot" onMouseLeave={() => setHover(null)}>
            {ticks.filter((t) => t > 0).map((t) => (
              <div key={t} className="chart-grid" style={{ bottom: `${(t / top) * 100}%` }} />
            ))}
            <div className="chart-bars">
              {points.map((p, i) => (
                <div key={p.date} className={`chart-col ${active === i ? "chart-col-on" : ""}`} onMouseEnter={() => setHover(i)} onClick={() => setHover(i)}>
                  {values[i] > 0 && <div className="chart-bar" style={{ height: `${(values[i] / top) * 100}%` }} />}
                  {i === peakIndex && <span className="chart-peak" style={{ bottom: `${(values[i] / top) * 100}%` }}>{formatCompact(values[i])}</span>}
                </div>
              ))}
            </div>
            {tip && active !== null && (
              <div className={`chart-tip ${active > n / 2 ? "chart-tip-left" : "chart-tip-right"}`} style={{ left: `${((active + 0.5) / n) * 100}%` }}>
                <b>{dayLabel(tip.date, true)}</b>
                {METRICS.map((m) => (
                  <div key={m.key} className={`chart-tip-row ${m.key === metric ? "chart-tip-sel" : ""}`}>
                    <span>{m.label}</span><b>{tip[m.key].toLocaleString()}</b>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="chart-x" aria-hidden="true">
            {points.map((p, i) =>
              i % step === 0 ? <span key={p.date} style={{ left: `${((i + 0.5) / n) * 100}%` }}>{dayLabel(p.date)}</span> : null
            )}
          </div>
        </div>
      ) : (
        <div className="table-wrap chart-table">
          <table className="table">
            <thead>
              <tr><th>Date</th>{METRICS.map((m) => <th key={m.key}>{m.label}</th>)}</tr>
            </thead>
            <tbody>
              {[...points].reverse().map((p) => (
                <tr key={p.date}>
                  <td>{dayLabel(p.date, true)}</td>
                  {METRICS.map((m) => <td key={m.key}>{p[m.key].toLocaleString()}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function QuestionList({ title, hint, rows, empty, action }: {
  title: string; hint?: string; rows: PopularQuestion[]; empty: string; action?: ReactNode;
}) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return (
    <div className="card">
      <div className="toolbar" style={{ marginBottom: 4 }}>
        <h3 style={{ margin: 0 }}>{title}</h3>
        {rows.length > 0 && action}
      </div>
      {hint && <p className="muted" style={{ marginBottom: 0 }}>{hint}</p>}
      {rows.length === 0 ? (
        <p className="muted" style={{ marginTop: 14 }}>{empty}</p>
      ) : (
        <ol className="rank">
          {rows.map((r) => (
            <li key={r.question} style={{ backgroundSize: `${(r.count / max) * 100}% 100%` }} title={r.question}>
              <span className="rank-text">{r.question}</span>
              <span className="rank-count">{r.count}×</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

const pct = (v: number | null | undefined) => (v == null ? "–" : `${Math.round(v * 100)}%`);
const secs = (ms: number | null | undefined) => (ms == null ? "–" : `${(ms / 1000).toFixed(1)}s`);

export default function DashboardPage() {
  const { user, organization } = useAuth();
  const [team, setTeam] = useState<User[]>([]);
  const [bots, setBots] = useState<ChatbotListItem[]>([]);
  const [docs, setDocs] = useState<KnowledgeDocument[]>([]);
  const [widgetLive, setWidgetLive] = useState(false);

  const [days, setDays] = useState(30);
  const [botFilter, setBotFilter] = useState("");
  const [source, setSource] = useState("");
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [trend, setTrend] = useState<DailyPoint[]>([]);
  const [popular, setPopular] = useState<PopularQuestion[]>([]);
  const [gaps, setGaps] = useState<PopularQuestion[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api<User[]>("/api/users").then(setTeam).catch(() => setTeam([]));
    api<ChatbotListItem[]>("/api/chatbots").then(setBots).catch(() => setBots([]));
    api<KnowledgeDocument[]>("/api/knowledge").then(setDocs).catch(() => setDocs([]));
    api<ConversationPage>("/api/conversations?channel=widget&limit=1").then((p) => setWidgetLive(p.total > 0)).catch(() => {});
  }, []);

  // KPIs + daily trend (depend on period and chatbot)
  useEffect(() => {
    let live = true;
    const qs = `days=${days}${botFilter ? `&chatbot_id=${botFilter}` : ""}`;
    setLoading(true);
    setError("");
    Promise.all([
      api<AnalyticsOverview>(`/api/analytics/overview?${qs}`),
      api<DailyPoint[]>(`/api/analytics/conversations?${qs}`),
    ])
      .then(([o, t]) => {
        if (!live) return;
        setOverview(o);
        setTrend(t);
      })
      .catch((e) => live && setError(e.message))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [days, botFilter]);

  // Question lists (also depend on the chat source)
  useEffect(() => {
    let live = true;
    const qs = `days=${days}&limit=8${botFilter ? `&chatbot_id=${botFilter}` : ""}${source ? `&channel=${source}` : ""}`;
    Promise.all([
      api<PopularQuestion[]>(`/api/analytics/popular-questions?${qs}`),
      api<PopularQuestion[]>(`/api/analytics/popular-questions?${qs}&unanswered_only=true`),
    ])
      .then(([p, u]) => {
        if (!live) return;
        setPopular(p);
        setGaps(u);
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [days, botFilter, source]);

  const o = overview;
  const tiles = [
    {
      label: "Conversations",
      value: o ? formatCount(o.conversations) : "–",
      note: o ? `${o.conversations_by_channel.widget} website · ${o.conversations_by_channel.playground} test` : "",
    },
    { label: "Questions asked", value: o ? formatCount(o.questions) : "–", note: o ? `${o.replies} replies sent` : "" },
    { label: "Answer rate", value: pct(o?.answer_rate), note: o ? `${o.answered} of ${o.replies} answered` : "" },
    {
      label: "Unanswered",
      value: o ? formatCount(o.unanswered) : "–",
      note: o && o.blocked + o.errors > 0 ? `+ ${o.blocked} blocked, ${o.errors} errors` : "knowledge gaps",
    },
    { label: "Avg reply time", value: secs(o?.avg_latency_ms), note: "per AI reply" },
    {
      label: "AI tokens",
      value: o ? formatCount(o.tokens.total) : "–",
      note: o ? `chat ${formatCompact(o.tokens.chat)} · embeddings ${formatCompact(o.tokens.query_embedding + o.tokens.document_embedding)}` : "",
    },
  ];

  const stats = [
    { label: "Total chatbots", value: String(bots.length) },
    { label: "Active chatbots", value: String(bots.filter((b) => b.is_active).length) },
    { label: "Knowledge documents", value: String(docs.length), note: `${docs.filter((d) => d.status === "ready").length} ready` },
    { label: "Team members", value: String(team.length) },
  ];

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Welcome, {user?.full_name.split(" ")[0]}</h1>
          <p className="muted">{organization?.name} · {organization?.industry ?? "—"}</p>
        </div>
        <span className="badge badge-on">{user?.role === "org_admin" ? "Company Admin" : "Team Member"}</span>
      </div>

      {/* ---------- Analytics ---------- */}
      <div className="toolbar">
        <h2 className="section-title">Analytics</h2>
        <div className="toolbar-group">
          <select className="input input-sm" value={botFilter} onChange={(e) => setBotFilter(e.target.value)} aria-label="Chatbot">
            <option value="">All chatbots</option>
            {bots.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
          <div className="seg" role="group" aria-label="Period">
            {PERIODS.map((d) => (
              <button key={d} type="button" className={days === d ? "on" : ""} aria-pressed={days === d} onClick={() => setDays(d)}>
                {d} days
              </button>
            ))}
          </div>
        </div>
      </div>

      {error && <div className="form-error">{error}</div>}

      <div className={`grid grid-auto ${loading ? "is-loading" : ""}`}>
        {tiles.map((t) => (
          <div key={t.label} className="card">
            <div className="stat-value">{t.value}</div>
            <div className="stat-label">{t.label}</div>
            {t.note && <div className="stat-note">{t.note}</div>}
          </div>
        ))}
      </div>

      <div className={`${loading ? "is-loading" : ""}`} style={{ marginTop: 18 }}>
        {trend.length > 0 ? <TrendChart points={trend} /> : <div className="card"><p className="muted" style={{ margin: 0 }}>Loading…</p></div>}
        {o && o.conversations === 0 && !loading && (
          <p className="muted" style={{ marginTop: 10 }}>
            No conversations in this period yet.{" "}
            {bots.length > 0 ? <Link href={`/dashboard/chatbots/${bots[0].id}/playground`}>Try your chatbot</Link> : <Link href="/dashboard/chatbots/new">Create a chatbot</Link>}
            {" "}or add the widget to your website.
          </p>
        )}
      </div>

      <div className="toolbar" style={{ marginTop: 26 }}>
        <h2 className="section-title">What visitors ask</h2>
        <select className="input input-sm" value={source} onChange={(e) => setSource(e.target.value)} aria-label="Chat source">
          <option value="">All chats</option>
          <option value="widget">Website visitors only</option>
          <option value="playground">Test chats only</option>
        </select>
      </div>
      <div className="grid grid-2">
        <QuestionList title="Most asked questions" rows={popular} empty="No questions in this period yet." />
        <QuestionList
          title="Unanswered questions"
          hint="The chatbot could not find these in your knowledge. Add the missing information so it can answer next time."
          rows={gaps}
          empty="Nothing unanswered in this period."
          action={<Link className="btn btn-outline btn-sm" href={botFilter ? `/dashboard/knowledge?chatbot=${botFilter}` : "/dashboard/knowledge"}>Add knowledge</Link>}
        />
      </div>

      <div className="card table-wrap" style={{ marginTop: 18 }}>
        <h3>Usage by chatbot</h3>
        <table className="table">
          <thead>
            <tr><th>Chatbot</th><th>Conversations</th><th>Questions</th><th>Unanswered</th><th>Ready documents</th><th>AI tokens</th></tr>
          </thead>
          <tbody>
            {(o?.per_chatbot ?? []).map((b) => (
              <tr key={b.chatbot_id}>
                <td>
                  <Link href={`/dashboard/chatbots/${b.chatbot_id}`}><b>{b.name}</b></Link>
                  {!b.is_active && <> <span className="badge">Inactive</span></>}
                </td>
                <td>{b.conversations.toLocaleString()}</td>
                <td>{b.questions.toLocaleString()}</td>
                <td>{b.unanswered.toLocaleString()}</td>
                <td>{b.ready_documents}</td>
                <td>{b.tokens.toLocaleString()}</td>
              </tr>
            ))}
            {(o?.per_chatbot ?? []).length === 0 && (
              <tr><td colSpan={6} className="muted">Create a chatbot to see its usage here.</td></tr>
            )}
          </tbody>
        </table>
        <p className="muted" style={{ margin: "10px 0 0" }}>
          Tokens cover chat replies, question search and document processing. Embedding tokens are estimates (about 4 characters per token).
        </p>
      </div>

      {/* ---------- Workspace ---------- */}
      <h2 className="section-title" style={{ marginTop: 32 }}>Workspace</h2>
      <div className="grid grid-4">
        {stats.map((s) => (
          <div key={s.label} className="card">
            <div className="stat-value">{s.value}</div>
            <div className="stat-label">{s.label}{s.note && <> · <i>{s.note}</i></>}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-2" style={{ marginTop: 18 }}>
        <div className="card">
          <h3>Your organization</h3>
          <p><b>Organization ID:</b> {organization?.id}</p>
          <p><b>Slug:</b> {organization?.slug}</p>
          <p><b>Website:</b> {organization?.website || "Not set"}</p>
          <p><b>Status:</b> {organization?.is_active ? "Active" : "Inactive"}</p>
        </div>
        <div className="card">
          <h3>Getting started</h3>
          <p>✅ Company registered</p>
          <p>{bots.length > 0 ? "✅ Chatbot created" : <>⬜ <Link href="/dashboard/chatbots/new">Create your first chatbot</Link></>}</p>
          <p>{bots.some((b) => b.domain_count > 0) ? "✅ Website domain added" : "⬜ Add your website domain"}</p>
          <p>{docs.some((d) => d.status === "ready") ? "✅ Knowledge uploaded" : <>⬜ <Link href="/dashboard/knowledge">Upload knowledge documents</Link></>}</p>
          <p>{bots.length > 0 ? <>💬 <Link href={`/dashboard/chatbots/${bots[0].id}/playground`}>Test your chatbot</Link></> : "⬜ Test your chatbot"}</p>
          <p>{widgetLive ? "✅ Widget is live on your website" : "⬜ Add the widget to your website (embed code is on each chatbot's page)"}</p>
        </div>
      </div>
    </>
  );
}
