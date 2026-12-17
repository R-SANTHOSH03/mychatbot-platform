import type { Metadata } from "next";
import "./global.css";
import "./app.css";
import { AuthProvider } from "@/lib/auth";

export const metadata: Metadata = {
  title: "MYCHATBOT",
  description: "Multi-tenant AI chatbot platform",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
