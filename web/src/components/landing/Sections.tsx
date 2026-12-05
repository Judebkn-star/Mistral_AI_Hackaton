"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AnimatePresence, motion, useScroll, useTransform } from "motion/react";
import Logo from "@/components/Logo";
import ThemeToggle from "@/components/ThemeToggle";
import Reveal from "@/components/Reveal";
import CountUp from "@/components/CountUp";

/* ---------- Barre de navigation ---------- */

export function SiteNav() {
  const { scrollY } = useScroll();
  const border = useTransform(scrollY, [0, 40], ["rgba(0,0,0,0)", "var(--line)"]);
  return (
    <motion.header
      style={{ borderColor: border }}
      className="sticky top-0 z-30 border-b bg-[color-mix(in_srgb,var(--bg)_82%,transparent)] backdrop-blur-xl"
    >
      <div className="mx-auto flex max-w-[1240px] items-center gap-8 px-6 py-4">
        <Logo />
        <nav className="hidden items-center gap-1 text-[15px] font-medium text-muted md:flex">
          {[
            ["#comment", "Comment ça marche"],
            ["#preuves", "Les preuves"],
            ["#garde-fous", "Garde-fous"],
            ["#stack", "Sous le capot"],
          ].map(([h, l]) => (
            <a key={h} href={h} className="rounded-full px-3.5 py-2 transition hover:bg-panel-2 hover:text-ink">
              {l}
            </a>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <ThemeToggle />
          <Link href="/tableau" className="hidden rounded-full bg-panel-2 px-4 py-2 text-[15px] font-medium transition hover:bg-line sm:block">
            Tableau de bord
          </Link>
          <Link href="/salle" className="whitespace-nowrap rounded-full bg-accent px-4 py-2 text-[15px] font-semibold text-accent-ink shadow-[0_8px_20px_var(--accent-soft)] transition hover:brightness-105">
            Lancer la démo
          </Link>
        </div>
      </div>
    </motion.header>
  );
}

/* ---------- Titre principal ---------- */

const word = { hidden: { opacity: 0, y: 30, filter: "blur(8px)" }, show: { opacity: 1, y: 0, filter: "blur(0px)" } };

export function HeroText() {
  const l1 = "L'agent d'astreinte".split(" ");
  const l2 = "qui enquête pour vous.".split(" ");
  return (
    <div className="mx-auto max-w-[980px] px-6 pb-14 pt-16 text-center sm:pt-24">
      <motion.a
        href="#comment"
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6 }}
        className="mx-auto mb-8 inline-flex items-center gap-2 rounded-full border border-line bg-panel px-3.5 py-1.5 text-[13px] font-medium text-muted shadow-card transition hover:text-ink"
      >
        <span className="h-2 w-2 rounded-full bg-accent" />
        Hackathon Mistral × ClickHouse · Track 2
        <span aria-hidden>→</span>
      </motion.a>
      <motion.h1
        initial="hidden"
        animate="show"
        transition={{ staggerChildren: 0.07, delayChildren: 0.1 }}
        className="font-serif text-[52px] leading-[0.98] tracking-[-0.02em] sm:text-[88px]"
      >
        <span className="block">
          {l1.map((w, i) => (
            <motion.span key={i} variants={word} transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }} className="mr-[0.22em] inline-block">
              {w}
            </motion.span>
          ))}
        </span>
        <span className="block">
          {l2.map((w, i) => (
            <motion.span
              key={i}
              variants={word}
              transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
              className={`mr-[0.22em] inline-block ${w === "enquête" ? "italic text-accent" : ""}`}
            >
              {w}
            </motion.span>
          ))}
        </span>
      </motion.h1>
      <motion.p
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.8, delay: 0.7 }}
        className="mx-auto mt-7 max-w-[700px] text-[19px] leading-relaxed text-muted sm:text-[21px]"
      >
        Timestral prévoit chaque service. Quand la réalité sort de la fourchette, des agents Mistral enquêtent, débattent et
        chiffrent le correctif. Vous validez d'un geste, sur votre téléphone.
      </motion.p>
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.8, delay: 0.85 }}
        className="mt-9 flex flex-wrap justify-center gap-3"
      >
        <Link href="/salle" className="rounded-full bg-accent px-7 py-3.5 text-[17px] font-semibold text-accent-ink shadow-[0_10px_28px_var(--accent-soft)] transition hover:-translate-y-0.5 hover:brightness-105">
          Lancer la démo
        </Link>
        <a href="#preuves" className="rounded-full bg-panel-2 px-7 py-3.5 text-[17px] font-semibold transition hover:-translate-y-0.5 hover:bg-line">
          Voir les preuves
        </a>
      </motion.div>
    </div>
  );
}

