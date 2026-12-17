// Minimal Chrome DevTools Protocol driver: launches headless Chrome and exposes send/evaluate/screenshot.
// No dependencies (Node 22+ has fetch and WebSocket built in).
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { inflateSync } from "node:zlib";

// RGB of pixel (0,0) of an 8-bit RGB/RGBA PNG. For the first pixel of the first row every PNG filter
// leaves the bytes unchanged (no left or upper neighbours), so no unfiltering is needed.
export function firstPixel(png) {
  const idat = [];
  let pos = 8, colorType = 2;
  while (pos < png.length) {
    const len = png.readUInt32BE(pos), type = png.toString("latin1", pos + 4, pos + 8);
    if (type === "IHDR") colorType = png[pos + 8 + 9];
    if (type === "IDAT") idat.push(png.subarray(pos + 8, pos + 8 + len));
    if (type === "IEND") break;
    pos += 12 + len;
  }
  const raw = inflateSync(Buffer.concat(idat));
  void colorType;
  return [raw[1], raw[2], raw[3]];
}

const CHROME = process.env.CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function launch({ width = 1920, height = 1080, scale = 1, port = 9333, gpu = false } = {}) {
  const profile = mkdtempSync(join(tmpdir(), "cityops-video-"));
  const proc = spawn(CHROME, [`--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "--headless=new",
    "--hide-scrollbars", "--mute-audio", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
    // gpu: hardware compositing (fast, for the stage); otherwise SwiftShader, which renders WebGL maps reliably
    ...(gpu ? ["--use-angle=d3d11", "--enable-gpu-rasterization", "--ignore-gpu-blocklist"] : ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]),
    "--allow-file-access-from-files", `--window-size=${width},${height}`, "about:blank"], { stdio: "ignore" });
  let target;
  for (let i = 0; i < 100 && !target; i++) {
    await sleep(100);
    target = await fetch(`http://127.0.0.1:${port}/json/list`).then((r) => r.json()).then((l) => l.find((t) => t.type === "page")).catch(() => null);
  }
  if (!target) throw new Error("Chrome did not start");
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
  let id = 0;
  const pending = new Map(), listeners = [];
  ws.onmessage = (m) => {
    const msg = JSON.parse(m.data);
    if (msg.id && pending.has(msg.id)) {
      const { res, rej } = pending.get(msg.id); pending.delete(msg.id);
      msg.error ? rej(new Error(`${msg.error.message} ${msg.error.data ?? ""}`)) : res(msg.result);
    } else if (msg.method) listeners.forEach((f) => f(msg));
  };
  const send = (method, params = {}) => new Promise((res, rej) => { const i = ++id; pending.set(i, { res, rej }); ws.send(JSON.stringify({ id: i, method, params })); });
  await send("Page.enable");
  await send("Runtime.enable");
  const page = {
    send,
    async viewport(w, h, s = scale) { await send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: s, mobile: false }); },
    async evaluate(expr) {
      const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result.value;
    },
    async goto(url) {
      const loaded = new Promise((r) => listeners.push((m) => m.method === "Page.loadEventFired" && r()));
      await send("Page.navigate", { url });
      await loaded;
    },
    async initScript(source) { await send("Page.addScriptToEvaluateOnNewDocument", { source }); },
    async shot({ format = "jpeg", quality = 92, full = false } = {}) {
      const p = { format, quality: format === "jpeg" ? quality : undefined, captureBeyondViewport: full };
      if (full) {
        const { cssContentSize: c } = await send("Page.getLayoutMetrics");
        p.clip = { x: 0, y: 0, width: c.width, height: Math.ceil(c.height), scale: 1 };
      }
      return Buffer.from((await send("Page.captureScreenshot", p)).data, "base64");
    },
    // Screencast: the compositor streams every new frame, much faster than captureScreenshot in headless mode.
    // Screencast: the compositor streams frames far faster than captureScreenshot in headless mode. Frames are PNG
    // so the stamp pixel at (0,0) can be read back exactly (see frameStamped).
    async startCast() {
      this.castSeq = 0;
      listeners.push((m) => {
        if (m.method !== "Page.screencastFrame") return;
        send("Page.screencastFrameAck", { sessionId: m.params.sessionId }).catch(() => {});
        const png = Buffer.from(m.params.data, "base64");
        this.castSeq++;
        this.castLast = png;
        this.castMark = firstPixel(png);
      });
      await send("Page.startScreencast", { format: "png", maxWidth: width, maxHeight: height, everyNthFrame: 1 });
    },
    // Wait for the frame whose stamp pixel equals `mark` [r, g]; poke() forces a redraw if none comes.
    async frameStamped(mark, poke, ms = 30000) {
      const t0 = Date.now();
      let last = Date.now();
      while (!(this.castMark && this.castMark[0] === mark[0] && this.castMark[1] === mark[1])) {
        if (Date.now() - t0 > ms) throw new Error(`no frame stamped ${mark}`);
        if (Date.now() - last > 300) { await poke(); last = Date.now(); }
        await sleep(3);
      }
      return this.castLast;
    },
    async mouse(type, x, y, button = "none") {
      await send("Input.dispatchMouseEvent", { type, x, y, button, clickCount: button === "none" ? 0 : 1 });
    },
    async close() { try { ws.close(); proc.kill(); } catch { /* gone */ } await sleep(800); try { rmSync(profile, { recursive: true, force: true }); } catch { /* Chrome may still hold the profile on Windows */ } },
  };
  await page.viewport(width, height, scale);
  return page;
}
export { sleep };
