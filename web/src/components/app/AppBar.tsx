"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "motion/react";
import Logo from "@/components/Logo";
import ThemeToggle from "@/components/ThemeToggle";
import { useSentinelle } from "@/lib/store";

const LINKS = [
  { href: "/salle", label: "Salle de contrôle", short: "Salle" },
  { href: "/tableau", label: "Tableau de bord", short: "Tableau" },
];

// En-tête de l'app. Les badges disent toujours ce qui est réel (docs/CONTRATS.md §1).
export default function AppBar() {
  const path = usePathname();
  const { simNow } = useSentinelle();
  const clock = simNow ? new Date(simNow).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) : "--:--";
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-[color-mix(in_srgb,var(--bg)_85%,transparent)] backdrop-blur-xl">
      <div className="mx-auto flex max-w-[1500px] items-center gap-3 px-4 py-3 sm:gap-6 sm:px-5">
        <Logo compact />
        <nav className="flex gap-1 rounded-full bg-panel-2 p-1">
          {LINKS.map((l) => {
            const on = path === l.href;
            return (
              <Link key={l.href} href={l.href} className={`relative whitespace-nowrap rounded-full px-3 py-1.5 text-[14px] sm:px-4 font-medium transition ${on ? "text-ink" : "text-muted hover:text-ink"}`}>
                {on && <motion.span layoutId="nav-pill" className="absolute inset-0 rounded-full bg-panel shadow-card" transition={{ type: "spring", stiffness: 400, damping: 32 }} />}
                <span className="relative hidden sm:inline">{l.label}</span>
                <span className="relative sm:hidden">{l.short}</span>
              </Link>
            );
          })}
        </nav>
        <Badges className="ml-auto hidden lg:flex" />
        <div className="ml-auto flex items-center gap-3 lg:ml-0">
          <div className="text-right leading-none">
            <span className="hidden text-[10px] font-semibold sm:block uppercase tracking-wider text-muted">Heure simulée</span>
            <span className="font-mono text-[17px] tabular-nums sm:text-[20px]">{clock}</span>
          </div>
          <ThemeToggle />
        </div>
      </div>
      {/* Sous lg, les badges passent sur une ligne à part : ils doivent toujours dire ce qui est réel. */}
      <Badges className="flex flex-wrap gap-1.5 px-4 pb-2.5 lg:hidden" />
    </header>
  );
}

function Badges({ className }: { className: string }) {
  const { mode, health } = useSentinelle();
  return (
    <div className={`items-center gap-2 ${className}`}>
      <Badge tone={mode === "live" ? "green" : mode === "demo" ? "amber" : "muted"}>
        {mode === "live" ? "En direct" : mode === "demo" ? "Démo hors ligne" : "Connexion…"}
      </Badge>
      {health && (
        <>
          <Badge tone="muted">LLM : {health.llm}</Badge>
          <Badge tone="muted">Prévision : {health.forecaster}</Badge>
        </>
      )}
    </div>
  );
}

function Badge({ children, tone }: { children: React.ReactNode; tone: "green" | "amber" | "muted" }) {
  const dot = tone === "green" ? "bg-green" : tone === "amber" ? "bg-amber" : "bg-muted";
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-panel px-2.5 py-1 text-[12px] font-medium text-muted">
      <span className={`h-1.5 w-1.5 rounded-full ${dot} ${tone === "green" ? "animate-pulse" : ""}`} />
      {children}
    </span>
  );
}
