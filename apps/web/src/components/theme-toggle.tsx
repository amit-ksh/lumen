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

const choices = {
  system: { label: "System theme", icon: ComputerIcon, next: "light" },
  light: { label: "Light theme", icon: Sun01Icon, next: "dark" },
  dark: { label: "Dark theme", icon: Moon02Icon, next: "system" },
} as const;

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
  const choice = useSyncExternalStore<ThemeChoice>(
    subscribe,
    current,
    () => "system",
  );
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
  const item = choices[choice];
  const next = choices[item.next];
  const label = `${item.label}. Switch to ${next.label.toLowerCase()}`;
  return (
    <button
      type="button"
      className="icon-button theme-toggle"
      aria-label={label}
      title={label}
      onClick={() => pick(item.next)}
    >
      <Icon icon={item.icon} size={19} strokeWidth={2} />
    </button>
  );
}
