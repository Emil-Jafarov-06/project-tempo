"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { getThemeOption, isValidThemeId, type ThemeId } from "@/lib/themes";

interface ThemeContextValue {
  theme: ThemeId;
  toggleTheme: () => void;
  setTheme: (theme: ThemeId) => void;
}

const STORAGE_KEY = "tempo_theme";
const ThemeContext = createContext<ThemeContextValue | null>(null);

function applyThemeClass(theme: ThemeId, animate = false) {
  const root = document.documentElement;
  const option = getThemeOption(theme);
  if (animate) {
    root.classList.add("theme-transitioning");
    window.setTimeout(() => {
      root.classList.remove("theme-transitioning");
    }, 280);
  }
  root.dataset.theme = option.id;
  if (option.isDark) {
    root.classList.add("dark");
  } else {
    root.classList.remove("dark");
  }
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemeId>("light");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    const initial: ThemeId = isValidThemeId(stored)
      ? stored
      : window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light";
    setThemeState(initial);
    applyThemeClass(initial, false);
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!mounted) return;
    window.localStorage.setItem(STORAGE_KEY, theme);
    applyThemeClass(theme, true);
  }, [theme, mounted]);

  const setTheme = useCallback((next: ThemeId) => {
    setThemeState(next);
  }, []);

  const toggleTheme = useCallback(() => {
    setThemeState((prev) => (getThemeOption(prev).isDark ? "light" : "dark"));
  }, []);

  return (
    <ThemeContext.Provider value={{ theme, toggleTheme, setTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error("useTheme must be used inside ThemeProvider");
  }
  return ctx;
}
