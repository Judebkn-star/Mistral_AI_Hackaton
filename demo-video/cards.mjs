// Renders the animated title cards (card.html) into 1280x720 frame folders, using the same screencast as record.mjs.
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";

const OUT = "card_frames";
const CARDS = [
  ["c0_time", { e: "Somewhere, tonight", t: "03:42" }, 4],
  ["c1_noise", { e: "Every on-call night", t: "11 alerts.<br>1 real outage." }, 5],
  ["c2_whatif", { e: "The question", t: "What if your alerts knew what <em>normal</em> looks like?" }, 4.5],
  ["c3_outage", { e: "Act II", t: "The outage." }, 3.5],
  ["c4_yes", { e: "Guardrail #1", t: "No action without a <em>yes</em>." }, 4],
  ["c5_numbers", { e: "Measured, not mocked", t: "4 vs 11", s: "≈ 47,800 payments saved · 2 of 3 causes found · 4 ¢ per investigation" }, 5],
  ["c6_end", { logo: "1", e: "Hackathon Mistral × ClickHouse · Track 2", t: "Sentinelle", s: "Timestral sees it coming. The agents debate. A human decides." }, 9],
];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const PORT = 9334;
rmSync(OUT, { recursive: true, force: true });
mkdirSync(join(OUT, ".p"), { recursive: true });
const chrome = spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  ["--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${join(OUT, ".p")}`, "--window-size=1280,720", "--hide-scrollbars", "about:blank"], { stdio: "ignore" });
let list;
for (let i = 0; i < 50 && !list; i++) { try { list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json(); } catch { await sleep(200); } }
const ws = new WebSocket(list.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
let id = 0; const pend = new Map(); let onEvt = () => {};
ws.addEventListener("message", (e) => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m.result); pend.delete(m.id); } else onEvt(m); });
const send = (method, params = {}) => { const i = ++id; ws.send(JSON.stringify({ id: i, method, params })); return new Promise((r) => pend.set(i, r)); };
await send("Page.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
try {
  for (const [name, q, secs] of CARDS) {
    await send("Page.navigate", { url: "about:blank" }); await sleep(200);
    const dir = join(OUT, name); mkdirSync(dir, { recursive: true });
    const stamps = [];
    onEvt = (m) => {
      if (m.method !== "Page.screencastFrame") return;
      const f = `f${String(stamps.length).padStart(5, "0")}.jpg`;
      writeFileSync(join(dir, f), Buffer.from(m.params.data, "base64"));
      stamps.push([f, m.params.metadata.timestamp]);
      send("Page.screencastFrameAck", { sessionId: m.params.sessionId });
    };
    await send("Page.startScreencast", { format: "jpeg", quality: 90 });
    await send("Page.navigate", { url: "file://" + resolve("card.html") + "?" + new URLSearchParams(q) });
    await sleep(secs * 1000);
    await send("Page.stopScreencast");
    writeFileSync(join(dir, "stamps.json"), JSON.stringify({ stamps, wall: secs }));
    console.log(name, stamps.length);
  }
} finally { chrome.kill(); }
