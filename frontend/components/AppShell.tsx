"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { Role } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export interface NavItem {
  href: string;
  label: string;
  soon?: string; // e.g. "Phase 2"
}

/** Protected layout: redirects to /login if not authenticated or role not allowed. */
export default function AppShell({
  nav,
  allow,
  children,
}: {
  nav: NavItem[];
  allow: Role[];
  children: React.ReactNode;
}) {
  const { user, organization, loading, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (loading) return;
    if (!user) router.replace("/login");
    else if (!allow.includes(user.role)) router.replace(user.role === "super_admin" ? "/admin" : "/dashboard");
  }, [loading, user, allow, router]);

  if (loading || !user || !allow.includes(user.role)) {
    return <main className="auth-wrap"><p>Loading…</p></main>;
  }

  return (
    <div className="shell">
      <aside className="sidebar">
        <Link href="/" className="logo">MY<span>CHATBOT</span></Link>
        <nav>
          {nav.map((item) =>
            item.soon ? (
              <a key={item.href} aria-disabled="true">
                {item.label}<span className="soon">{item.soon}</span>
              </a>
            ) : (
              <Link key={item.href} href={item.href} className={
                  pathname === item.href || (item.href.split("/").length > 2 && pathname.startsWith(item.href + "/"))
                    ? "active"
                    : ""
                }>
                {item.label}
              </Link>
            )
          )}
        </nav>
        <div className="sidebar-foot">
          <div><b>{user.full_name}</b></div>
          <div className="muted">{organization?.name ?? "Platform Super Admin"}</div>
          <button
            className="btn btn-outline btn-sm"
            style={{ marginTop: 10 }}
            onClick={async () => {
              await logout();
              router.replace("/login");
            }}
          >
            Log out
          </button>
        </div>
      </aside>
      <main className="main">{children}</main>
    </div>
  );
}
