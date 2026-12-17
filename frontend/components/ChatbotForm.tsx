"use client";

import { FormEvent, useState } from "react";
import { ChatbotSettings } from "@/lib/api";
import WidgetPreview from "./WidgetPreview";

export const DEFAULT_SETTINGS: ChatbotSettings = {
  name: "",
  description: null,
  welcome_message: "Hi! 👋 How can I help you today?",
  instructions: "",
  language: "en",
  tone: "professional",
  response_length: "medium",
  temperature: 0.3,
  fallback_message: "Sorry, I don't have that information. Please contact our team for help.",
  strict_knowledge_only: true,
  max_history_messages: 6,
  widget_title: "",
  brand_color: "#E5D18D",
  text_color: "#34312B",
  position: "bottom-right",
  avatar_url: null,
  launcher_text: "Chat with us",
  input_placeholder: "Type your question…",
};

const LANGUAGES: [string, string][] = [
  ["en", "English"], ["hi", "Hindi"], ["ta", "Tamil"], ["te", "Telugu"], ["kn", "Kannada"],
  ["ml", "Malayalam"], ["mr", "Marathi"], ["bn", "Bengali"], ["gu", "Gujarati"], ["auto", "Auto-detect (reply in visitor's language)"],
];

const TEMPLATES: { label: string; instructions: string }[] = [
  {
    label: "Education",
    instructions:
      "You are the admissions assistant for our school. Answer questions about courses, admissions, fees, timetables and school policies using only the provided knowledge. Be warm and clear. If a parent asks something you don't know, suggest contacting the admissions office.",
  },
  {
    label: "Travel",
    instructions:
      "You are a travel assistant for our agency. Help visitors with tour packages, destinations, hotels, visas and cancellation policies using only the provided knowledge. Never confirm bookings or prices that are not in the knowledge base.",
  },
  {
    label: "E-commerce",
    instructions:
      "You are a shopping assistant for our online store. Answer questions about products, sizes, shipping, payments and returns using only the provided knowledge. Do not invent stock levels, discounts or delivery dates.",
  },
];

type Tab = "general" | "behavior" | "appearance";

