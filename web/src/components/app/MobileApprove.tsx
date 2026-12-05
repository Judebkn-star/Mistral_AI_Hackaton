"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import ThemeToggle from "@/components/ThemeToggle";
import { useSentinelle } from "@/lib/store";
import { followInvestigation } from "@/lib/demoShare";
import type { Decision } from "@/lib/types";

// Page du téléphone, ouverte par le QR code : une ligne et un bouton.
export default function MobileApprove() {
  const { id } = useParams<{ id: string }>();
  const s = useSentinelle();
  const [remote, setRemote] = useState<{ decision: Decision | null; status: string } | null>(null);
  const [sent, setSent] = useState<"yes" | "no" | null>(null);

  // En direct, la décision vient du back. En démo, d'un autre onglet ou de cet onglet.
  useEffect(() => {
    if (s.mode !== "live") return;
    fetch(`/api/investigations/${id}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((r) => r && setRemote({ decision: r.decision, status: r.status }))
      .catch(() => {});
  }, [s.mode, id]);

  // En démo, l'enquête tourne dans l'onglet de la salle : on la suit par localStorage et BroadcastChannel.
  useEffect(() => {
    if (s.mode !== "demo") return;
    return followInvestigation(id, (r) => setRemote({ decision: r.decision, status: r.status }));
  }, [s.mode, id]);

  const local = s.current?.id === id ? s.current : null;
  const decision = remote?.decision ?? local?.decision ?? null;
  const status = sent ? (sent === "yes" ? "approved" : "rejected") : remote?.status ?? local?.status;

  const answer = async (a: "yes" | "no") => {
    await s.approve(id, a);
    setSent(a);
  };

  return (
    <div className="glow-top flex min-h-screen flex-col px-5 py-6">
      <div className="flex justify-end">
        <ThemeToggle />
      </div>
      <div className="flex flex-1 items-center">
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ type: "spring", stiffness: 220, damping: 24 }}
          className="card relative mx-auto w-full max-w-[420px] overflow-hidden rounded-[26px] p-6"
        >
          <span className="absolute inset-x-0 top-0 h-1 bg-accent" />
          {!decision ? (
            <p className="py-10 text-center text-muted">{s.mode === "connecting" ? "Chargement…" : "Aucune décision à valider pour cette enquête."}</p>
          ) : (
            <>
              <p className="text-[11px] font-bold uppercase tracking-[0.1em] text-accent">Sentinelle · décision à valider</p>
              <h1 className="mt-3 font-serif text-[34px] leading-[1.05] tracking-tight">{decision.headline}</h1>
              <p className="mt-3 text-[14px] text-muted">{decision.cause.summary}</p>
              {decision.condition && <p className="mt-3 rounded-xl bg-accent-soft px-3 py-2 text-[13.5px]">Condition : {decision.condition}</p>}
              <AnimatePresence mode="wait">
                {status === "approved" || status === "resolved" ? (
                  <motion.div key="ok" initial={{ scale: 0.8, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} className="mt-7 flex flex-col items-center gap-2 py-4 text-center">
                    <motion.span
                      initial={{ scale: 0 }}
                      animate={{ scale: 1 }}
                      transition={{ type: "spring", stiffness: 300, damping: 14 }}
                      className="grid h-16 w-16 place-items-center rounded-full bg-green text-[30px] text-white"
                    >
                      ✓
                    </motion.span>
                    <p className="text-[16px] font-semibold">Validé</p>
                    <p className="text-[13px] text-muted">L'action part dans le bac à sable.</p>
                  </motion.div>
                ) : status === "rejected" ? (
                  <motion.p key="no" initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="mt-7 py-4 text-center text-[16px] font-semibold text-red">
                    Refusé. Aucune action n'est lancée.
                  </motion.p>
                ) : (
                  <motion.div key="ask" className="mt-7 flex flex-col gap-3">
                    <motion.button whileTap={{ scale: 0.96 }} onClick={() => answer("yes")} className="relative rounded-2xl bg-accent py-5 text-[20px] font-semibold text-accent-ink shadow-[0_14px_30px_var(--accent-soft)]">
                      <motion.span className="absolute inset-0 rounded-2xl bg-accent" animate={{ scale: [1, 1.08], opacity: [0.4, 0] }} transition={{ duration: 1.4, repeat: Infinity }} />
                      <span className="relative">Oui, je valide</span>
                    </motion.button>
                    <button onClick={() => answer("no")} className="rounded-2xl bg-panel-2 py-3.5 text-[15px] font-semibold">
                      Non
                    </button>
                  </motion.div>
                )}
              </AnimatePresence>
            </>
          )}
        </motion.div>
      </div>
    </div>
  );
}
