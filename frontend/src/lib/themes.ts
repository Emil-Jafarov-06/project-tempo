export type PaletteId =
  | "indigo"
  | "emerald"
  | "ocean"
  | "rose"
  | "amber"
  | "aero"
  | "aqua"
  | "aurora"
  | "eco"
  | "metro"
  | "y2k"
  | "ps2"
  | "skeuo"
  | "retro95"
  | "neubrutal"
  | "synthwave"
  | "terminal"
  | "neumorph"
  | "swiss"
  | "matcha"
  | "liquidglass";

export type ThemeCategory = "classic" | "frutiger" | "retro" | "tactile";
export type ThemeMode = "light" | "dark";
export type ThemeId = `${PaletteId}:${ThemeMode}`;

export interface PaletteOption {
  id: PaletteId;
  label: string;
  category: ThemeCategory;
  description: string;
  light: {
    bg: string;
    card: string;
    accent: string;
    text: string;
  };
  dark: {
    bg: string;
    card: string;
    accent: string;
    text: string;
  };
}

export const THEME_CATEGORIES: { id: "all" | ThemeCategory; label: string }[] = [
  { id: "all", label: "All" },
  { id: "classic", label: "Classic" },
  { id: "frutiger", label: "Frutiger" },
  { id: "retro", label: "Retro & Bold" },
  { id: "tactile", label: "Modern & Tactile" },
];

/**
 * Central theme registry. Every theme supports both Light and Dark modes.
 * Adding a new theme: add it here, add its CSS in globals.css, and add its ID to
 * backend/apps/accounts/serializers.py -> SUPPORTED_PALETTES.
 */
