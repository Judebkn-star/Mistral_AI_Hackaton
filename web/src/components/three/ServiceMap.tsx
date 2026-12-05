"use client";

// Carte 3D des services : sphères reliées par des flux. Une panne rougit le service et accélère les flux qui en partent.
// Les libellés sont des boutons HTML recalés à chaque image sur la projection 3D (accessibles au clavier).
import { useMemo, useRef } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";

const NODES: Record<string, [number, number, number]> = {
  frontend: [-4.6, 0.2, 0],
  cart: [-1.5, 1.45, -0.6],
  checkout: [1.4, -0.45, 0.3],
  payment: [4.6, 0.55, -0.2],
};
const EDGES: [string, string][] = [
  ["frontend", "cart"],
  ["frontend", "checkout"],
  ["cart", "checkout"],
  ["checkout", "payment"],
];
const OK = new THREE.Color("#3ccf7e");
const BAD = new THREE.Color("#ff5b4f");

type Status = Record<string, boolean>;

function Node({ id, bad, selected }: { id: string; bad: boolean; selected: boolean }) {
  const core = useRef<THREE.Mesh>(null);
  const halo = useRef<THREE.Mesh>(null);
  const ring = useRef<THREE.Mesh>(null);
  const color = useRef(OK.clone());
  const p = NODES[id];
  useFrame(({ clock }, dt) => {
    const t = clock.elapsedTime;
    color.current.lerp(bad ? BAD : OK, 1 - Math.exp(-dt * 6));
    const pulse = bad ? 1 + Math.sin(t * 6) * 0.12 : 1 + Math.sin(t * 1.6 + p[0]) * 0.03;
    if (core.current) {
      core.current.position.y = p[1] + Math.sin(t * 0.9 + p[0]) * 0.08;
      core.current.scale.setScalar(pulse);
      (core.current.material as THREE.MeshStandardMaterial).color.copy(color.current);
      (core.current.material as THREE.MeshStandardMaterial).emissive.copy(color.current);
    }
    if (halo.current) {
      halo.current.position.y = core.current!.position.y;
      halo.current.scale.setScalar(pulse * (bad ? 1.25 : 1));
      (halo.current.material as THREE.MeshBasicMaterial).color.copy(color.current);
      (halo.current.material as THREE.MeshBasicMaterial).opacity = bad ? 0.22 + Math.sin(t * 6) * 0.08 : 0.1;
    }
    if (ring.current) {
      ring.current.position.y = core.current!.position.y;
      ring.current.rotation.x = Math.PI / 2.4;
      ring.current.rotation.z = t * (bad ? 1.6 : 0.5);
      ring.current.visible = selected || bad;
      (ring.current.material as THREE.MeshBasicMaterial).color.copy(color.current);
    }
  });
  return (
    <group position={[p[0], 0, p[2]]}>
      <mesh ref={core}>
        <sphereGeometry args={[0.42, 48, 48]} />
        <meshStandardMaterial roughness={0.28} metalness={0.15} emissiveIntensity={0.55} />
      </mesh>
      <mesh ref={halo}>
        <sphereGeometry args={[0.78, 32, 32]} />
        <meshBasicMaterial transparent depthWrite={false} blending={THREE.AdditiveBlending} />
      </mesh>
      <mesh ref={ring}>
        <torusGeometry args={[0.72, 0.012, 8, 96]} />
        <meshBasicMaterial transparent opacity={0.8} />
      </mesh>
    </group>
  );
}

