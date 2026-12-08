export type ThemeId = "light" | "dark";

export interface ThemeOption {
  id: ThemeId;
  label: string;
  description: string;
  isDark: boolean;
  swatches: {
    bg: string;
    card: string;
    accent: string;
    text: string;
  };
}

/**
 * Central theme registry. Add new themes here (e.g. "midnight", "forest", "sunset")
 * and register their ID in backend/apps/accounts/serializers.py -> SUPPORTED_THEMES.
 */
export const THEMES: ThemeOption[] = [
  {
    id: "light",
    label: "Light",
    description: "Clean bright surface for daytime planning.",
    isDark: false,
    swatches: {
      bg: "#f8fafc",
      card: "#ffffff",
      accent: "#4f46e5",
      text: "#0f172a",
    },
  },
  {
    id: "dark",
    label: "Dark",
    description: "Low-glare slate palette for focused work.",
    isDark: true,
    swatches: {
      bg: "#020617",
      card: "#0f172a",
      accent: "#6366f1",
      text: "#f8fafc",
    },
  },
];

export function isValidThemeId(value: string | null | undefined): value is ThemeId {
  return THEMES.some((t) => t.id === value);
}

export function getThemeOption(id: ThemeId): ThemeOption {
  return THEMES.find((t) => t.id === id) ?? THEMES[0];
}
