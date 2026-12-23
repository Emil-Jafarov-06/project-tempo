"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  ChevronLeft,
  ChevronRight,
  Minimize2,
  Maximize2,
  Presentation,
  RotateCcw,
  Sparkles,
  X,
} from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import { useAuth } from "@/components/auth-provider";

export interface DemoSlide {
  id: string;
  title: string;
  route: string;
  talkingPoint: string;
  cue: string;
}

const DEMO_SLIDES: DemoSlide[] = [
  {
    id: "overview",
    title: "1. System Overview & Health",
    route: "/",
    talkingPoint:
      "Project Tempo is a 3-service AI weekly scheduler: Next.js UI → Django DRF backend (single source of truth) → FastAPI + Qwen3 8B AI service.",
    cue: "Point out the Notification Bell badge, profile summary cards, and live Backend / DB / AI Service health.",
  },
  {
    id: "preferences",
    title: "2. Constraints & Weekly Goals",
    route: "/settings",
    talkingPoint:
      "Users configure their IANA timezone, work hours, break minutes, and weekly goals—enforced as hard limits by the AI Validator.",
    cue: "Show the configured 09:00–18:00 work hours, 15m breaks, and student goals.",
  },
  {
    id: "calendar",
    title: "3. Weekly Calendar, Drag & Conflicts",
    route: "/calendar",
    talkingPoint:
      "Fixed classes repeat weekly until semester end and can never be moved by AI. Flexible blocks can be dragged in 15-min snaps with live conflict detection.",
    cue: "Drag a flexible block onto a fixed class to trigger the Conflict Banner, or open Tempo AI → send 'Plan my week' to preview dashed Plan Review blocks!",
  },
  {
    id: "chat",
    title: "4. Multi-Thread Chat, Goals & Memory",
    route: "/chat",
    talkingPoint:
      "Conversations are synced live with the Calendar sidebar. Users can manage threads, edit goals, and inspect what Tempo remembers about their habits.",
    cue: "Show the pre-seeded 'Weekly Study Plan' thread alongside Goals and Tempo Memory.",
  },
  {
    id: "insights",
    title: "5. Analyzer & Productivity Insights",
    route: "/insights",
    talkingPoint:
      "Once 20+ task outcomes are logged, Django's Analyzer computes peak focus hours, duration multipliers, and often-missed categories to personalize AI plans.",
    cue: "Point out 'AI Schedule Personalization Active (22/20 outcomes)', streaks, Past 4 Weeks chart, and Peak 09–12 slot.",
  },
  {
    id: "profile",
    title: "6. Themes, Localization & Security",
    route: "/profile",
    talkingPoint:
      "Tempo includes 21 aesthetics (each with Light & Dark modes), independent website UI language, avatar upload, and password management.",
    cue: "Switch between Frutiger Aero, Y2K Liquid Chrome, or Skeuomorphism for a quick visual finale!",
  },
];

const STORAGE_ACTIVE_KEY = "tempo_presentation_active";
const STORAGE_STEP_KEY = "tempo_presentation_step";

interface PresentationContextValue {
  isActive: boolean;
  stepIndex: number;
  slides: DemoSlide[];
  startPresentation: (startStep?: number) => void;
  stopPresentation: () => void;
  goToStep: (index: number) => void;
  nextStep: () => void;
  prevStep: () => void;
}

const PresentationContext = createContext<PresentationContextValue | null>(null);

export function PresentationProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [isActive, setIsActive] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);

  useEffect(() => {
    const savedActive = window.sessionStorage.getItem(STORAGE_ACTIVE_KEY) === "1";
    const savedStep = Number(window.sessionStorage.getItem(STORAGE_STEP_KEY) || "0");
    if (savedActive) {
      setIsActive(true);
      setStepIndex(Math.max(0, Math.min(DEMO_SLIDES.length - 1, savedStep)));
    }
  }, []);

  const goToStep = useCallback(
    (index: number) => {
      const clamped = Math.max(0, Math.min(DEMO_SLIDES.length - 1, index));
      setStepIndex(clamped);
      window.sessionStorage.setItem(STORAGE_STEP_KEY, String(clamped));
      const targetRoute = DEMO_SLIDES[clamped].route;
      if (pathname !== targetRoute) {
        router.push(targetRoute);
      }
    },
    [pathname, router]
  );

  const startPresentation = useCallback(
    (startStep = 0) => {
      const clamped = Math.max(0, Math.min(DEMO_SLIDES.length - 1, startStep));
      setIsActive(true);
      setStepIndex(clamped);
      window.sessionStorage.setItem(STORAGE_ACTIVE_KEY, "1");
      window.sessionStorage.setItem(STORAGE_STEP_KEY, String(clamped));
      router.push(DEMO_SLIDES[clamped].route);
    },
    [router]
  );

  const stopPresentation = useCallback(() => {
    setIsActive(false);
    window.sessionStorage.removeItem(STORAGE_ACTIVE_KEY);
    window.sessionStorage.removeItem(STORAGE_STEP_KEY);
  }, []);

  const nextStep = useCallback(() => {
    goToStep(stepIndex + 1);
  }, [goToStep, stepIndex]);

  const prevStep = useCallback(() => {
    goToStep(stepIndex - 1);
  }, [goToStep, stepIndex]);

  return (
    <PresentationContext.Provider
      value={{
        isActive,
        stepIndex,
        slides: DEMO_SLIDES,
        startPresentation,
        stopPresentation,
        goToStep,
        nextStep,
        prevStep,
      }}
    >
      {children}
    </PresentationContext.Provider>
  );
}

