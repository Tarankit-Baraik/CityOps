// Renders stage.html frame by frame into an MP4 (no audio), and writes the sound cues for music.py.
//   node render.mjs promo|walk                 full video -> out/<v>_silent.mp4 + out/<v>_cues.json
//   node render.mjs promo stills 3 12.5 30     single frames -> out/stills/<v>_<t>.jpg (for review)
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { launch } from "./cdp.mjs";

const HERE = new URL(".", import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1");
const ASSETS = HERE + "assets/", OUT = HERE + "out/";
const FPS = 30;
const [video = "promo", mode = "video", ...times] = process.argv.slice(2);

function manifest() {
  const m = {};
  for (const f of readdirSync(ASSETS, { withFileTypes: true })) {
    if (f.isDirectory()) m[f.name] = readdirSync(ASSETS + f.name).filter((x) => x.endsWith(".jpg")).length;
    else if (f.name.endsWith(".json") && f.name !== "layout.json") m[f.name.slice(0, -5)] = JSON.parse(readFileSync(ASSETS + f.name, "utf8"));
  }
  return m;
}

mkdirSync(OUT + "stills", { recursive: true });
const page = await launch({ port: 9500 + Math.floor(Math.random() * 400), gpu: true });
try {
  await page.goto(pathToFileURL(HERE + "stage.html").href + `?v=${video}`);
  const { duration, cues } = await page.evaluate(`window.start(${JSON.stringify(manifest())})`);
  writeFileSync(`${OUT}${video}_cues.json`, JSON.stringify({ duration, cues }, null, 1));
  if (mode === "stills") {
    for (const s of times) {
      await page.evaluate(`window.renderAt(${+s})`);
      await page.evaluate(`window.renderAt(${+s})`); // second pass: decoded images settle any first-use layout
      writeFileSync(`${OUT}stills/${video}_${(+s).toFixed(2)}.jpg`, await page.shot({ quality: 90 }));
    }
    console.log("stills", times.join(" "));
  } else {
    const file = `${OUT}${video}_silent${process.env.PART ? `_${process.env.PART}` : ""}.mp4`;  // PART: chunk name for parallel renders
    const ff = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", String(FPS), "-c:v", "png", "-i", "-",
      "-vf", "drawbox=x=0:y=0:w=3:h=1:color=0x060608:t=fill", "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-maxrate", "24M", "-bufsize", "48M", "-pix_fmt", "yuv420p", "-movflags", "+faststart", file], { stdio: ["pipe", "inherit", "inherit"] });
    const done = new Promise((r, j) => ff.on("close", (c) => (c ? j(new Error(`ffmpeg exit ${c}`)) : r())));
    const n = Math.round(duration * FPS), t0 = Date.now();
    await page.startCast();
    // stamp: pixel (0,0) carries the frame number; poke: an invisible neighbour pixel forces a redraw when needed
    await page.evaluate(`(() => { for (const [id, x] of [["stamp", 0], ["poke", 1]]) { const d = document.createElement("div"); d.id = id;
      d.style.cssText = "position:fixed;top:0;width:1px;height:1px;z-index:999;background:#060608;left:" + x + "px"; document.body.append(d); } })()`);
    const poke = () => page.evaluate(`document.getElementById("poke").style.background = document.getElementById("poke").style.background === "rgb(6, 6, 8)" ? "#060609" : "#060608"`);
    const [i0, i1] = process.env.RANGE ? process.env.RANGE.split(",").map((s) => Math.round(+s * FPS)) : [0, n];  // RANGE=a,b seconds for tests
    for (let i = i0; i < i1; i++) {
      const mark = [i % 256, Math.floor(i / 256) % 256];
      await page.evaluate(`(async () => { await window.renderAt(${i / FPS}); document.getElementById("stamp").style.background = "rgb(${mark[0]}, ${mark[1]}, 153)"; })()`);
      // only the frame showing this stamp is accepted, so a late (stale) frame can never slip in
      const jpg = await page.frameStamped(mark, poke);
      if (!ff.stdin.write(jpg)) await new Promise((r) => ff.stdin.once("drain", r));
      if (i % 150 === 0) console.log(`${video} ${i}/${n} frames, ${((Date.now() - t0) / 1000).toFixed(0)} s`);
    }
    ff.stdin.end();
    await done;
    console.log("wrote", file, existsSync(file));
  }
} finally {
  await page.close();
}