export const PALETTES: PaletteOption[] = [
  // Classic Color Palettes
  {
    id: "indigo",
    label: "Tempo Indigo",
    category: "classic",
    description: "Signature crisp indigo and slate.",
    light: { bg: "#f8fafc", card: "#ffffff", accent: "#4f46e5", text: "#0f172a" },
    dark: { bg: "#020617", card: "#0f172a", accent: "#6366f1", text: "#f8fafc" },
  },
  {
    id: "emerald",
    label: "Forest Emerald",
    category: "classic",
    description: "Calm green accents for deep focus.",
    light: { bg: "#f4fbf7", card: "#ffffff", accent: "#059669", text: "#064e3b" },
    dark: { bg: "#03110c", card: "#081c15", accent: "#10b981", text: "#ecfdf5" },
  },
  {
    id: "ocean",
    label: "Ocean Cyan",
    category: "classic",
    description: "Fresh coastal blue and airy surfaces.",
    light: { bg: "#f2f9fc", card: "#ffffff", accent: "#0284c7", text: "#0c4a6e" },
    dark: { bg: "#03101a", card: "#081a28", accent: "#0ea5e9", text: "#f0f9ff" },
  },
  {
    id: "rose",
    label: "Sunset Rose",
    category: "classic",
    description: "Warm coral-rose with modern contrast.",
    light: { bg: "#fdf6f7", card: "#ffffff", accent: "#e11d48", text: "#4c0519" },
    dark: { bg: "#14070b", card: "#1e0c12", accent: "#f43f5e", text: "#fff1f2" },
  },
  {
    id: "amber",
    label: "Amber Gold",
    category: "classic",
    description: "Cozy golden warmth for long sessions.",
    light: { bg: "#fdfaf3", card: "#ffffff", accent: "#d97706", text: "#451a03" },
    dark: { bg: "#130e04", card: "#1d1609", accent: "#f59e0b", text: "#fffbeb" },
  },

  // Frutiger Family
  {
    id: "aero",
    label: "Frutiger Aero",
    category: "frutiger",
    description: "Glossy aqua glass, bokeh sky, and 3D gel buttons.",
    light: { bg: "#cceeff", card: "#ffffffcc", accent: "#0099e6", text: "#063a5c" },
    dark: { bg: "#031a2b", card: "#082d44cc", accent: "#22d3ee", text: "#e0f7ff" },
  },
  {
    id: "aqua",
    label: "Frutiger Aqua",
    category: "frutiger",
    description: "Crystal lagoon turquoise, water droplets, and teal glass.",
    light: { bg: "#c2f7f5", card: "#ffffffcc", accent: "#00b4b4", text: "#05474a" },
    dark: { bg: "#02191d", card: "#06333bcc", accent: "#2dd4bf", text: "#e0fffe" },
  },
  {
    id: "aurora",
    label: "Frutiger Aurora",
    category: "frutiger",
    description: "Northern lights ribbons, prism glass, and luminous glow.",
    light: { bg: "#e8ddff", card: "#ffffffcc", accent: "#7c3aed", text: "#25144a" },
    dark: { bg: "#07081c", card: "#15163acc", accent: "#38bdf8", text: "#eef2ff" },
  },
  {
    id: "eco",
    label: "Frutiger Eco",
    category: "frutiger",
    description: "Sunlit spring meadow, fresh lime glass, and dewdrop shine.",
    light: { bg: "#d9f9dc", card: "#ffffffcc", accent: "#16a34a", text: "#0d4220" },
    dark: { bg: "#04180c", card: "#0b311acc", accent: "#4ade80", text: "#ecfdf5" },
  },
  {
    id: "metro",
    label: "Frutiger Metro",
    category: "frutiger",
    description: "Late-2000s vector-pop tiles, bold flat accents & Zune orange dark.",
    light: { bg: "#f4f6fb", card: "#ffffff", accent: "#ff3b7f", text: "#14141f" },
    dark: { bg: "#0f0d0c", card: "#1a1614", accent: "#ff6a00", text: "#fff7ed" },
  },

  // Retro & Bold
  {
    id: "y2k",
    label: "Y2K Cyber",
    category: "retro",
    description: "Brushed chrome, cyber grid, beveled panels, and neon pop.",
    light: { bg: "#e6e9f2", card: "#f8f9fc", accent: "#d926a9", text: "#1a1033" },
    dark: { bg: "#080614", card: "#141026", accent: "#f43fc5", text: "#f5f3ff" },
  },
  {
    id: "ps2",
    label: "Y2K Liquid Chrome",
    category: "retro",
    description: "Sculpted shiny silver, curved hardware shells, metallic cobalt.",
    light: { bg: "#d9e7f7", card: "#eef4fb", accent: "#0f62fe", text: "#0c1b33" },
    dark: { bg: "#050d1c", card: "#12223d", accent: "#3b82f6", text: "#e6f1ff" },
  },
  {
    id: "retro95",
    label: "Retro OS 95",
    category: "retro",
    description: "Classic raised 3D window bevels, chiseled borders & teal desk.",
    light: { bg: "#008080", card: "#c0c0c0", accent: "#000080", text: "#000000" },
    dark: { bg: "#0b2429", card: "#2b2f36", accent: "#22a6b3", text: "#eef2f5" },
  },
  {
    id: "neubrutal",
    label: "Neubrutalism",
    category: "retro",
    description: "Thick ink borders, zero blur, bold pop & hard offset shadows.",
    light: { bg: "#fff9db", card: "#ffffff", accent: "#2563eb", text: "#111111" },
    dark: { bg: "#141414", card: "#1f1f1f", accent: "#a3e635", text: "#fafafa" },
  },
  {
    id: "synthwave",
    label: "Synthwave",
    category: "retro",
    description: "Vaporwave sunset glow, CRT scanlines & neon horizon edges.",
    light: { bg: "#fde7f6", card: "#fff7fd", accent: "#d946ef", text: "#3b0764" },
    dark: { bg: "#0d041e", card: "#1a0a36", accent: "#ff2e97", text: "#fdf4ff" },
  },
  {
    id: "terminal",
    label: "Terminal HUD",
    category: "retro",
    description: "Monospace blueprint drafting (Light) & CRT phosphor HUD (Dark).",
    light: { bg: "#edf4ff", card: "#f8fbff", accent: "#0369a1", text: "#0f2942" },
    dark: { bg: "#040d07", card: "#09190f", accent: "#22c55e", text: "#bbf7d0" },
  },

  // Modern & Tactile
  {
    id: "skeuo",
    label: "Skeuomorphism",
    category: "tactile",
    description: "Woven linen, tactile paper cards, brushed metal & 3D buttons.",
    light: { bg: "#dcd6cb", card: "#fbf9f5", accent: "#2f6fb3", text: "#26201a" },
    dark: { bg: "#1a1613", card: "#27211c", accent: "#d48a34", text: "#f5efe6" },
  },
  {
    id: "neumorph",
    label: "Neumorphism",
    category: "tactile",
    description: "Soft extruded clay surfaces with dual sculptural shadows.",
    light: { bg: "#e4e9f2", card: "#e4e9f2", accent: "#4f6ef7", text: "#2c3650" },
    dark: { bg: "#21252e", card: "#21252e", accent: "#6c8cff", text: "#e6ecf8" },
  },
  {
    id: "swiss",
    label: "Swiss Editorial",
    category: "tactile",
    description: "0px modernist grid, stark monochrome & vermilion red accent.",
    light: { bg: "#f4f4f2", card: "#ffffff", accent: "#dc2626", text: "#111111" },
    dark: { bg: "#0a0a0a", card: "#141414", accent: "#ef4444", text: "#fafafa" },
  },
  {
    id: "matcha",
    label: "Matcha Paper",
    category: "tactile",
    description: "Cozy dot-grid notebook, sage-matcha ink & warm study vibe.",
    light: { bg: "#f6f3ea", card: "#fffdf8", accent: "#4d7c4f", text: "#2c3328" },
    dark: { bg: "#161914", card: "#20241d", accent: "#84b582", text: "#eff3ea" },
  },
  {
    id: "liquidglass",
    label: "Liquid Glass",
    category: "tactile",
    description: "Whisper-thin frosted glass, soft mesh light & minimal pills.",
    light: { bg: "#eef2f9", card: "#ffffffa8", accent: "#0071e3", text: "#1d1d1f" },
    dark: { bg: "#090b12", card: "#1c203099", accent: "#409cff", text: "#f5f5f7" },
  },
];

export function isValidPaletteId(value: string | null | undefined): value is PaletteId {
  return PALETTES.some((p) => p.id === value);
}

export function formatThemeId(palette: PaletteId, mode: ThemeMode): ThemeId {
  return `${palette}:${mode}`;
}

export function parseThemeValue(
  raw: string | null | undefined,
  fallbackMode: ThemeMode = "light"
): { palette: PaletteId; mode: ThemeMode } {
  if (!raw) return { palette: "indigo", mode: fallbackMode };
  if (raw === "light" || raw === "dark") {
    return { palette: "indigo", mode: raw };
  }
  const [p, m] = raw.split(":");
  const palette: PaletteId = isValidPaletteId(p) ? p : "indigo";
  const mode: ThemeMode = m === "dark" || m === "light" ? m : fallbackMode;
  return { palette, mode };
}
