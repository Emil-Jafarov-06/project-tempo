"use client";

import { Moon, Sun } from "lucide-react";

import { useAuth } from "@/components/auth-provider";
import { useTheme } from "@/components/theme-provider";
import { updateAccount } from "@/lib/api";
import { formatThemeId } from "@/lib/themes";
import { cn } from "@/lib/utils";

export function ThemeToggle({ className }: { className?: string }) {
  const { palette, mode, toggleTheme } = useTheme();
  const { isAuthenticated, setUserState } = useAuth();
  const isDark = mode === "dark";

  function handleClick() {
    const nextMode = isDark ? "light" : "dark";
    toggleTheme();
    if (isAuthenticated) {
      void updateAccount({ theme: formatThemeId(palette, nextMode) })
        .then(setUserState)
        .catch(() => {
          // Local theme already applied; ignore background sync errors.
        });
    }
  }

  return (
    <button
      type="button"
      onClick={handleClick}
      aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
      title={isDark ? "Switch to light mode" : "Switch to dark mode"}
      className={cn(
        "relative inline-flex h-8 w-8 items-center justify-center overflow-hidden rounded-md border border-slate-200 bg-white text-slate-700 transition-all duration-200 hover:bg-slate-100 active:scale-95 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700",
        className
      )}
    >
      <Sun
        className={cn(
          "absolute h-4 w-4 transition-all duration-300 ease-out",
          isDark ? "rotate-0 scale-100 opacity-100" : "-rotate-90 scale-0 opacity-0"
        )}
      />
      <Moon
        className={cn(
          "absolute h-4 w-4 transition-all duration-300 ease-out",
          isDark ? "rotate-90 scale-0 opacity-0" : "rotate-0 scale-100 opacity-100"
        )}
      />
    </button>
  );
}
