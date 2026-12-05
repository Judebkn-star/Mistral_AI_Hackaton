import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, InvestigationSummary } from "../api";
import { ACTION_FR, rangeSentence, targetText } from "../components/Panels";

export default function Mobile() {
  const { id = "" } = useParams();
  const [inv, setInv] = useState<InvestigationSummary | null>(null);
  const [err, setErr] = useState(false);
  const [sent, setSent] = useState<"yes" | "no" | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let stop = false;
    const load = () => api.investigation(id).then((v) => { if (!stop) { setInv(v); setErr(false); } }).catch(() => !stop && setErr(true));
    load();
    const t = setInterval(load, 2000);
    return () => { stop = true; clearInterval(t); };
  }, [id]);

  const answer = async (a: "yes" | "no") => { setBusy(true); try { await api.approve(id, a); setSent(a); } finally { setBusy(false); } };
  const d = inv?.decision;
  const handled = sent || (inv && ["approved", "rejected", "resolved"].includes(inv.status));
  const yes = sent ? sent === "yes" : inv?.status !== "rejected";

  return (
    <div className="mob">
      <div className="brand"><span className="logo" />Sentinelle</div>
      {handled ? (
        <div className="ok">
          <div className="tick" style={yes ? undefined : { borderColor: "var(--mute)", color: "var(--mute)", background: "none" }}>{yes ? "✓" : "–"}</div>
          <h1>{yes ? "Action envoyée (bac à sable)" : "Action refusée"}</h1>
          <div style={{ color: "var(--mute)" }}>{yes ? (inv?.status === "resolved" ? "Incident résolu." : "Les équipes sont prévenues.") : "Rien n'a été exécuté."}</div>
        </div>
      ) : !d ? (
        <div className="ok"><h1>{err ? "Enquête introuvable" : "Les agents enquêtent…"}</h1><div style={{ color: "var(--mute)" }}>{err ? "Vérifiez le lien." : "La décision arrive dans un instant."}</div></div>
      ) : (() => {
        const { r, text } = rangeSentence(d);
        return (
          <>
            <div style={{ color: "var(--gold)", fontWeight: 600 }}>{ACTION_FR[d.action]} · {targetText(d)}</div>
            <div className="head">{d.headline}</div>
            <div className="range">{text}<em className="tnum">{r.q50}</em><br /><span style={{ color: "var(--mute)", fontSize: 15 }} className="tnum">q10 {r.lo} – q90 {r.hi}</span></div>
            {d.condition && <div className="card">Condition : {d.condition}</div>}
            {d.notify.length > 0 && <div className="card" style={{ color: "#c6cde6" }}>À prévenir : {d.notify.join(", ")}</div>}
            <button className="yes" disabled={busy} onClick={() => answer("yes")}>Oui</button>
            <button className="no" disabled={busy} onClick={() => answer("no")}>Non</button>
          </>
        );
      })()}
    </div>
  );
}
