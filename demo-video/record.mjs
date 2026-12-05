// Records the Sentinelle site (offline demo data) into frame sequences, one folder per segment.
// Headless Chrome over the DevTools protocol; frames come from Page.startScreencast with timestamps.
// Usage: node record.mjs <base-url> <out-dir>
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync, rmSync } from "node:fs";
import { join } from "node:path";

const BASE = process.argv[2] ?? "http://localhost:3100";
const OUT = process.argv[3] ?? "frames";
const CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const PORT = 9333;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const profile = join(OUT, ".profile");
rmSync(OUT, { recursive: true, force: true });
mkdirSync(profile, { recursive: true });
const chrome = spawn(CHROME, [
  "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
  "--window-size=1280,720", "--hide-scrollbars", "--autoplay-policy=no-user-gesture-required", "about:blank",
], { stdio: "ignore" });

async function targets() {
  for (let i = 0; i < 50; i++) {
    try { return await (await fetch(`http://127.0.0.1:${PORT}/json`)).json(); } catch { await sleep(200); }
  }
  throw new Error("chrome did not start");
}

class Tab {
  constructor(wsUrl) { this.ws = new WebSocket(wsUrl); this.id = 0; this.pending = new Map(); this.handlers = []; }
  async open() {
    await new Promise((r) => this.ws.addEventListener("open", r, { once: true }));
    this.ws.addEventListener("message", (e) => {
      const m = JSON.parse(e.data);
      if (m.id && this.pending.has(m.id)) { this.pending.get(m.id)(m.result ?? m.error); this.pending.delete(m.id); }
      else if (m.method) this.handlers.forEach((h) => h(m));
    });
    await this.send("Page.enable");
    await this.send("Runtime.enable");
    // Hide the Next.js dev badge in every page we record.
    await this.send("Page.addScriptToEvaluateOnNewDocument", { source: `document.addEventListener("DOMContentLoaded",()=>{const s=document.createElement("style");s.textContent="nextjs-portal{display:none!important}";document.head.appendChild(s)})` });
    return this;
  }
  send(method, params = {}) {
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((r) => this.pending.set(id, r));
  }
  eval(expr) { return this.send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true }).then((r) => r?.result?.value); }
  async goto(url) {
    const loaded = new Promise((r) => { const h = (m) => { if (m.method === "Page.loadEventFired") { this.handlers = this.handlers.filter((x) => x !== h); r(); } }; this.handlers.push(h); });
    await this.send("Page.navigate", { url });
    await loaded;
  }
  async size(w, h, mobile = false) {
    await this.send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: mobile ? 2 : 1, mobile });
  }
  // Records while `during` runs, then writes frames + timestamps.
  async record(name, during) {
    const dir = join(OUT, name);
    mkdirSync(dir, { recursive: true });
    const stamps = [];
    const h = (m) => {
      if (m.method !== "Page.screencastFrame") return;
      const { data, metadata, sessionId } = m.params;
      const f = `f${String(stamps.length).padStart(5, "0")}.jpg`;
      writeFileSync(join(dir, f), Buffer.from(data, "base64"));
      stamps.push([f, metadata.timestamp]);
      this.send("Page.screencastFrameAck", { sessionId });
    };
    this.handlers.push(h);
    await this.send("Page.startScreencast", { format: "jpeg", quality: 85, everyNthFrame: 1 });
    const t0 = Date.now();
    await during();
    await this.send("Page.stopScreencast");
    this.handlers = this.handlers.filter((x) => x !== h);
    writeFileSync(join(dir, "stamps.json"), JSON.stringify({ stamps, wall: (Date.now() - t0) / 1000 }));
    console.log(name, stamps.length, "frames", ((Date.now() - t0) / 1000).toFixed(1) + "s");
  }
}

