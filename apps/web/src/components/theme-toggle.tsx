"use client";

import { useSyncExternalStore } from "react";
import {
  ComputerIcon,
  Moon02Icon,
  Sun01Icon,
} from "@hugeicons/core-free-icons";
import { Icon } from "./ui";

export type ThemeChoice = "light" | "dark" | "system";
export const THEME_KEY = "lumen-theme";

function apply(choice: ThemeChoice) {
  const root = document.documentElement;
  if (choice === "system") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", choice);
}

const choices = [
  { id: "light", label: "Use light theme", icon: Sun01Icon },
  { id: "system", label: "Use system theme", icon: ComputerIcon },
  { id: "dark", label: "Use dark theme", icon: Moon02Icon },
] as const;

const listeners = new Set<() => void>();
function subscribe(callback: () => void) {
  listeners.add(callback);
  return () => void listeners.delete(callback);
}
function current(): ThemeChoice {
  const value = document.documentElement.getAttribute("data-theme");
  return value === "light" || value === "dark" ? value : "system";
}

export function ThemeToggle() {
  // The inline script in layout.tsx already applied the stored choice.
  const choice = useSyncExternalStore(subscribe, current, () => "system");
  function pick(next: ThemeChoice) {
    apply(next);
    listeners.forEach((listener) => listener());
    try {
      if (next === "system") localStorage.removeItem(THEME_KEY);
      else localStorage.setItem(THEME_KEY, next);
    } catch {
      /* the choice still applies for this page view */
    }
  }
  return (
    <div className="theme-toggle" role="group" aria-label="Theme">
      {choices.map((item) => (
        <button
          key={item.id}
          type="button"
          aria-label={item.label}
          title={item.label}
          aria-pressed={choice === item.id}
          onClick={() => pick(item.id)}
        >
          <Icon icon={item.icon} size={18} strokeWidth={2} />
        </button>
      ))}
    </div>
  );
}
