"use client";

import { ChatbotSettings } from "@/lib/api";

/**
 * Live preview of the website widget. Brand/text colors here are the CUSTOMER's
 * per-chatbot settings (data from the database), not the platform theme.
 */
export default function WidgetPreview({ s }: { s: ChatbotSettings }) {
  const brand = { background: s.brand_color, color: s.text_color };
  const left = s.position === "bottom-left";

  return (
    <div className="wp-stage">
      <div className={`wp-window ${left ? "wp-left" : ""}`}>
        <div className="wp-head" style={brand}>
          {s.avatar_url ? <img src={s.avatar_url} alt="" className="wp-avatar" /> : <span className="wp-avatar wp-avatar-empty">🤖</span>}
          <b>{s.widget_title || s.name || "Your chatbot"}</b>
        </div>
        <div className="wp-body">
          <div className="wp-bubble wp-bot">{s.welcome_message || "Hi! How can I help?"}</div>
          <div className="wp-bubble wp-user" style={brand}>What are your opening hours?</div>
          <div className="wp-bubble wp-bot wp-muted">Answers come from this chatbot's knowledge base. Use "Test chat" to try it.</div>
        </div>
        <div className="wp-input">{s.input_placeholder}</div>
      </div>
      <div className={`wp-launcher ${left ? "wp-left" : ""}`} style={brand}>💬 {s.launcher_text}</div>
    </div>
  );
}