export default function ChatbotForm({
  initial,
  submitLabel,
  readOnly = false,
  onSubmit,
}: {
  initial: ChatbotSettings;
  submitLabel: string;
  readOnly?: boolean;
  onSubmit: (s: ChatbotSettings) => Promise<void>;
}) {
  const [s, setS] = useState<ChatbotSettings>(initial);
  const [tab, setTab] = useState<Tab>("general");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  const set = <K extends keyof ChatbotSettings>(k: K, v: ChatbotSettings[K]) => {
    setSaved(false);
    setS((prev) => ({ ...prev, [k]: v }));
  };
  const text = (k: keyof ChatbotSettings) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    set(k, e.target.value as never);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await onSubmit({
        ...s,
        widget_title: s.widget_title.trim() || s.name,
        description: s.description?.trim() || null,
        avatar_url: s.avatar_url?.trim() || null,
      });
      setSaved(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="builder">
      <form className="card" onSubmit={submit}>
        <div className="tabs">
          {(["general", "behavior", "appearance"] as Tab[]).map((t) => (
            <button type="button" key={t} className={`tab ${tab === t ? "tab-active" : ""}`} onClick={() => setTab(t)}>
              {t === "general" ? "General" : t === "behavior" ? "Response behavior" : "Appearance"}
            </button>
          ))}
        </div>

        {error && <div className="form-error">{error}</div>}
        {saved && <div className="form-success">Saved.</div>}

        <fieldset disabled={readOnly || busy} className="plain-fieldset">
          {tab === "general" && (
            <>
              <div className="field">
                <label>Chatbot name *</label>
                <input className="input" required minLength={2} maxLength={120} value={s.name} onChange={text("name")} placeholder="Admissions Assistant" />
              </div>
              <div className="field">
                <label>Description (internal)</label>
                <input className="input" maxLength={500} value={s.description ?? ""} onChange={text("description")} placeholder="Answers admission and fee questions on our main site" />
              </div>
              <div className="field">
                <label>Welcome message *</label>
                <input className="input" required maxLength={500} value={s.welcome_message} onChange={text("welcome_message")} />
              </div>
              <div className="field">
                <label>Language</label>
                <select className="input" value={s.language} onChange={text("language")}>
                  {LANGUAGES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                </select>
              </div>
              <div className="field">
                <label>Instructions for the AI</label>
                <div className="chip-row">
                  <span className="muted">Start from a template:</span>
                  {TEMPLATES.map((t) => (
                    <button type="button" key={t.label} className="btn btn-outline btn-sm" onClick={() => set("instructions", t.instructions)}>
                      {t.label}
                    </button>
                  ))}
                </div>
                <textarea className="input" rows={7} maxLength={8000} value={s.instructions} onChange={text("instructions")}
                  placeholder="Describe who the chatbot is, what it should help with, and what it must never do." />
                <div className="muted">{s.instructions.length}/8000</div>
              </div>
            </>
          )}

          {tab === "behavior" && (
            <>
              <div className="grid grid-2">
                <div className="field">
                  <label>Tone</label>
                  <select className="input" value={s.tone} onChange={text("tone")}>
                    <option value="professional">Professional</option>
                    <option value="friendly">Friendly</option>
                    <option value="concise">Concise</option>
                    <option value="formal">Formal</option>
                  </select>
                </div>
                <div className="field">
                  <label>Response length</label>
                  <select className="input" value={s.response_length} onChange={text("response_length")}>
                    <option value="short">Short</option>
                    <option value="medium">Medium</option>
                    <option value="long">Detailed</option>
                  </select>
                </div>
              </div>
              <div className="field">
                <label>Creativity: {s.temperature.toFixed(1)} <span className="muted">(lower = more factual)</span></label>
                <input type="range" min={0} max={1} step={0.1} value={s.temperature} onChange={(e) => set("temperature", parseFloat(e.target.value))} className="range" />
              </div>
              <div className="field">
                <label>Conversation memory (previous messages sent to the AI): {s.max_history_messages}</label>
                <input type="range" min={0} max={20} step={1} value={s.max_history_messages} onChange={(e) => set("max_history_messages", parseInt(e.target.value))} className="range" />
                <div className="muted">More memory gives better follow-up answers but uses more AI tokens.</div>
              </div>
              <div className="field">
                <label className="check">
                  <input type="checkbox" checked={s.strict_knowledge_only} onChange={(e) => set("strict_knowledge_only", e.target.checked)} />
                  Answer only from my uploaded knowledge (recommended)
                </label>
              </div>
              <div className="field">
                <label>Fallback message *</label>
                <textarea className="input" rows={3} required maxLength={500} value={s.fallback_message} onChange={text("fallback_message")} />
                <div className="muted">Shown when the answer is not in your knowledge base.</div>
              </div>
            </>
          )}

          {tab === "appearance" && (
            <>
              <div className="field">
                <label>Widget title</label>
                <input className="input" maxLength={80} value={s.widget_title} onChange={text("widget_title")} placeholder={s.name || "Shown in the chat header"} />
              </div>
              <div className="grid grid-2">
                <div className="field">
                  <label>Brand color</label>
                  <div className="color-row">
                    <input type="color" value={s.brand_color} onChange={text("brand_color")} />
                    <input className="input" value={s.brand_color} onChange={text("brand_color")} pattern="^#[0-9A-Fa-f]{6}$" />
                  </div>
                </div>
                <div className="field">
                  <label>Header text color</label>
                  <div className="color-row">
                    <input type="color" value={s.text_color} onChange={text("text_color")} />
                    <input className="input" value={s.text_color} onChange={text("text_color")} pattern="^#[0-9A-Fa-f]{6}$" />
                  </div>
                </div>
              </div>
              <div className="grid grid-2">
                <div className="field">
                  <label>Position on website</label>
                  <select className="input" value={s.position} onChange={text("position")}>
                    <option value="bottom-right">Bottom right</option>
                    <option value="bottom-left">Bottom left</option>
                  </select>
                </div>
                <div className="field">
                  <label>Launcher button text</label>
                  <input className="input" required maxLength={40} value={s.launcher_text} onChange={text("launcher_text")} />
                </div>
              </div>
              <div className="field">
                <label>Input placeholder</label>
                <input className="input" required maxLength={80} value={s.input_placeholder} onChange={text("input_placeholder")} />
              </div>
              <div className="field">
                <label>Avatar image URL (optional)</label>
                <input className="input" type="url" maxLength={500} value={s.avatar_url ?? ""} onChange={text("avatar_url")} placeholder="https://…/logo.png" />
              </div>
            </>
          )}

          {!readOnly && (
            <button className="btn btn-primary" style={{ marginTop: 6 }}>{busy ? "Saving…" : submitLabel}</button>
          )}
        </fieldset>
      </form>

      <div>
        <div className="muted" style={{ marginBottom: 8 }}>Live preview</div>
        <WidgetPreview s={s} />
      </div>
    </div>
  );
}
