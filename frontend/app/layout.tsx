import type { Metadata } from "next";
import { Anek_Devanagari } from "next/font/google";
import type { ReactNode } from "react";

import "./globals.css";

// One family for both scripts, so English and Nepali category names match.
const anek = Anek_Devanagari({
  subsets: ["latin", "devanagari"],
  axes: ["wdth"],
  variable: "--font-anek",
});

export const metadata: Metadata = {
  title: { default: "News Agent", template: "%s | News Agent" },
  description: "Your news, summarized and sorted into your own categories.",
};

/** Seconds a page may take on Vercel; longer than the API timeout in lib/api.ts. */
export const maxDuration = 90;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={anek.variable}>
      <body className="font-sans">
        <div className="mx-auto max-w-4xl px-3 pb-16 sm:px-6">{children}</div>
      </body>
    </html>
  );
}
