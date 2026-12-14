import type { Metadata } from "next";
import type { ReactNode } from "react";

import { Providers } from "@/components/providers";

import "./globals.css";

export const metadata: Metadata = {
  title: "Tempo — AI Weekly Scheduler",
  description: "AI-powered weekly scheduling system",
};

const THEME_INIT_SCRIPT = `
(function() {
  try {
    var stored = localStorage.getItem('tempo_theme');
    var palette = 'indigo';
    var isDark = false;
    if (stored) {
      if (stored === 'dark' || stored === 'light') {
        isDark = stored === 'dark';
      } else {
        var parts = stored.split(':');
        if (parts[0]) palette = parts[0];
        isDark = parts[1] === 'dark';
      }
    } else {
      isDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    }
    document.documentElement.dataset.palette = palette;
    if (isDark) document.documentElement.classList.add('dark');
  } catch (e) {}
})();
`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
