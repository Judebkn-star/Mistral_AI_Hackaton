import { Suspense } from "react";
import MobileApprove from "@/components/app/MobileApprove";

// L'identifiant de l'enquête n'est connu qu'à l'exécution : la page arrive dans un Suspense.
export default function MobilePage() {
  return (
    <Suspense fallback={<div className="grid min-h-screen place-items-center text-muted">Chargement…</div>}>
      <MobileApprove />
    </Suspense>
  );
}
