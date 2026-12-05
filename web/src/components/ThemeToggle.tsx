"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";

// Bouton clair / sombre. Le script de layout.tsx pose le thème avant le rendu ; ici on le lit puis on le bascule.
export default function ThemeToggle({ className = "" }: { className?: string }) {
  const [theme, setTheme] = useState<"light" | "dark" | null>(null);
  useEffect(() => setTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light"), []);
  const next = theme === "dark" ? "light" : "dark";
  const toggle = () => {
    document.documentElement.dataset.theme = next;
    localStorage.setItem("sentinelle-theme", next);
    setTheme(next);
  };
  return (
    <button
      onClick={toggle}
      aria-label={next === "dark" ? "Passer en mode sombre" : "Passer en mode clair"}
      className={`relative grid h-9 w-9 place-items-center overflow-hidden rounded-full border border-line bg-panel text-ink transition hover:border-muted ${className}`}
    >
      <AnimatePresence mode="wait" initial={false}>
        <motion.span
          key={theme ?? "x"}
          initial={{ y: 14, opacity: 0, rotate: -40 }}
          animate={{ y: 0, opacity: 1, rotate: 0 }}
          exit={{ y: -14, opacity: 0, rotate: 40 }}
          transition={{ duration: 0.2 }}
          aria-hidden
        >
          {theme === "dark" ? "☀" : "☾"}
        </motion.span>
      </AnimatePresence>
    </button>
  );
}
