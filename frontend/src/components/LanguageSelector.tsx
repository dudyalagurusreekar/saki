"use client";

import React from "react";

export type LanguageMode = "AUTO" | "EN" | "TE" | "KN";

export const LANGUAGE_OPTIONS: Array<{
  id: LanguageMode;
  shortLabel: string;
  label: string;
  speechLang: string;
}> = [
  { id: "AUTO", shortLabel: "AUTO", label: "Auto", speechLang: "auto" },
  { id: "EN", shortLabel: "EN", label: "English", speechLang: "en" },
  { id: "TE", shortLabel: "తెలుగు", label: "తెలుగు", speechLang: "te" },
  { id: "KN", shortLabel: "ಕನ್ನಡ", label: "ಕನ್ನಡ", speechLang: "kn" },
];

export function languageModeToSpeechLang(mode: LanguageMode | string | undefined): string {
  switch ((mode || "AUTO").toUpperCase()) {
    case "EN":
      return "en";
    case "TE":
      return "te";
    case "KN":
      return "kn";
    default:
      return "auto";
  }
}

interface LanguageSelectorProps {
  value: LanguageMode;
  onChange: (mode: LanguageMode) => void;
  variant?: "dark" | "light";
  testIdPrefix?: string;
}

export function LanguageSelector({
  value,
  onChange,
  variant = "dark",
  testIdPrefix = "lang-btn",
}: LanguageSelectorProps) {
  const isDark = variant === "dark";

  return (
    <div
      role="group"
      aria-label="Response Language Mode"
      className={`inline-flex items-center rounded-xl p-1 border gap-0.5 ${
        isDark
          ? "bg-slate-900/90 border-slate-700/70"
          : "bg-white/90 border-sky-300/70 shadow-xs"
      }`}
    >
      {LANGUAGE_OPTIONS.map((opt) => {
        const active = value === opt.id;
        return (
          <button
            key={opt.id}
            type="button"
            data-testid={`${testIdPrefix}-${opt.id.toLowerCase()}`}
            onClick={() => onChange(opt.id)}
            title={`Language: ${opt.label}`}
            className={`px-2 py-1 rounded-lg text-[11px] font-mono font-bold transition-colors duration-150 ${
              active
                ? opt.id === "TE"
                  ? isDark
                    ? "bg-amber-950/90 text-amber-300 border border-amber-500/50"
                    : "bg-amber-500 text-white"
                  : opt.id === "KN"
                  ? isDark
                    ? "bg-purple-950/90 text-purple-300 border border-purple-500/50"
                    : "bg-purple-600 text-white"
                  : isDark
                  ? "bg-cyan-950/90 text-cyan-300 border border-cyan-500/50"
                  : "bg-sky-600 text-white"
                : isDark
                ? "text-slate-300 hover:text-white hover:bg-slate-800/80 border border-transparent"
                : "text-slate-600 hover:text-slate-900 hover:bg-sky-100/70 border border-transparent"
            }`}
          >
            {opt.shortLabel}
          </button>
        );
      })}
    </div>
  );
}

export default LanguageSelector;
