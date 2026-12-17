"use client";

import AppShell, { NavItem } from "@/components/AppShell";
import { Role } from "@/lib/api";

const NAV: NavItem[] = [
  { href: "/dashboard", label: "Overview" },
  { href: "/dashboard/chatbots", label: "Chatbots" },
  { href: "/dashboard/knowledge", label: "Knowledge" },
  { href: "/dashboard/conversations", label: "Conversations" },
  { href: "/dashboard/team", label: "Team" },
  { href: "/dashboard/settings", label: "Company Settings" },
];

const ALLOW: Role[] = ["org_admin", "org_member"];

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return <AppShell nav={NAV} allow={ALLOW}>{children}</AppShell>;
}
