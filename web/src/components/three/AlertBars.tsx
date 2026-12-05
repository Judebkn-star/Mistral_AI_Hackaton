"use client";

// Deux colonnes 3D : fausses alertes avant la panne, Timestral contre seuil fixe (chiffres de docs/RESULTATS.md).
import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";

const BARS = [
  { name: "Timestral-209M", value: 4, color: "#f25533", x: -1.3 },
  { name: "Fixed threshold", value: 11, color: "#9a948b", x: 1.3 },
];
const UNIT = 0.27;

function Bars({ active, labels }: { active: boolean; labels: React.MutableRefObject<(HTMLElement | null)[]> }) {
  const meshes = useRef<THREE.Mesh[]>([]);
  const group = useRef<THREE.Group>(null);
  const grow = useRef([0, 0]);
  const { camera, size, pointer } = useThree();
  const v = useMemo(() => new THREE.Vector3(), []);
  useFrame(({ clock }, dt) => {
    const g = group.current!;
    g.rotation.y += (-0.5 + pointer.x * 0.5 + Math.sin(clock.elapsedTime * 0.4) * 0.08 - g.rotation.y) * (1 - Math.exp(-dt * 2.5));
    g.rotation.x += (0.12 - pointer.y * 0.1 - g.rotation.x) * (1 - Math.exp(-dt * 2.5));
    g.updateMatrixWorld();
    BARS.forEach((b, i) => {
      // Montée avec un léger dépassement, puis retour : la colonne « tombe » à sa hauteur.
      const target = active ? 1 : 0;
      grow.current[i] += (target - grow.current[i]) * (1 - Math.exp(-dt * (i ? 2.2 : 3)));
      const h = Math.max(0.001, b.value * UNIT * grow.current[i]);
      const m = meshes.current[i];
      m.scale.y = h;
      m.position.y = h / 2;
      const el = labels.current[i];
      if (el) {
        v.set(b.x, h + 0.35, 0).applyMatrix4(g.matrixWorld).project(camera);
        el.style.transform = `translate(${((v.x + 1) / 2) * size.width}px, ${((1 - v.y) / 2) * size.height}px) translate(-50%, -100%)`;
        el.textContent = String(Math.round(b.value * grow.current[i]));
      }
    });
  });
  return (
    <group ref={group} position={[0, -1.2, 0]}>
      {BARS.map((b, i) => (
        <mesh key={b.name} ref={(m) => { if (m) meshes.current[i] = m; }} position={[b.x, 0, 0]} scale={[1, 0.001, 1]}>
          <boxGeometry args={[1.3, 1, 1.3]} />
          <meshStandardMaterial color={b.color} roughness={0.35} metalness={0.1} emissive={b.color} emissiveIntensity={i === 0 ? 0.25 : 0.05} />
        </mesh>
      ))}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.001, 0]}>
        <planeGeometry args={[7, 4]} />
        <meshStandardMaterial color="#1b1814" roughness={0.9} />
      </mesh>
      <gridHelper args={[7, 14, "#3a342d", "#2a251f"]} position={[0, 0.002, 0]} />
    </group>
  );
}

export default function AlertBars() {
  const wrap = useRef<HTMLDivElement>(null);
  const labels = useRef<(HTMLElement | null)[]>([]);
  const [active, setActive] = useState(false);
  const [visible, setVisible] = useState(false);
  const reduced = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  useEffect(() => {
    // active: the bars grew once. visible: the canvas only draws while it is on screen.
    const io = new IntersectionObserver(
      ([e]) => {
        setVisible(e.isIntersecting);
        if (e.intersectionRatio >= 0.4) setActive(true);
      },
      { threshold: [0, 0.4] },
    );
    wrap.current && io.observe(wrap.current);
    return () => io.disconnect();
  }, []);
  return (
    <div ref={wrap} className="relative h-[380px] overflow-hidden rounded-[20px] border border-line bg-[radial-gradient(ellipse_at_50%_110%,#2b2723,#14120f_70%)]">
      <Canvas dpr={[1, 2]} camera={{ position: [0, 2.2, 9.5], fov: 38 }} onCreated={({ camera }) => camera.lookAt(0, 0.9, 0)} frameloop={!visible ? "never" : reduced && !active ? "demand" : "always"}>
        <ambientLight intensity={0.75} />
        <directionalLight position={[3, 6, 4]} intensity={2.2} />
        <Bars active={active} labels={labels} />
      </Canvas>
      <div className="pointer-events-none absolute inset-0">
        {BARS.map((b, i) => (
          <span key={b.name} ref={(el) => { labels.current[i] = el; }} className="absolute left-0 top-0 font-sans text-[34px] font-semibold leading-none text-white tabular-nums">
            0
          </span>
        ))}
      </div>
      <div className="pointer-events-none absolute inset-x-0 bottom-4 flex justify-center gap-10 text-[13px] font-medium text-white/70">
        <span className="flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-sm bg-[#f25533]" />Timestral-209M</span>
        <span className="flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-sm bg-[#9a948b]" />Fixed threshold</span>
      </div>
      <p className="pointer-events-none absolute left-4 top-3 text-[12px] font-medium text-white/55">False alerts before the outage · 48 series</p>
    </div>
  );
}
