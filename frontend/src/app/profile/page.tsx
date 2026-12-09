"use client";

import {
  Camera,
  Check,
  Globe,
  KeyRound,
  Moon,
  Palette,
  Sun,
  Trash2,
} from "lucide-react";
import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";

import { AppShell } from "@/components/app-shell";
import { useAuth } from "@/components/auth-provider";
import { useTheme } from "@/components/theme-provider";
import {
  changePassword,
  extractErrorMessage,
  removeAvatar,
  updateAccount,
  uploadAvatar,
} from "@/lib/api";
import { getUiStrings, UI_LANGUAGE_OPTIONS } from "@/lib/i18n";
import {
  formatThemeId,
  PALETTES,
  THEME_CATEGORIES,
  type PaletteId,
  type ThemeCategory,
  type ThemeMode,
} from "@/lib/themes";
import { cn } from "@/lib/utils";

const INPUT_CLASS =
  "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 transition-all duration-150 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:placeholder:text-slate-400";

function getInitials(name?: string, email?: string): string {
  const source = (name || email || "T").trim();
  const parts = source.split(/\s+/);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

export default function ProfilePage() {
  const { user, setUserState } = useAuth();
  const { palette, mode, setPalette, setMode } = useTheme();
  const t = getUiStrings(user?.ui_language);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Name & avatar state
  const [name, setName] = useState("");
  const [avatarBusy, setAvatarBusy] = useState(false);
  const [avatarMsg, setAvatarMsg] = useState<string | null>(null);
  const [avatarError, setAvatarError] = useState<string | null>(null);
  const [nameSaving, setNameSaving] = useState(false);

  // Website language & theme state
  const [uiLanguage, setUiLanguage] = useState("en");
  const [langSaving, setLangSaving] = useState(false);
  const [langSaved, setLangSaved] = useState(false);
  const [themeCategory, setThemeCategory] = useState<"all" | ThemeCategory>("all");

  // Password state
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwSaving, setPwSaving] = useState(false);
  const [pwSuccess, setPwSuccess] = useState<string | null>(null);
  const [pwError, setPwError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    setName(user.name || "");
    setUiLanguage(user.ui_language || "en");
  }, [user]);

  async function handleAvatarSelect(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setAvatarError(null);
    setAvatarMsg(null);
    setAvatarBusy(true);
    try {
      const updated = await uploadAvatar(file);
      setUserState(updated);
      setAvatarMsg("Profile picture updated.");
    } catch (err) {
      setAvatarError(extractErrorMessage(err, "Could not upload profile picture."));
    } finally {
      setAvatarBusy(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function handleAvatarRemove() {
    setAvatarError(null);
    setAvatarMsg(null);
    setAvatarBusy(true);
    try {
      const updated = await removeAvatar();
      setUserState(updated);
      setAvatarMsg("Profile picture removed.");
    } catch (err) {
      setAvatarError(extractErrorMessage(err, "Could not remove profile picture."));
    } finally {
      setAvatarBusy(false);
    }
  }

  async function handleNameSave(e: FormEvent) {
    e.preventDefault();
    setAvatarError(null);
    setAvatarMsg(null);
    setNameSaving(true);
    try {
      const updated = await updateAccount({ name });
      setUserState(updated);
      setAvatarMsg("Display name saved.");
    } catch (err) {
      setAvatarError(extractErrorMessage(err, "Could not update display name."));
    } finally {
      setNameSaving(false);
    }
  }

  async function handlePaletteSelect(nextPalette: PaletteId) {
    setPalette(nextPalette);
    try {
      const updated = await updateAccount({ theme: formatThemeId(nextPalette, mode) });
      setUserState(updated);
    } catch {
      // Theme is already applied locally.
    }
  }

  async function handleModeSelect(nextMode: ThemeMode) {
    setMode(nextMode);
    try {
      const updated = await updateAccount({ theme: formatThemeId(palette, nextMode) });
      setUserState(updated);
    } catch {
      // Mode is already applied locally.
    }
  }

  async function handleLanguageChange(nextLang: string) {
    setUiLanguage(nextLang);
    setLangSaved(false);
    setLangSaving(true);
    try {
      const updated = await updateAccount({ ui_language: nextLang });
      setUserState(updated);
      setLangSaved(true);
    } finally {
      setLangSaving(false);
    }
  }

  async function handlePasswordSubmit(e: FormEvent) {
    e.preventDefault();
    setPwError(null);
    setPwSuccess(null);

    if (newPassword !== confirmPassword) {
      setPwError("New passwords do not match.");
      return;
    }

    setPwSaving(true);
    try {
      await changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPwSuccess("Password updated successfully.");
    } catch (err) {
      setPwError(extractErrorMessage(err, "Could not update password."));
    } finally {
      setPwSaving(false);
    }
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl space-y-6">
        <header className="animate-fade-up">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            {t.profilePage.title}
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            {t.profilePage.subtitle}
          </p>
        </header>

        {/* 1. Profile Picture & Display Name */}
        <section className="animate-fade-up delay-75 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-4 flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
            <Camera className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            {t.profilePage.photoTitle}
          </div>

          {avatarError && (
            <div className="animate-fade-in mb-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-300">
              {avatarError}
            </div>
          )}

          {avatarMsg && (
            <div className="animate-fade-in mb-4 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/50 dark:text-emerald-300">
              <Check className="h-4 w-4" />
              {avatarMsg}
            </div>
          )}

          <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
            <div className="flex items-center gap-4">
              {user?.avatar_url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={user.avatar_url}
                  alt={user.name || user.email}
                  className="h-20 w-20 rounded-full border-2 border-indigo-500/30 object-cover shadow-sm"
                />
              ) : (
                <div className="flex h-20 w-20 items-center justify-center rounded-full bg-indigo-100 text-xl font-bold text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300">
                  {getInitials(user?.name, user?.email)}
                </div>
              )}

              <div className="space-y-2">
                <div className="flex flex-wrap gap-2">
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept="image/png,image/jpeg,image/gif,image/webp"
                    onChange={handleAvatarSelect}
                    className="hidden"
                  />
                  <button
                    type="button"
                    disabled={avatarBusy}
                    onClick={() => fileInputRef.current?.click()}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white transition-all duration-150 hover:bg-indigo-700 active:scale-95 disabled:opacity-60"
                  >
                    <Camera className="h-3.5 w-3.5" />
                    {t.profilePage.uploadPhoto}
                  </button>

                  {user?.avatar_url && (
                    <button
                      type="button"
                      disabled={avatarBusy}
                      onClick={handleAvatarRemove}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-white px-3.5 py-2 text-xs font-semibold text-rose-600 transition-all duration-150 hover:bg-rose-50 active:scale-95 disabled:opacity-60 dark:border-rose-900/60 dark:bg-slate-800 dark:text-rose-400 dark:hover:bg-rose-950/40"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      {t.profilePage.removePhoto}
                    </button>
                  )}
                </div>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {t.profilePage.photoDesc}
                </p>
              </div>
            </div>
          </div>

          <form onSubmit={handleNameSave} className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1">
              <label
                htmlFor="displayName"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                {t.profilePage.displayName}
              </label>
              <input
                id="displayName"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Your name"
                className={INPUT_CLASS}
              />
            </div>
            <button
              type="submit"
              disabled={nameSaving}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-all duration-150 hover:bg-slate-50 active:scale-95 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {nameSaving ? "Saving…" : t.profilePage.saveName}
            </button>
          </form>
        </section>

        {/* 2. Themes (each palette supports Light & Dark mode) */}
        <section className="animate-fade-up delay-150 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                <Palette className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                {t.profilePage.themeTitle}
              </div>
              <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                {t.profilePage.themeDesc}
              </p>
            </div>

            <div className="inline-flex rounded-xl border border-slate-200 bg-slate-100/80 p-1 dark:border-slate-700 dark:bg-slate-800">
              <button
                type="button"
                onClick={() => handleModeSelect("light")}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-lg px-3 py-1 text-xs font-semibold transition-all duration-150",
                  mode === "light"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white"
                    : "text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200"
                )}
              >
                <Sun className="h-3.5 w-3.5" />
                Light
              </button>
              <button
                type="button"
                onClick={() => handleModeSelect("dark")}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-lg px-3 py-1 text-xs font-semibold transition-all duration-150",
                  mode === "dark"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white"
                    : "text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200"
                )}
              >
                <Moon className="h-3.5 w-3.5" />
                Dark
              </button>
            </div>
          </div>

          <div className="mb-4 flex flex-wrap gap-1.5">
            {THEME_CATEGORIES.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => setThemeCategory(cat.id)}
                className={cn(
                  "rounded-full px-3 py-1 text-xs font-semibold transition-all duration-150",
                  themeCategory === cat.id
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "border border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                )}
              >
                {cat.label}
              </button>
            ))}
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {PALETTES.filter(
              (option) => themeCategory === "all" || option.category === themeCategory
            ).map((option) => {
              const selected = palette === option.id;
              const swatches = mode === "dark" ? option.dark : option.light;
              return (
                <button
                  key={option.id}
                  type="button"
                  onClick={() => handlePaletteSelect(option.id)}
                  className={cn(
                    "group flex flex-col items-start rounded-xl border p-4 text-left transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md active:scale-[0.98]",
                    selected
                      ? "border-indigo-500 bg-indigo-50/40 ring-2 ring-indigo-500/20 dark:border-indigo-400 dark:bg-indigo-950/30"
                      : "border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
                  )}
                >
                  <div
                    className="mb-3 flex h-12 w-full items-center gap-2 rounded-lg border border-slate-200/60 p-2 dark:border-slate-700/60"
                    style={{ backgroundColor: swatches.bg }}
                  >
                    <span
                      className="h-6 w-10 rounded shadow-sm"
                      style={{ backgroundColor: swatches.card }}
                    />
                    <span
                      className="h-4 w-4 rounded-full"
                      style={{ backgroundColor: swatches.accent }}
                    />
                    <span
                      className="ml-auto h-2 w-8 rounded-full opacity-40"
                      style={{ backgroundColor: swatches.text }}
                    />
                  </div>
                  <div className="flex w-full items-center justify-between">
                    <span className="text-sm font-semibold text-slate-900 dark:text-white">
                      {option.label}
                    </span>
                    {selected && (
                      <Check className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                    )}
                  </div>
                  <span className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                    {option.description}
                  </span>
                </button>
              );
            })}
          </div>
        </section>

        {/* 3. Website Language (Separate from AI Language) */}
        <section className="animate-fade-up delay-225 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
            <Globe className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            {t.profilePage.languageTitle}
          </div>
          <p className="mb-4 text-xs text-slate-500 dark:text-slate-400">
            {t.profilePage.languageDesc} {t.profilePage.languageAiNote}
          </p>

          <div className="flex flex-wrap items-center gap-3">
            <select
              aria-label={t.profilePage.languageTitle}
              value={uiLanguage}
              disabled={langSaving}
              onChange={(e) => handleLanguageChange(e.target.value)}
              className={cn(INPUT_CLASS, "max-w-xs")}
            >
              {UI_LANGUAGE_OPTIONS.map((opt) => (
                <option key={opt.code} value={opt.code}>
                  {opt.label} ({opt.code})
                </option>
              ))}
            </select>
            {langSaved && (
              <span className="animate-fade-in inline-flex items-center gap-1 text-xs font-medium text-emerald-600 dark:text-emerald-400">
                <Check className="h-3.5 w-3.5" />
                Saved
              </span>
            )}
          </div>
        </section>

        {/* 4. Change Password */}
        <section className="animate-fade-up delay-300 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
            <KeyRound className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            {t.profilePage.passwordTitle}
          </div>
          <p className="mb-4 text-xs text-slate-500 dark:text-slate-400">
            {t.profilePage.passwordDesc}
          </p>

          {pwError && (
            <div className="animate-fade-in mb-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-300">
              {pwError}
            </div>
          )}

          {pwSuccess && (
            <div className="animate-fade-in mb-4 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/50 dark:text-emerald-300">
              <Check className="h-4 w-4" />
              {pwSuccess}
            </div>
          )}

          <form onSubmit={handlePasswordSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="currentPassword"
                className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                {t.profilePage.currentPassword}
              </label>
              <input
                id="currentPassword"
                type="password"
                required
                autoComplete="current-password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="newPassword"
                  className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  {t.profilePage.newPassword}
                </label>
                <input
                  id="newPassword"
                  type="password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className={INPUT_CLASS}
                />
              </div>

              <div>
                <label
                  htmlFor="confirmPassword"
                  className="mb-1 block text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  {t.profilePage.confirmPassword}
                </label>
                <input
                  id="confirmPassword"
                  type="password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={pwSaving}
                className="rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white transition-all duration-150 hover:bg-indigo-700 active:scale-[0.98] disabled:opacity-60"
              >
                {pwSaving ? "Updating…" : t.profilePage.updatePassword}
              </button>
            </div>
          </form>
        </section>
      </div>
    </AppShell>
  );
}