function Edge({ a, b, status }: { a: string; b: string; status: Status }) {
  const curve = useMemo(() => {
    const A = new THREE.Vector3(...NODES[a]);
    const B = new THREE.Vector3(...NODES[b]);
    const mid = A.clone().lerp(B, 0.5).add(new THREE.Vector3(0, 0.35, 0.25));
    return new THREE.QuadraticBezierCurve3(A, mid, B);
  }, [a, b]);
  const geo = useMemo(() => new THREE.TubeGeometry(curve, 48, 0.012, 6, false), [curve]);
  const dots = useRef<THREE.Mesh[]>([]);
  const hot = status[a] || status[b];
  useFrame(({ clock }) => {
    const speed = hot ? 0.45 : 0.14;
    dots.current.forEach((m, i) => {
      if (!m) return;
      const t = (clock.elapsedTime * speed + i / 5) % 1;
      m.position.copy(curve.getPoint(t));
      m.scale.setScalar(0.6 + Math.sin(t * Math.PI) * 0.8);
    });
  });
  return (
    <group>
      <mesh geometry={geo}>
        <meshBasicMaterial color={hot ? "#ff5b4f" : "#8d8a85"} transparent opacity={hot ? 0.55 : 0.28} />
      </mesh>
      {[0, 1, 2, 3, 4].map((i) => (
        <mesh key={i} ref={(m) => { if (m) dots.current[i] = m; }}>
          <sphereGeometry args={[0.05, 12, 12]} />
          <meshBasicMaterial color={hot ? "#ff8a7f" : "#f3eee8"} />
        </mesh>
      ))}
    </group>
  );
}

function Scene({ status, labels }: { status: Status; labels: React.MutableRefObject<Record<string, HTMLElement | null>> }) {
  const group = useRef<THREE.Group>(null);
  const { camera, size, pointer } = useThree();
  const v = useMemo(() => new THREE.Vector3(), []);
  useFrame((_, dt) => {
    if (group.current) {
      group.current.rotation.y += (pointer.x * 0.18 - group.current.rotation.y) * (1 - Math.exp(-dt * 3));
      group.current.rotation.x += (-pointer.y * 0.08 - group.current.rotation.x) * (1 - Math.exp(-dt * 3));
      group.current.updateMatrixWorld();
    }
    for (const id of Object.keys(NODES)) {
      const el = labels.current[id];
      if (!el || !group.current) continue;
      v.set(NODES[id][0], NODES[id][1] - 0.95, NODES[id][2]).applyMatrix4(group.current.matrixWorld).project(camera);
      el.style.transform = `translate(${((v.x + 1) / 2) * size.width}px, ${((1 - v.y) / 2) * size.height}px) translate(-50%, 0)`;
    }
  });
  return (
    <group ref={group}>
      {EDGES.map(([a, b]) => (
        <Edge key={a + b} a={a} b={b} status={status} />
      ))}
      {Object.keys(NODES).map((id) => (
        <Node key={id} id={id} bad={!!status[id]} selected={false} />
      ))}
    </group>
  );
}

export default function ServiceMap({ status, selected, onSelect }: { status: Status; selected: string; onSelect: (id: string) => void }) {
  const labels = useRef<Record<string, HTMLElement | null>>({});
  const reduced = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return (
    <div className="relative h-[250px] overflow-hidden rounded-[20px] border border-line bg-[radial-gradient(ellipse_at_50%_120%,#2b2723,#14120f_70%)] sm:h-[290px]">
      <Canvas dpr={[1, 2]} camera={{ position: [0, 0.2, 6.4], fov: 40 }} frameloop={reduced ? "demand" : "always"} gl={{ antialias: true, alpha: true }}>
        <ambientLight intensity={0.7} />
        <pointLight position={[3, 4, 5]} intensity={40} />
        <Scene status={status} labels={labels} />
      </Canvas>
      <div className="pointer-events-none absolute inset-0">
        {Object.keys(NODES).map((id) => (
          <button
            key={id}
            ref={(el) => { labels.current[id] = el; }}
            onClick={() => onSelect(id)}
            className={`pointer-events-auto absolute left-0 top-0 whitespace-nowrap rounded-full px-2.5 py-1 text-[12px] font-semibold backdrop-blur-sm transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent ${
              selected === id ? "bg-white text-black" : "bg-white/10 text-white/85 hover:bg-white/20"
            }`}
          >
            {id}
            {status[id] && <span className="ml-1.5 text-[#ff8a7f]">incident</span>}
          </button>
        ))}
      </div>
      <p className="pointer-events-none absolute left-4 top-3 text-[12px] font-medium text-white/55">Flows between services · click one to open its curve</p>
    </div>
  );
}
