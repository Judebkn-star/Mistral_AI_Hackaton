import Link from "next/link";

export default function Logo({ href = "/", compact = false }: { href?: string; compact?: boolean }) {
  return (
    <Link href={href} className="flex shrink-0 items-center gap-2.5" aria-label="Sentinelle, home">
      <span className="relative h-8 w-8 rounded-[10px] bg-accent text-white shadow-[0_6px_16px_var(--accent-soft)]">
        {/* Same S as src/app/icon.svg: two linked strokes, the forecast band folded into the initial. */}
        <svg viewBox="0 0 32 32" className="h-full w-full" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden>
          <path d="M28.6 9.3H12.3a4.45 4.45 0 0 0 0 8.9h4.3M15.5 13.75h4.3a4.33 4.33 0 0 1 0 8.65H3.4" />
        </svg>
      </span>
      <span className={`font-serif text-[26px] leading-none tracking-tight ${compact ? "hidden sm:inline" : ""}`}>Sentinelle</span>
    </Link>
  );
}
