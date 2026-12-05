"use client";

// Carte 3D des services, style pixel Mistral : cubes orange reliés par des flux de pixels. Une panne rougit le service et accélère les flux qui en partent.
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
const OK = new THREE.Color("#ffa200");
const BAD = new THREE.Color("#ff3326");
// Pixel feel: motion advances in steps rather than smoothly.
const step = (x: number, n = 8) => Math.floor(x * n) / n;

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
    const pulse = bad ? 1 + step(Math.sin(t * 6), 2) * 0.12 : 1;
    if (core.current) {
      core.current.position.y = p[1] + step(Math.sin(t * 0.9 + p[0]), 2) * 0.08;
      core.current.rotation.y = step(t * (bad ? 0.8 : 0.25), 4) * (Math.PI / 2);
      core.current.rotation.x = 0.5;
      core.current.scale.setScalar(pulse);
      (core.current.material as THREE.MeshStandardMaterial).color.copy(color.current);
      (core.current.material as THREE.MeshStandardMaterial).emissive.copy(color.current).multiplyScalar(0.35);
    }
    if (halo.current) {
      halo.current.position.y = core.current!.position.y;
      halo.current.scale.setScalar(pulse * (bad ? 1.25 : 1));
      (halo.current.material as THREE.MeshBasicMaterial).color.copy(color.current);
      halo.current.visible = bad;
    }
    if (ring.current) {
      ring.current.position.y = core.current!.position.y;
      ring.current.rotation.z = Math.PI / 4 + step(t * (bad ? 1 : 0.2), 4) * (Math.PI / 2);
      ring.current.visible = selected || bad;
      (ring.current.material as THREE.MeshBasicMaterial).color.copy(color.current);
    }
  });
  return (
    <group position={[p[0], 0, p[2]]}>
      <mesh ref={core}>
        <boxGeometry args={[0.62, 0.62, 0.62]} />
        <meshStandardMaterial flatShading roughness={0.9} metalness={0} />
      </mesh>
      <mesh ref={halo}>
        <boxGeometry args={[0.9, 0.9, 0.9]} />
        <meshBasicMaterial wireframe transparent opacity={0.6} />
      </mesh>
      <mesh ref={ring}>
        <torusGeometry args={[0.85, 0.03, 4, 4]} />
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
      const t = step((clock.elapsedTime * speed + i / 5) % 1, 16);
      m.position.copy(curve.getPoint(t));
    });
  });
  return (
    <group>
      <mesh geometry={geo}>
        <meshBasicMaterial color={hot ? "#ff3326" : "#8d8a85"} transparent opacity={hot ? 0.7 : 0.45} />
      </mesh>
      {[0, 1, 2, 3, 4].map((i) => (
        <mesh key={i} ref={(m) => { if (m) dots.current[i] = m; }}>
          <boxGeometry args={[0.11, 0.11, 0.11]} />
          <meshBasicMaterial color={hot ? "#ff3326" : "#ff8205"} />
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
    <div className="relative h-[250px] overflow-hidden px-grid rounded-[8px] border border-line bg-panel sm:h-[290px]">
      <Canvas dpr={[1, 2]} camera={{ position: [0, 0.2, 6.4], fov: 40 }} frameloop={reduced ? "demand" : "always"} gl={{ antialias: false, alpha: true }}>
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
            className={`pointer-events-auto absolute left-0 top-0 whitespace-nowrap rounded-[4px] px-2 py-1 font-mono text-[11px] uppercase transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent ${
              selected === id ? "bg-accent text-accent-ink" : "border border-line bg-bg text-ink hover:border-ink"
            }`}
          >
            {id}
            {status[id] && <span className="ml-1.5 text-red">incident</span>}
          </button>
        ))}
      </div>
      <p className="pointer-events-none absolute left-4 top-3 font-mono text-[11px] uppercase text-muted">Flows between services · click one to open its curve</p>
    </div>
  );
}
