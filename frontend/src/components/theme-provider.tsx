"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import {
  formatThemeId,
  parseThemeValue,
  type PaletteId,
  type ThemeId,
  type ThemeMode,
} from "@/lib/themes";

interface ThemeContextValue {
  palette: PaletteId;
  mode: ThemeMode;
  theme: ThemeId;
  setPalette: (palette: PaletteId) => void;
  setMode: (mode: ThemeMode) => void;
  toggleTheme: () => void;
  setTheme: (theme: string) => void;
}

const STORAGE_KEY = "tempo_theme";
const ThemeContext = createContext<ThemeContextValue | null>(null);

function applyThemeToDom(palette: PaletteId, mode: ThemeMode, animate = false) {
  const root = document.documentElement;
  if (animate) {
    root.classList.add("theme-transitioning");
    window.setTimeout(() => {
      root.classList.remove("theme-transitioning");
    }, 280);
  }
  root.dataset.palette = palette;
  root.dataset.theme = formatThemeId(palette, mode);
  if (mode === "dark") {
    root.classList.add("dark");
  } else {
    root.classList.remove("dark");
  }
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [palette, setPaletteState] = useState<PaletteId>("indigo");
  const [mode, setModeState] = useState<ThemeMode>("light");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    const systemMode: ThemeMode = window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
    const parsed = parseThemeValue(stored, systemMode);
    setPaletteState(parsed.palette);
    setModeState(parsed.mode);
    applyThemeToDom(parsed.palette, parsed.mode, false);
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!mounted) return;
    const encoded = formatThemeId(palette, mode);
    window.localStorage.setItem(STORAGE_KEY, encoded);
    applyThemeToDom(palette, mode, true);
  }, [palette, mode, mounted]);

  const setPalette = useCallback((next: PaletteId) => {
    setPaletteState(next);
  }, []);

  const setMode = useCallback((next: ThemeMode) => {
    setModeState(next);
  }, []);

  const toggleTheme = useCallback(() => {
    setModeState((prev) => (prev === "dark" ? "light" : "dark"));
  }, []);

  const setTheme = useCallback((raw: string) => {
    const parsed = parseThemeValue(raw);
    setPaletteState(parsed.palette);
    setModeState(parsed.mode);
  }, []);

  return (
    <ThemeContext.Provider
      value={{
        palette,
        mode,
        theme: formatThemeId(palette, mode),
        setPalette,
        setMode,
        toggleTheme,
        setTheme,
      }}
    >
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
