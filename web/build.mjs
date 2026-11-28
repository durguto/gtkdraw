// Bundles the canvas into ../gtkdraw/web so the app runs offline.
import { build } from "esbuild";
import { cp, rm, mkdir } from "node:fs/promises";

const out = "../gtkdraw/web";
await rm(out, { recursive: true, force: true });
await mkdir(out, { recursive: true });
await build({
  entryPoints: ["src/main.jsx"],
  outdir: out,
  bundle: true,
  splitting: true,
  format: "esm",
  minify: true,
  target: "safari17",
  jsx: "automatic",
  conditions: ["production"],
  define: { "process.env.NODE_ENV": '"production"', "process.env.IS_PREACT": '"false"' },
  loader: { ".woff2": "file" },
  legalComments: "linked",
  logLevel: "warning",
});
await cp("src/index.html", `${out}/index.html`);
await cp("src/boot.js", `${out}/boot.js`);
await cp("node_modules/@excalidraw/excalidraw/dist/prod/fonts", `${out}/fonts`, { recursive: true });
