"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import ChatbotForm, { DEFAULT_SETTINGS } from "@/components/ChatbotForm";
import { api, Chatbot } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function NewChatbotPage() {
  const router = useRouter();
  const { user } = useAuth();

  if (user?.role !== "org_admin") {
    return <div className="form-error">Only company admins can create chatbots.</div>;
  }

  return (
    <>
      <div className="page-head">
        <div>
          <Link href="/dashboard/chatbots" className="muted">← Chatbots</Link>
          <h1>Create chatbot</h1>
        </div>
      </div>
      <ChatbotForm
        initial={DEFAULT_SETTINGS}
        submitLabel="Create chatbot"
        onSubmit={async (s) => {
          const bot = await api<Chatbot>("/api/chatbots", { method: "POST", body: JSON.stringify(s) });
          router.push(`/dashboard/chatbots/${bot.id}?created=1`);
        }}
      />
    </>
  );
}
