"use client";

import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { useSentinelle } from "@/lib/store";

// QR code de la page mobile. L'adresse publique vient de PUBLIC_URL (tunnel cloudflared vers ce front),
// à défaut de l'adresse de la page : sur localhost, le téléphone ne pourra pas l'ouvrir et on le dit.
export default function QrApprove({ path }: { path: string }) {
  const { health } = useSentinelle();
  const [svg, setSvg] = useState<string | null>(null);
  const [base, setBase] = useState<string | null>(null);

  useEffect(() => {
    setBase((health?.public_url || window.location.origin).replace(/\/$/, ""));
  }, [health?.public_url]);

  const url = base ? `${base}${path}` : null;
  useEffect(() => {
    if (!url) return;
    QRCode.toString(url, { type: "svg", margin: 1, errorCorrectionLevel: "M", color: { dark: "#1c1b29", light: "#ffffff" } })
      .then(setSvg)
      .catch(() => setSvg(null));
  }, [url]);

  if (!url || !svg) return null;
  const local = /\/\/(localhost|127\.0\.0\.1|\[::1\])/.test(url);
  return (
    <div className="mt-4 flex items-center gap-4 rounded-xl border border-line bg-panel-2 p-3">
      <div className="h-[104px] w-[104px] flex-none overflow-hidden rounded-lg bg-white p-1" dangerouslySetInnerHTML={{ __html: svg }} aria-label="QR code de la page mobile" role="img" />
      <div className="min-w-0 text-[13px]">
        <p className="font-semibold">Validez depuis votre téléphone</p>
        <p className="mt-0.5 break-all font-mono text-[11.5px] text-muted">{url}</p>
        {local && <p className="mt-1 text-[12px] text-amber">Adresse locale : lancez le tunnel (scripts/tunnel.sh) et renseignez PUBLIC_URL.</p>}
      </div>
    </div>
  );
}