/* ---------- Comment ça marche ---------- */

function useLoop(steps: number, every: number) {
  const [i, setI] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setI((x) => (x + 1) % steps), every);
    return () => clearInterval(id);
  }, [steps, every]);
  return i;
}

function MiniForecast() {
  const i = useLoop(2, 2600);
  const base = "M0,62 C30,58 50,66 80,60 C110,54 130,64 160,58";
  return (
    <svg viewBox="0 0 240 110" className="h-full w-full" aria-hidden>
      <path d="M0,46 C80,40 160,50 240,44 L240,80 C160,86 80,76 0,82 Z" fill="var(--band)" />
      <motion.path
        key={i}
        d={i ? `${base} C185,52 200,20 240,14` : `${base} C185,54 210,60 240,58`}
        fill="none"
        stroke={i ? "var(--red)" : "var(--ink)"}
        strokeWidth={2.2}
        initial={{ pathLength: 0 }}
        animate={{ pathLength: 1 }}
        transition={{ duration: 1.4, ease: "easeInOut" }}
      />
      {i === 1 && <motion.circle cx={240} cy={14} r={5} fill="var(--red)" initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ delay: 1.3 }} />}
    </svg>
  );
}

function MiniDebate() {
  const i = useLoop(4, 1300);
  const bubbles = [
    { who: "O", cls: "chip-orch", text: "Retour arrière de v5.1 ?" },
    { who: "C", cls: "chip-critic", text: "Non : même latence sur v5.0." },
    { who: "J", cls: "chip-judge", text: "Capacité ×3, je tranche." },
  ];
  return (
    <div className="flex h-full flex-col justify-center gap-2 px-2">
      <AnimatePresence>
        {bubbles.slice(0, i).map((b) => (
          <motion.div key={b.text} initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} className="flex items-center gap-2">
            <span className={`${b.cls} grid h-6 w-6 flex-none place-items-center rounded-md text-[11px] font-bold`}>{b.who}</span>
            <span className="rounded-xl bg-panel px-2.5 py-1 text-[12px] shadow-card">{b.text}</span>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}

function MiniPhone() {
  const i = useLoop(2, 2000);
  return (
    <div className="grid h-full place-items-center">
      <div className="w-[120px] rounded-[18px] border border-line bg-panel p-2.5 shadow-card">
        <p className="mb-2 text-[10px] leading-tight text-muted">Retour arrière payment v2.3</p>
        <motion.div
          animate={i ? { scale: [1, 0.92, 1] } : { scale: 1 }}
          transition={{ duration: 0.35 }}
          className={`rounded-lg py-1.5 text-center text-[11px] font-semibold ${i ? "bg-green text-white" : "bg-accent text-accent-ink"}`}
        >
          {i ? "Validé ✓" : "Oui"}
        </motion.div>
      </div>
    </div>
  );
}

const STEPS = [
  { n: "01", title: "Timestral voit venir", text: "Chaque service a sa fourchette prévue toutes les 5 minutes. Dès que la mesure en sort deux fois de suite, l'incident naît.", art: <MiniForecast /> },
  { n: "02", title: "Les agents débattent", text: "L'Orchestrateur enquête en SQL et propose une action chiffrée. Le Critique la conteste avec les chiffres. Le Juge tranche s'il le faut.", art: <MiniDebate /> },
  { n: "03", title: "L'humain décide", text: "Une ligne, un bouton, sur le téléphone. Aucune action ne part sans ce oui, et elle part dans un bac à sable.", art: <MiniPhone /> },
];

export function HowItWorks() {
  return (
    <section id="comment" className="mx-auto max-w-[1240px] scroll-mt-24 px-6 py-28">
      <Reveal>
        <p className="text-[13px] font-semibold uppercase tracking-[0.12em] text-accent">Comment ça marche</p>
        <h2 className="mt-3 max-w-[760px] font-serif text-[44px] leading-[1.02] tracking-tight sm:text-[60px]">
          De l'anomalie à la décision, sans réveiller toute l'équipe.
        </h2>
      </Reveal>
      <div className="mt-14 grid gap-5 md:grid-cols-3">
        {STEPS.map((s, i) => (
          <Reveal key={s.n} delay={i * 0.12}>
            <motion.article whileHover={{ y: -6 }} transition={{ type: "spring", stiffness: 300, damping: 22 }} className="card h-full overflow-hidden">
              <div className="h-[170px] border-b border-line bg-panel-2 p-4">{s.art}</div>
              <div className="p-6">
                <span className="font-mono text-[12px] text-accent">{s.n}</span>
                <h3 className="mt-1 text-[22px] font-semibold tracking-tight">{s.title}</h3>
                <p className="mt-2 text-[15px] leading-relaxed text-muted">{s.text}</p>
              </div>
            </motion.article>
          </Reveal>
        ))}
      </div>
    </section>
  );
}

/* ---------- Les preuves ---------- */

export function Proof() {
  return (
    <section id="preuves" className="scroll-mt-24 border-y border-line bg-panel py-28">
      <div className="mx-auto max-w-[1240px] px-6">
        <Reveal>
          <p className="text-[13px] font-semibold uppercase tracking-[0.12em] text-accent">Les preuves</p>
          <h2 className="mt-3 max-w-[820px] font-serif text-[44px] leading-[1.02] tracking-tight sm:text-[60px]">
            Mesuré sur la vraie panne de la track 2 et sur nos pannes de démo, pas sur une maquette.
          </h2>
        </Reveal>
        <div className="mt-14 grid gap-px overflow-hidden rounded-[22px] border border-line bg-line md:grid-cols-2 lg:grid-cols-4">
          {[
            { big: <><CountUp to={4} /> <span className="text-muted">contre</span> <CountUp to={11} /></>, label: "fausses alertes avant la panne", note: "Timestral contre un seuil fixe, sur 48 séries de la boutique de démo." },
            { big: <>≈ <CountUp to={47800} /></>, label: "échecs de paiement évitables", note: "Si le retour arrière part dès l'alerte, sans délai humain. Chiffre réel, pas une prévision." },
            { big: <><CountUp to={2} /> <span className="text-muted">sur</span> <CountUp to={3} /></>, label: "causes exactes trouvées", note: "Évaluation réelle, un run par panne de démo. Le bon service et la bonne action 3 fois sur 3 ; le raté manque le numéro de version." },
            { big: <><CountUp to={4} /> ct</>, label: "le coût d'une enquête", note: "Mistral Large 4 et Small avec Timestral-209M : 0,040 $ et 47 s en moyenne, chaque appel tracé dans Langfuse." },
          ].map((x, i) => (
            <Reveal key={i} delay={i * 0.1} className="h-full">
              <div className="flex h-full flex-col gap-3 bg-panel p-8">
                <span className="font-serif text-[56px] leading-none tracking-tight">{x.big}</span>
                <span className="text-[17px] font-semibold">{x.label}</span>
                <span className="text-[14px] leading-relaxed text-muted">{x.note}</span>
              </div>
            </Reveal>
          ))}
        </div>
        <Reveal delay={0.2}>
          <p className="mt-6 max-w-[820px] text-[14px] leading-relaxed text-muted">
            Ce qu'on ne cache pas : sur cette panne, Timestral alerte en même temps que le seuil fixe. Il gagne en fausses alertes,
            pas en vitesse. L'évaluation des agents tient sur 3 runs seulement. Les ratés sont expliqués dans le tableau de bord.
          </p>
        </Reveal>
      </div>
    </section>
  );
}

/* ---------- Garde-fous ---------- */

export function Guardrails() {
  const items = [
    { t: "Rien ne part sans un oui", d: "Chaque action attend la validation d'un humain. Un compromis redemande le oui." },
    { t: "Lecture seule", d: "Les agents lisent ClickHouse avec un utilisateur limité : 5 tables, 5 secondes, 200 lignes." },
    { t: "Bac à sable", d: "Retour arrière, capacité et messages aux équipes partent dans un bac à sable, jamais en production." },
    { t: "Données masquées", d: "IP, e-mails et identifiants sont masqués avant Mistral et avant Langfuse." },
  ];
  return (
    <section id="garde-fous" className="mx-auto max-w-[1240px] scroll-mt-24 px-6 py-28">
      <div className="grid gap-12 md:grid-cols-[1fr_1.3fr]">
        <Reveal>
          <p className="text-[13px] font-semibold uppercase tracking-[0.12em] text-accent">Garde-fous</p>
          <h2 className="mt-3 font-serif text-[44px] leading-[1.02] tracking-tight sm:text-[56px]">Des agents qui s'arrêtent et demandent.</h2>
          <p className="mt-5 text-[17px] leading-relaxed text-muted">
            Sentinelle propose. L'humain dispose. Le menu d'actions est fixe : revenir en arrière, ajouter de la capacité, ou ne rien faire.
          </p>
        </Reveal>
        <div className="grid gap-4 sm:grid-cols-2">
          {items.map((x, i) => (
            <Reveal key={x.t} delay={i * 0.08}>
              <div className="card h-full p-6">
                <span className="grid h-9 w-9 place-items-center rounded-xl bg-accent-soft text-accent">
                  <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
                    <path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6l7-3z" strokeLinejoin="round" />
                    <path d="M9 12l2 2 4-4" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </span>
                <h3 className="mt-4 text-[18px] font-semibold">{x.t}</h3>
                <p className="mt-1.5 text-[15px] leading-relaxed text-muted">{x.d}</p>
              </div>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ---------- Sous le capot ---------- */

export function Stack() {
  const rows = [
    { k: "Timestral", v: "Prévoit débit, latence p95 et erreurs de chaque service, en local sur CPU, appelé depuis SQL." },
    { k: "Mistral Large 4", v: "L'Orchestrateur, qui enquête et rédige le correctif, et le Juge." },
    { k: "Mistral Small", v: "Le Critique, qui contre-vérifie chaque proposition avec les chiffres." },
    { k: "ClickHouse", v: "Stocke la télémétrie, chaque prévision avec son heure, et chaque sortie d'agent." },
    { k: "Langfuse", v: "Une trace par enquête, avec latence, coût et score « cause juste »." },
  ];
  return (
    <section id="stack" className="scroll-mt-24 border-t border-line py-28">
      <div className="mx-auto max-w-[1240px] px-6">
        <Reveal>
          <p className="text-[13px] font-semibold uppercase tracking-[0.12em] text-accent">Sous le capot</p>
          <h2 className="mt-3 font-serif text-[44px] leading-[1.02] tracking-tight sm:text-[56px]">Cinq briques, une trace par enquête.</h2>
        </Reveal>
        <div className="mt-12 divide-y divide-line border-y border-line">
          {rows.map((r, i) => (
            <Reveal key={r.k} delay={i * 0.05}>
              <div className="group grid gap-2 py-6 transition sm:grid-cols-[260px_1fr] sm:items-baseline">
                <span className="font-serif text-[30px] tracking-tight transition group-hover:text-accent">{r.k}</span>
                <span className="text-[17px] text-muted">{r.v}</span>
              </div>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ---------- Appel final et pied de page ---------- */

export function FinalCta() {
  return (
    <section className="px-4 pb-6">
      <div className="stage relative mx-auto max-w-[1240px] overflow-hidden rounded-[28px] px-6 py-24 text-center">
        <Reveal>
          <h2 className="mx-auto max-w-[900px] font-serif text-[46px] leading-[1.02] tracking-tight text-ink sm:text-[72px]">
            Timestral voit venir. Les agents débattent. L'humain décide.
          </h2>
          <Link href="/salle" className="mt-10 inline-block rounded-full bg-ink px-8 py-4 text-[17px] font-semibold text-bg transition hover:-translate-y-0.5">
            Ouvrir la salle de contrôle
          </Link>
        </Reveal>
      </div>
    </section>
  );
}

export function Footer() {
  return (
    <footer className="mx-auto flex max-w-[1240px] flex-wrap items-center gap-4 px-6 py-10 text-[14px] text-muted">
      <Logo />
      <span>Hackathon « Ahead of Time », Paris, 5 décembre 2026.</span>
      <span className="ml-auto">Équipe Sentinelle</span>
    </footer>
  );
}
