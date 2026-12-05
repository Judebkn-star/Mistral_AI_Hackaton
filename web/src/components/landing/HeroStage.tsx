"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useScroll, useTransform } from "motion/react";

// La scène animée de l'accueil : une enquête complète en une boucle de 12 secondes.
// Phases : 0 courbe normale, 1 la courbe sort, 2 le terminal raisonne, 3 le Critique valide, 4 le téléphone, 5 validé.
const PHASES = [0, 1800, 3200, 6400, 8000, 10200];
const LOOP = 12500;

function usePhase() {
  const [phase, setPhase] = useState(0);
  useEffect(() => {
    let timers: ReturnType<typeof setTimeout>[] = [];
    const run = () => {
      timers = PHASES.map((at, i) => setTimeout(() => setPhase(i), at));
      timers.push(setTimeout(run, LOOP));
    };
    run();
    return () => timers.forEach(clearTimeout);
  }, []);
  return phase;
}

export default function HeroStage() {
  const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start end", "start 30%"] });
  const scale = useTransform(scrollYProgress, [0, 1], [0.9, 1]);
  const rotateX = useTransform(scrollYProgress, [0, 1], [14, 0]);
  const phase = usePhase();

  return (
    <div ref={ref} className="mx-auto w-full max-w-[1240px] px-4 [perspective:1600px]">
      <motion.div
        style={{ scale, rotateX }}
        className="stage relative h-[560px] overflow-hidden rounded-[28px] border border-line shadow-card sm:h-[620px]"
      >
        <Network phase={phase} />
        <ControlWindow phase={phase} />
        <Phone phase={phase} />
        <Terminal phase={phase} />
        <CriticToast phase={phase} />
      </motion.div>
    </div>
  );
}

/* ---------- Réseau de causes en fond ---------- */

// Arrondi à 2 décimales : le serveur et le navigateur calculent Math.sin avec d'infimes écarts,
// ce qui casserait l'hydratation.
const r2 = (v: number) => Math.round(v * 100) / 100;
const rand = (i: number) => {
  const x = Math.sin(i * 91.17) * 10000;
  return r2(x - Math.floor(x));
};
const DOTS = Array.from({ length: 70 }, (_, i) => ({
  x: r2(8 + rand(i) * 84),
  y: r2(6 + rand(i + 100) * 60),
  r: r2(1.2 + rand(i + 200) * 2.6),
  d: r2(3 + rand(i + 300) * 4),
}));
const LABELS = [
  { x: 46, y: 13, text: "Déploiement payment v2.3", show: [1, 2, 3, 4, 5] },
  { x: 16, y: 88, text: "Pool Redis 50 → 5", show: [0, 1] },
  { x: 40, y: 92, text: "Trafic ×3 sans événement", show: [0, 1, 2] },
  { x: 60, y: 6, text: "Base de données saine", show: [2, 3] },
];

function Network({ phase }: { phase: number }) {
  return (
    <div className="pointer-events-none absolute inset-0">
      <svg className="absolute inset-0 h-full w-full" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
        {DOTS.slice(0, 26).map((d, i) => {
          const e = DOTS[(i * 7 + 3) % DOTS.length];
          return <line key={i} x1={d.x} y1={d.y} x2={e.x} y2={e.y} stroke="var(--accent)" strokeOpacity={0.12} strokeWidth={0.08} />;
        })}
      </svg>
      {DOTS.map((d, i) => (
        <motion.span
          key={i}
          className="absolute rounded-full bg-accent"
          style={{ left: `${d.x}%`, top: `${d.y}%`, width: `${r2(d.r * 2)}px`, height: `${r2(d.r * 2)}px`, opacity: r2(0.25 + d.r / 10) }}
          animate={{ y: [0, -6, 0], opacity: [r2(0.25 + d.r / 10), 0.6, r2(0.25 + d.r / 10)] }}
          transition={{ duration: d.d, repeat: Infinity, ease: "easeInOut", delay: rand(i + 9) * 2 }}
        />
      ))}
      {LABELS.map((l) => (
        <motion.span
          key={l.text}
          className="absolute -translate-x-1/2 whitespace-nowrap text-[13px] font-semibold text-white/75"
          style={{ left: `${l.x}%`, top: `${l.y}%` }}
          animate={{ opacity: l.show.includes(phase) ? 1 : 0.15, scale: l.show.includes(phase) ? 1 : 0.96 }}
          transition={{ duration: 0.6 }}
        >
          {l.text}
        </motion.span>
      ))}
    </div>
  );
}

/* ---------- Fenêtre de la salle de contrôle ---------- */

