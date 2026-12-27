// Builds demo/index.html: app/index.html with its CSS and scripts inlined,
// so the whole tool is one self-contained page.
//   node scripts/build_demo.mjs
import { readFile, writeFile, mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const app = path.join(root, "app");
let html = await readFile(path.join(app, "index.html"), "utf8");
const css = await readFile(path.join(app, "styles.css"), "utf8");
html = html.replace('<link rel="stylesheet" href="styles.css">', () => `<style>\n${css}</style>`);
for (const m of [...html.matchAll(/<script src="([^"]+)"><\/script>/g)]) {
  const js = (await readFile(path.join(app, m[1]), "utf8")).replace(/<\/script/gi, "<\\/script");
  html = html.replace(m[0], () => `<script>\n${js}</script>`);
}
// The one-file demo has no privacy page beside it.
html = html.replace(' <a href="privacy.html">Privacy</a>', "");
await mkdir(path.join(root, "demo"), { recursive: true });
await writeFile(path.join(root, "demo", "index.html"), html);
console.log("demo/index.html", (html.length / 1024).toFixed(1), "KB");