const smooth = (sel, ms) => `new Promise(r=>{const el=document.querySelector(${JSON.stringify(sel)});const y0=scrollY,y1=el?el.getBoundingClientRect().top+scrollY-70:y0;const t0=performance.now();const f=t=>{const k=Math.min(1,(t-t0)/${ms});scrollTo(0,y0+(y1-y0)*(k<.5?2*k*k:1-Math.pow(-2*k+2,2)/2));k<1?requestAnimationFrame(f):r()};requestAnimationFrame(f)})`;
const click = (text, tag = "button") => `(()=>{const b=[...document.querySelectorAll(${JSON.stringify(tag)})].find(x=>x.textContent.includes(${JSON.stringify(text)}));if(b){b.scrollIntoView({block:"center"});b.click();return true}return false})()`;

try {
  const list = await targets();
  const tab = await new Tab(list.find((t) => t.type === "page").webSocketDebuggerUrl).open();
  await tab.size(1280, 720);
  await tab.goto(BASE + "/");
  await tab.eval(`localStorage.setItem("sentinelle-theme","dark")`);
  await tab.goto(BASE + "/");

  await tab.record("01_hero", async () => { await sleep(9000); });
  await tab.record("02_tour", async () => {
    await tab.eval(smooth("#proof", 1800)); await sleep(6000);
    await tab.eval(smooth("#how", 1800)); await sleep(6000);
    await tab.eval(smooth("#guardrails", 1800)); await sleep(6000);
    await tab.eval(smooth("#stack", 1800)); await sleep(4000);
  });

  await tab.goto(BASE + "/salle");
  await sleep(1500);
  await tab.record("03_room", async () => { await sleep(7000); });
  await tab.record("04_incident", async () => {
    await tab.eval(click("Payment broken"));
    await sleep(2500);
    await tab.eval(`scrollTo({top: 260, behavior: "smooth"})`);
    for (let i = 0; i < 90; i++) {
      await sleep(500);
      const s = await tab.eval(`document.body.innerText.includes("Yes, approve")`);
      if (s) break;
    }
    await sleep(1500);
    await tab.eval(`(()=>{const b=[...document.querySelectorAll("button")].find(x=>x.textContent.includes("Yes, approve"));b&&b.scrollIntoView({block:"center",behavior:"smooth"})})()`);
    await sleep(4000);
  });

  // Phone: open the mobile approval page in a second tab and say yes there.
  const path = await tab.eval(`(()=>{const p=[...document.querySelectorAll("p")].find(x=>/\\/m\\//.test(x.textContent));return p?new URL(p.textContent.trim()).pathname:null})()`);
  console.log("mobile path", path);
  if (path) {
    const t = await (await fetch(`http://127.0.0.1:${PORT}/json/new?${encodeURIComponent(BASE + path)}`, { method: "PUT" })).json();
    const phone = await new Tab(t.webSocketDebuggerUrl).open();
    await phone.size(390, 844, true);
    await phone.goto(BASE + path);
    await sleep(1500);
    await phone.record("05_phone", async () => {
      await sleep(3500);
      await phone.eval(`(()=>{const b=[...document.querySelectorAll("button")].find(x=>/approve|yes/i.test(x.textContent));b&&b.click()})()`);
      await sleep(4500);
    });
    await tab.send("Target.activateTarget", { targetId: list.find((x) => x.type === "page").id }).catch(() => {});
  }
  await tab.record("06_resolved", async () => { await tab.eval(`scrollTo({top:0,behavior:"smooth"})`); await sleep(6000); });

  await tab.goto(BASE + "/tableau");
  await tab.record("07_dashboard", async () => {
    await sleep(4000);
    await tab.eval(`new Promise(r=>{const t0=performance.now();const f=t=>{const k=Math.min(1,(t-t0)/5000);scrollTo(0,k*900);k<1?requestAnimationFrame(f):r()};requestAnimationFrame(f)})`);
    await sleep(3000);
  });
} finally {
  chrome.kill();
}