export function usePresentation(): PresentationContextValue {
  const ctx = useContext(PresentationContext);
  if (!ctx) {
    throw new Error("usePresentation must be used inside PresentationProvider");
  }
  return ctx;
}

export function PresentationHud() {
  const {
    isActive,
    stepIndex,
    slides,
    stopPresentation,
    goToStep,
    nextStep,
    prevStep,
  } = usePresentation();
  const { loginAsDemo } = useAuth();
  const queryClient = useQueryClient();
  const [minimized, setMinimized] = useState(false);
  const [resetting, setResetting] = useState(false);

  useEffect(() => {
    if (!isActive) return;
    function handleKey(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT")
      ) {
        return;
      }
      if (e.key === "ArrowRight") nextStep();
      if (e.key === "ArrowLeft") prevStep();
      if (e.key === "Escape") stopPresentation();
    }
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [isActive, nextStep, prevStep, stopPresentation]);

  if (!isActive) return null;

  const slide = slides[stepIndex];
  const isFirst = stepIndex === 0;
  const isLast = stepIndex === slides.length - 1;

  async function handleResetDemo() {
    setResetting(true);
    try {
      await loginAsDemo(true);
      await queryClient.invalidateQueries();
      goToStep(0);
    } finally {
      setResetting(false);
    }
  }

  if (minimized) {
    return (
      <div className="fixed bottom-4 right-4 z-50">
        <button
          type="button"
          onClick={() => setMinimized(false)}
          className="inline-flex items-center gap-2 rounded-full border border-indigo-500/40 bg-slate-900/95 px-4 py-2 text-xs font-semibold text-white shadow-xl backdrop-blur-md transition-transform hover:scale-105"
        >
          <Presentation className="h-3.5 w-3.5 text-indigo-400" />
          Demo {stepIndex + 1}/{slides.length}
          <Maximize2 className="h-3 w-3 opacity-70" />
        </button>
      </div>
    );
  }

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex justify-center px-4">
      <div className="animate-fade-up pointer-events-auto w-full max-w-3xl rounded-2xl border border-slate-200/90 bg-white/95 p-4 shadow-2xl backdrop-blur-md dark:border-slate-700/80 dark:bg-slate-900/95">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-2.5 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded-full bg-indigo-600 px-2.5 py-0.5 text-[11px] font-semibold text-white">
              <Sparkles className="h-3 w-3" />
              Presentation Mode
            </span>
            <span className="text-xs font-semibold text-slate-800 dark:text-slate-100">
              {slide.title}
            </span>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={resetting}
              onClick={handleResetDemo}
              title="Reset demo account data"
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <RotateCcw className={resetting ? "h-3 w-3 animate-spin" : "h-3 w-3"} />
              {resetting ? "Resetting…" : "Reset Data"}
            </button>
            <button
              type="button"
              onClick={() => setMinimized(true)}
              aria-label="Minimize presenter bar"
              className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
            >
              <Minimize2 className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={stopPresentation}
              aria-label="Exit presentation mode"
              className="rounded-md p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-950/50 dark:hover:text-rose-400"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        <div className="mt-2.5 space-y-1.5">
          <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-200">
            {slide.talkingPoint}
          </p>
          <p className="text-[11px] font-medium text-indigo-600 dark:text-indigo-400">
            Try this: {slide.cue}
          </p>
        </div>

        <div className="mt-3 flex items-center justify-between gap-3">
          <div className="flex items-center gap-1.5">
            {slides.map((s, idx) => (
              <button
                key={s.id}
                type="button"
                onClick={() => goToStep(idx)}
                aria-label={`Go to ${s.title}`}
                className={`h-2 rounded-full transition-all ${
                  idx === stepIndex
                    ? "w-6 bg-indigo-600 dark:bg-indigo-400"
                    : "w-2 bg-slate-300 hover:bg-slate-400 dark:bg-slate-700 dark:hover:bg-slate-600"
                }`}
              />
            ))}
            <span className="ml-1.5 text-[11px] text-slate-400">
              {stepIndex + 1} / {slides.length} · Use ← / → keys
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={isFirst}
              onClick={prevStep}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Prev
            </button>
            {isLast ? (
              <button
                type="button"
                onClick={stopPresentation}
                className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                Finish Demo
              </button>
            ) : (
              <button
                type="button"
                onClick={nextStep}
                className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
