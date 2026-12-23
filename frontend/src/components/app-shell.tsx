"use client";

import {
  BarChart3,
  Calendar,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  Presentation,
  Settings,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { useAuth } from "@/components/auth-provider";
import { NotificationsBell } from "@/components/notifications-bell";
import { PresentationHud, usePresentation } from "@/components/presentation-mode";
import { TempoLogo } from "@/components/tempo-logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { getUiStrings } from "@/lib/i18n";
import { cn } from "@/lib/utils";

function getInitials(name?: string, email?: string): string {
  const source = (name || email || "T").trim();
  const parts = source.split(/\s+/);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, isLoading, isAuthenticated, logout } = useAuth();
  const { isActive: isPresenting, startPresentation, stopPresentation } = usePresentation();
  const pathname = usePathname();
  const router = useRouter();
  const t = getUiStrings(user?.ui_language);

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      router.replace("/login");
    }
  }, [isLoading, isAuthenticated, router]);

  if (isLoading || !isAuthenticated) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 dark:bg-slate-950">
        <p className="text-sm text-slate-500 dark:text-slate-400">Loading Tempo…</p>
      </div>
    );
  }

  const navItems = [
    { href: "/", label: t.nav.dashboard, icon: LayoutDashboard },
    { href: "/calendar", label: t.nav.calendar, icon: Calendar },
    { href: "/chat", label: t.nav.chat, icon: MessageSquare },
    { href: "/insights", label: t.nav.insights, icon: BarChart3 },
    { href: "/settings", label: t.nav.preferences, icon: Settings },
  ];

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950">
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-6">
            <Link
              href="/"
              className="group flex items-center gap-2 font-bold text-slate-900 transition-colors dark:text-white"
            >
              <TempoLogo className="h-7 w-7 transition-transform duration-200 group-hover:scale-105" />
              Tempo
            </Link>
            <nav className="flex items-center gap-1">
              {navItems.map((item) => {
                const Icon = item.icon;
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                      active
                        ? "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300"
                        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
                    )}
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            <NotificationsBell />
            <button
              type="button"
              onClick={() => (isPresenting ? stopPresentation() : startPresentation(0))}
              title={isPresenting ? "Exit presentation mode" : "Start presentation mode"}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-all duration-150 active:scale-95",
                isPresenting
                  ? "border-indigo-500 bg-indigo-50 text-indigo-700 dark:border-indigo-400 dark:bg-indigo-950/60 dark:text-indigo-300"
                  : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              )}
            >
              <Presentation className="h-3.5 w-3.5" />
              <span className="hidden md:inline">{isPresenting ? "Presenting" : "Present"}</span>
            </button>
            <Link
              href="/profile"
              className={cn(
                "flex items-center gap-2 rounded-full py-1 pl-1 pr-2.5 transition-colors",
                pathname === "/profile"
                  ? "bg-indigo-50 ring-1 ring-indigo-500/30 dark:bg-indigo-950/60"
                  : "hover:bg-slate-100 dark:hover:bg-slate-800"
              )}
            >
              {user?.avatar_url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={user.avatar_url}
                  alt={user.name || user.email}
                  className="h-7 w-7 rounded-full border border-slate-200 object-cover dark:border-slate-700"
                />
              ) : (
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-indigo-100 text-xs font-semibold text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300">
                  {getInitials(user?.name, user?.email)}
                </span>
              )}
              <span className="hidden text-sm font-medium text-slate-700 dark:text-slate-200 sm:inline">
                {user?.name || user?.email}
              </span>
            </Link>
            <button
              type="button"
              onClick={() => {
                logout();
                router.push("/login");
              }}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-all duration-150 hover:bg-slate-50 active:scale-95 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">{t.nav.logout}</span>
            </button>
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">{children}</main>
      <PresentationHud />
    </div>
  );
}
