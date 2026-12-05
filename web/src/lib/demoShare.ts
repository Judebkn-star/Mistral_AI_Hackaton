// Partage de l'enquête de démo entre onglets du même navigateur (localStorage + BroadcastChannel).
// Sans cela, /m/<id> ouvert dans un nouvel onglet relance sa propre démo et ne trouve pas l'enquête.
// Limite : ne marche que dans un même navigateur. Un vrai téléphone passe par le back (mode En direct).
import type { Decision } from "./types";

export interface SharedInvestigation {
  id: string;
  decision: Decision | null;
  status: string;
}

const CHANNEL = "sentinelle-demo";
const key = (id: string) => `sentinelle-demo:${id}`;
const channel = () => (typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel(CHANNEL));

/** Onglet de la salle : publie l'état de l'enquête à chaque changement. */
export function publishInvestigation(s: SharedInvestigation) {
  try {
    localStorage.setItem(key(s.id), JSON.stringify(s));
  } catch {
    /* stockage plein ou bloqué : le canal suffit pour les onglets déjà ouverts */
  }
  const c = channel();
  c?.postMessage({ type: "inv", ...s });
  c?.close();
}

/** Onglet mobile : lit l'état déjà publié, puis suit les mises à jour. */
export function followInvestigation(id: string, cb: (s: SharedInvestigation) => void): () => void {
  try {
    const raw = localStorage.getItem(key(id));
    if (raw) cb(JSON.parse(raw));
  } catch {
    /* entrée illisible : on attend le canal */
  }
  const c = channel();
  if (c) c.onmessage = (e) => e.data?.type === "inv" && e.data.id === id && cb(e.data);
  return () => c?.close();
}

/** Onglet mobile : envoie la réponse à l'onglet qui fait tourner la démo. */
export function sendAnswer(id: string, answer: "yes" | "no") {
  const c = channel();
  c?.postMessage({ type: "answer", id, answer });
  c?.close();
}

/** Onglet de la salle : reçoit les réponses venues d'un autre onglet. */
export function onAnswer(fn: (id: string, answer: "yes" | "no") => void): () => void {
  const c = channel();
  if (c) c.onmessage = (e) => e.data?.type === "answer" && fn(e.data.id, e.data.answer);
  return () => c?.close();
}
