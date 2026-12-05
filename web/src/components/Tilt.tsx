"use client";

import { useRef } from "react";
import { motion, useMotionValue, useSpring, useTransform } from "motion/react";

// Carte qui s'incline vers le curseur, avec un reflet qui le suit. Rien d'autre ne bouge au repos.
export default function Tilt({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const px = useMotionValue(0.5);
  const py = useMotionValue(0.5);
  const sx = useSpring(px, { stiffness: 200, damping: 20 });
  const sy = useSpring(py, { stiffness: 200, damping: 20 });
  const rx = useTransform(sy, [0, 1], [7, -7]);
  const ry = useTransform(sx, [0, 1], [-7, 7]);
  const hover = useSpring(0, { stiffness: 160, damping: 22 });
  const glow = useTransform([sx, sy], ([x, y]) => `radial-gradient(260px circle at ${(x as number) * 100}% ${(y as number) * 100}%, rgba(242,85,51,0.16), transparent 70%)`);
  return (
    <div style={{ perspective: 900 }} className="h-full">
      <motion.div
        ref={ref}
        style={{ rotateX: rx, rotateY: ry, transformStyle: "preserve-3d" }}
        onPointerMove={(e) => {
          const r = ref.current!.getBoundingClientRect();
          px.set((e.clientX - r.left) / r.width);
          py.set((e.clientY - r.top) / r.height);
        }}
        onPointerEnter={() => hover.set(1)}
        onPointerLeave={() => {
          hover.set(0);
          px.set(0.5);
          py.set(0.5);
        }}
        className={`relative h-full ${className}`}
      >
        <motion.span aria-hidden style={{ background: glow, opacity: hover }} className="pointer-events-none absolute inset-0 rounded-[inherit]" />
        {children}
      </motion.div>
    </div>
  );
}
