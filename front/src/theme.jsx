import React, { useState } from "react";

// Thème clair ou sombre. Au premier lancement, on suit le réglage du système ;
// ensuite, le choix est gardé dans le navigateur.
const KEY = "sentinelle-theme";

function initial() {
  const saved = localStorage.getItem(KEY);
  if (saved === "light" || saved === "dark") return saved;
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/** À appeler avant le premier rendu, pour éviter un éclair de la mauvaise couleur. */
export function applyInitialTheme() {
  document.documentElement.dataset.theme = initial();
}

export function ThemeToggle() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || initial());
  const next = theme === "dark" ? "light" : "dark";
  const toggle = () => {
    document.documentElement.dataset.theme = next;
    localStorage.setItem(KEY, next);
    setTheme(next);
  };
  return (
    <button
      className="theme-btn"
      onClick={toggle}
      aria-label={next === "dark" ? "Passer en mode sombre" : "Passer en mode clair"}
      title={next === "dark" ? "Mode sombre" : "Mode clair"}
    >
      {theme === "dark" ? "☀" : "☾"}
    </button>
  );
}