const W = 520, H = 170;
const NORMAL = Array.from({ length: 34 }, (_, i) => r2(118 + Math.sin(i / 3) * 6 + (rand(i + 50) - 0.5) * 8));
const pathOf = (ys: number[]) => ys.map((y, i) => `${i ? "L" : "M"}${r2((i / 39) * W)},${y}`).join(" ");
const SPIKE = [...NORMAL, 70, 34, 28, 31, 26, 29];

function ControlWindow({ phase }: { phase: number }) {
  const out = phase >= 1;
  return (
    <motion.div
      initial={{ opacity: 0, y: 40 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
      className="absolute left-1/2 top-[30%] w-[min(600px,82%)] -translate-x-1/2 rounded-2xl border border-line bg-panel shadow-card"
    >
      <div className="flex items-center gap-1.5 border-b border-line px-4 py-2.5">
        <i className="h-2.5 w-2.5 rounded-full bg-[#ff5f57]" />
        <i className="h-2.5 w-2.5 rounded-full bg-[#febc2e]" />
        <i className="h-2.5 w-2.5 rounded-full bg-[#28c840]" />
        <span className="ml-3 text-[12px] text-muted">Sentinelle · salle de contrôle</span>
      </div>
      <div className="p-4">
        <div className="flex items-center justify-between">
          <span className="text-[14px] font-semibold">#inc-payment-v23</span>
          <AnimatePresence>
            {out && (
              <motion.span
                initial={{ opacity: 0, scale: 0.8 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0 }}
                className="rounded-full bg-red-soft px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-red"
              >
                Hors fourchette · 23 %
              </motion.span>
            )}
          </AnimatePresence>
        </div>
        <svg viewBox={`0 0 ${W} ${H}`} className="mt-3 h-auto w-full" aria-label="Erreurs de payment et fourchette Timestral">
          {[40, 85, 130].map((y) => (
            <line key={y} x1={0} x2={W} y1={y} y2={y} stroke="var(--line)" />
          ))}
          <path d={`M0,104 L${W},104 L${W},134 L0,134 Z`} fill="var(--band)" />
          <motion.path
            key={out ? "spike" : "normal"}
            d={pathOf(out ? SPIKE : NORMAL)}
            fill="none"
            stroke={out ? "var(--red)" : "var(--ink)"}
            strokeWidth={2}
            strokeLinejoin="round"
            initial={{ pathLength: out ? 0.8 : 0 }}
            animate={{ pathLength: 1 }}
            transition={{ duration: out ? 0.9 : 1.6, ease: "easeInOut" }}
          />
          {out && (
            <motion.circle
              cx={(39 / 39) * W - 2}
              cy={29}
              r={5}
              fill="var(--red)"
              initial={{ scale: 0 }}
              animate={{ scale: [1, 1.6, 1] }}
              transition={{ duration: 1.2, repeat: Infinity }}
            />
          )}
        </svg>
        <div className="mt-2 flex gap-4 text-[11px] text-muted">
          <span className="flex items-center gap-1.5"><i className="h-2 w-3.5 rounded-sm bg-[var(--band)]" />Fourchette Timestral</span>
          <span className="flex items-center gap-1.5"><i className="h-0.5 w-3.5 bg-ink" />Mesuré</span>
          <span className="flex items-center gap-1.5"><i className="h-0.5 w-3.5 bg-red" />Hors fourchette</span>
        </div>
      </div>
    </motion.div>
  );
}

/* ---------- Terminal de l'Orchestrateur ---------- */

const LINES = [
  { b: "Pourquoi.", t: " 35 % d'erreurs sur v2.3, 0,4 % sur v2.2, même endpoint /charge." },
  { b: "Écarté.", t: " Base saine, trafic normal, aucun autre changement en 90 min." },
  { b: "Proposition.", t: " Retour arrière vers v2.2. Sans action : 1 900 à 2 600 paiements en échec par heure." },
];

function Typed({ text, active }: { text: string; active: boolean }) {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!active) return setN(0);
    let i = 0;
    const id = setInterval(() => {
      i += 2;
      setN(Math.min(i, text.length));
      if (i >= text.length) clearInterval(id);
    }, 18);
    return () => clearInterval(id);
  }, [active, text]);
  return <>{text.slice(0, n)}</>;
}

