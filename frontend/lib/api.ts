export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TOKEN_KEY = "mychatbot_token";

export type Role = "super_admin" | "org_admin" | "org_member";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  organization_id: string | null;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface Organization {
  id: string;
  name: string;
  slug: string;
  industry: string | null;
  website: string | null;
  contact_email: string | null;
  is_active: boolean;
  created_at: string;
  user_count?: number;
  chatbot_count?: number;
}

export interface ChatbotSettings {
  name: string;
  description: string | null;
  welcome_message: string;
  instructions: string;
  language: string;
  tone: "professional" | "friendly" | "concise" | "formal";
  response_length: "short" | "medium" | "long";
  temperature: number;
  fallback_message: string;
  strict_knowledge_only: boolean;
  max_history_messages: number;
  widget_title: string;
  brand_color: string;
  text_color: string;
  position: "bottom-right" | "bottom-left";
  avatar_url: string | null;
  launcher_text: string;
  input_placeholder: string;
}

export interface ChatbotDomain {
  id: string;
  domain: string;
  created_at: string;
}

export interface Chatbot extends ChatbotSettings {
  id: string;
  public_id: string;
  organization_id: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  domains: ChatbotDomain[];
}

export interface ChatbotListItem {
  id: string;
  public_id: string;
  name: string;
  description: string | null;
  language: string;
  is_active: boolean;
  brand_color: string;
  created_at: string;
  updated_at: string;
  domain_count: number;
}

export type DocumentStatus = "pending" | "processing" | "ready" | "failed";

export interface KnowledgeDocument {
  id: string;
  chatbot_id: string;
  title: string;
  original_filename: string;
  file_type: "pdf" | "docx" | "txt" | "text";
  file_size: number;
  status: DocumentStatus;
  error_message: string | null;
  page_count: number | null;
  char_count: number;
  chunk_count: number;
  token_estimate: number;
  embedding_model: string | null;
  processed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentChunk {
  id: string;
  chunk_index: number;
  page_number: number | null;
  content: string;
  char_count: number;
}

export interface KnowledgeSearchResult {
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_number: number | null;
  chunk_index: number;
  score: number;
  content: string;
}

export interface KnowledgeConfig {
  embeddings_configured: boolean;
  embedding_model: string;
  max_upload_mb: number;
  max_documents_per_chatbot: number;
  allowed_extensions: string[];
}

export type ReplyStatus = "answered" | "unanswered" | "blocked" | "error";

export interface ChatSource {
  document_id: string;
  title: string;
  pages: number[];
  score: number;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  status: ReplyStatus | null;
  sources: ChatSource[] | null;
  model: string | null;
  input_tokens: number;
  output_tokens: number;
  thinking_tokens: number;
  total_tokens: number;
  latency_ms: number | null;
  context_chunks: number;
  error_code: string | null;
  created_at: string;
}

export interface ChatTurn {
  conversation_id: string;
  user_message: ChatMessage;
  reply: ChatMessage;
}

export interface PlaygroundConfig {
  ai_configured: boolean;
  chat_model: string;
  max_message_chars: number;
}

export interface Conversation {
  id: string;
  chatbot_id: string;
  channel: "widget" | "playground";
  title: string;
  user_id: string | null;
  visitor_id: string | null;
  origin: string | null;
  message_count: number;
  unanswered_count: number;
  total_tokens: number;
  last_message_at: string | null;
  created_at: string;
}

export interface ConversationPage {
  items: Conversation[];
  total: number;
}

// ---------- Analytics (Phase 6) ----------

export interface ChatbotUsage {
  chatbot_id: string;
  name: string;
  is_active: boolean;
  conversations: number;
  questions: number;
  unanswered: number;
  tokens: number;
  ready_documents: number;
}

export interface AnalyticsOverview {
  period_days: number;
  conversations: number;
  conversations_by_channel: { widget: number; playground: number };
  questions: number;
  replies: number;
  answered: number;
  unanswered: number;
  blocked: number;
  errors: number;
  answer_rate: number | null;
  avg_latency_ms: number | null;
  tokens: { chat: number; query_embedding: number; document_embedding: number; total: number };
  chatbots: { total: number; active: number };
  documents: { total: number; ready: number; processing: number; failed: number; chunks: number };
  per_chatbot: ChatbotUsage[];
}

export interface DailyPoint {
  date: string; // YYYY-MM-DD (UTC)
  conversations: number;
  questions: number;
  unanswered: number;
  tokens: number;
}

export interface PopularQuestion {
  question: string;
  count: number;
  last_asked_at: string;
}

export interface PlatformUsage {
  period_days: number;
  organizations: {
    organization_id: string;
    name: string;
    is_active: boolean;
    conversations: number;
    questions: number;
    unanswered: number;
    tokens_chat: number;
    tokens_embedding: number;
    tokens_total: number;
  }[];
}

const compactNumber = new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 });

/** 1,234 for small numbers, 12K / 3.4M for big ones (keeps stat tiles from overflowing). */
export function formatCount(n: number) {
  return n >= 100_000 ? compactNumber.format(n) : n.toLocaleString();
}

export function formatCompact(n: number) {
  return compactNumber.format(n);
}

/** Multipart upload (browser sets the multipart Content-Type boundary itself). */
export async function apiUpload<T>(path: string, form: FormData): Promise<T> {
  const token = tokenStore.get();
  const res = await fetch(`${API_URL}${path}`, {
    method: "POST",
    body: form,
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    let message = `Upload failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") message = data.detail;
    } catch {}
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

export function formatBytes(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

/** widget.js is served by this Next.js app (app/widget.js/route.ts). */
export function widgetScriptUrl() {
  const base = process.env.NEXT_PUBLIC_APP_URL || (typeof window !== "undefined" ? window.location.origin : "");
  return `${base.replace(/\/$/, "")}/widget.js`;
}

export function embedCode(publicId: string) {
  return `<script\n  src="${widgetScriptUrl()}"\n  data-chatbot-id="${publicId}"\n  defer>\n</script>`;
}

export interface AuditLog {
  id: string;
  action: string;
  target_type: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
}

export const tokenStore = {
  get: () => {
    if (typeof window === "undefined") return null;
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null; // storage blocked (e.g. inside a third-party iframe)
    }
  },
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = tokenStore.get();
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") message = data.detail;
      else if (Array.isArray(data.detail)) message = data.detail.map((d: { msg: string }) => d.msg).join(", ");
    } catch {}
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}
