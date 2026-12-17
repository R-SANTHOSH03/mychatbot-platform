"use client";

import AppShell, { NavItem } from "@/components/AppShell";
import { Role } from "@/lib/api";

const NAV: NavItem[] = [
  { href: "/admin", label: "Companies & Usage" },
];

const ALLOW: Role[] = ["super_admin"];

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return <AppShell nav={NAV} allow={ALLOW}>{children}</AppShell>;
}