function Terminal({ phase }: { phase: number }) {
  const shown = phase >= 2 ? (phase >= 3 ? 3 : 2) : 0;
  return (
    <motion.div
      initial={{ opacity: 0, x: 40 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ duration: 0.9, delay: 0.25, ease: [0.22, 1, 0.36, 1] }}
      className="absolute right-[3%] top-[12%] hidden w-[330px] rounded-2xl bg-term p-4 font-mono text-[11.5px] leading-relaxed text-term-ink shadow-card md:block"
    >
      <div className="mb-3 flex items-center gap-1.5 text-[10.5px] text-term-muted">
        <i className="h-2 w-2 rounded-full bg-[#ff5f57]" />
        <i className="h-2 w-2 rounded-full bg-[#febc2e]" />
        <i className="h-2 w-2 rounded-full bg-[#28c840]" />
        <span className="ml-2">orchestrateur · mistral-large-4</span>
      </div>
      <div className="min-h-[150px] space-y-2.5">
        {phase < 2 && <p className="text-term-muted">En attente d'une anomalie…</p>}
        {LINES.slice(0, shown).map((l, i) => (
          <p key={i}>
            <b className="text-white">{l.b}</b>
            <span className="text-term-ink/85">
              <Typed text={l.t} active={shown > i} />
            </span>
          </p>
        ))}
        {phase >= 2 && phase < 4 && <motion.span className="inline-block h-3.5 w-2 bg-accent" animate={{ opacity: [1, 0, 1] }} transition={{ duration: 0.9, repeat: Infinity }} />}
      </div>
      <p className="mt-3 border-t border-white/10 pt-2 text-[10.5px] text-term-muted">2,4 s · 0,0041 $ · masquage IP et e-mails actif</p>
    </motion.div>
  );
}

/* ---------- Le téléphone ---------- */

function Phone({ phase }: { phase: number }) {
  const ask = phase >= 4;
  const done = phase >= 5;
  return (
    <motion.div
      initial={{ opacity: 0, x: -40 }}
      animate={{ opacity: 1, x: 0, y: [0, -6, 0] }}
      transition={{ opacity: { duration: 0.9, delay: 0.15 }, x: { duration: 0.9, delay: 0.15 }, y: { duration: 6, repeat: Infinity, ease: "easeInOut" } }}
      className="absolute left-[4%] top-[18%] hidden w-[220px] rounded-[30px] border border-line bg-panel p-3 shadow-card sm:block"
    >
      <div className="flex items-center justify-between px-2 pb-2 text-[11px] font-semibold">
        <span>03:42</span>
        <span className="h-1.5 w-12 rounded-full bg-panel-2" />
        <span>●●●</span>
      </div>
      <div className="min-h-[250px] rounded-[22px] bg-panel-2 p-3">
        <AnimatePresence mode="wait">
          {!ask ? (
            <motion.div key="idle" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="pt-16 text-center text-[12px] text-muted">
              <div className="mx-auto mb-3 h-10 w-10 rounded-full border-2 border-line border-t-accent animate-spin" />
              Les agents enquêtent…
            </motion.div>
          ) : (
            <motion.div key="ask" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="flex flex-col gap-3">
              <span className="text-[10px] font-bold uppercase tracking-wider text-accent">Décision à valider</span>
              <p className="font-serif text-[21px] leading-tight">Retour arrière de payment v2.3 vers v2.2</p>
              <p className="text-[11px] text-muted">Orchestrateur et Critique d'accord. 1 900 à 2 600 paiements par heure en jeu.</p>
              <div className="relative mt-1">
                {!done && (
                  <motion.span
                    className="absolute inset-0 rounded-xl bg-accent"
                    animate={{ scale: [1, 1.12], opacity: [0.5, 0] }}
                    transition={{ duration: 1.3, repeat: Infinity }}
                  />
                )}
                <motion.div
                  animate={done ? { scale: [1, 0.94, 1] } : {}}
                  className={`relative rounded-xl py-3 text-center text-[14px] font-semibold ${done ? "bg-green text-white" : "bg-accent text-accent-ink"}`}
                >
                  {done ? "Validé ✓" : "Oui, je valide"}
                </motion.div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </motion.div>
  );
}

/* ---------- Bulle du Critique ---------- */

function CriticToast({ phase }: { phase: number }) {
  return (
    <AnimatePresence>
      {phase >= 3 && phase < 5 && (
        <motion.div
          initial={{ opacity: 0, y: 20, scale: 0.95 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 10 }}
          className="absolute bottom-[7%] right-[6%] flex max-w-[300px] items-start gap-3 rounded-2xl border border-line bg-panel p-3 shadow-card"
        >
          <span className="chip-critic grid h-8 w-8 flex-none place-items-center rounded-[9px] text-[13px] font-bold">C</span>
          <div className="text-[12.5px]">
            <p className="font-semibold">
              Critique <span className="ml-1 text-[10.5px] font-bold uppercase tracking-wider text-green">d'accord</span>
            </p>
            <p className="text-muted">Les chiffres concordent. Aucune autre cause dans les événements.</p>
          </div>
        </motion.div>
      )}
      {phase >= 5 && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0 }}
          className="absolute bottom-[7%] right-[6%] rounded-full border border-line bg-panel px-4 py-2 text-[12.5px] font-medium shadow-card"
        >
          <span className="mr-2 inline-block h-2 w-2 rounded-full bg-green" />
          Action lancée dans le bac à sable · équipe paiement prévenue
        </motion.div>
      )}
    </AnimatePresence>
  );
}
