import Link from "next/link";

export default function Logo({ href = "/", compact = false }: { href?: string; compact?: boolean }) {
  return (
    <Link href={href} className="flex shrink-0 items-center gap-2.5" aria-label="Sentinelle, accueil">
      <span className="relative grid h-8 w-8 place-items-center rounded-[10px] bg-accent text-accent-ink shadow-[0_6px_16px_var(--accent-soft)]">
        <svg viewBox="0 0 24 24" className="h-4.5 w-4.5" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden>
          <path d="M3 13h4l2.5-6 4 11 2.5-5H21" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </span>
      <span className={`font-serif text-[26px] leading-none tracking-tight ${compact ? "hidden sm:inline" : ""}`}>Sentinelle</span>
    </Link>
  );
}
