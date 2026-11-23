import { mkdir, copyFile, readdir, writeFile } from "node:fs/promises";
import { resolve } from "node:path";

const destination = resolve("dist");
await mkdir(destination, { recursive: true });
for (const file of await readdir("static")) {
  if (/\.(?:js|css|html)$/.test(file))
    await copyFile(resolve("static", file), resolve(destination, file));
}
const backend = (process.env.SOURCEWISE_API_URL || "").replace(/\/$/, "");
if (
  backend &&
  (new URL(backend).protocol !== "https:" ||
    new URL(backend).origin !== backend)
) {
  throw new Error("SOURCEWISE_API_URL must be an HTTPS origin.");
}
await writeFile(
  resolve(destination, "deployment.json"),
  JSON.stringify({ hosted: true, backend }),
);
await writeFile(
  resolve(destination, "_redirects"),
  "/privacy /privacy.html 200\n",
);
const connection = backend || "'self'";
await writeFile(
  resolve(destination, "_headers"),
  `/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self' ${connection}; frame-ancestors 'none'; base-uri 'none'; form-action 'self'
/deployment.json
  Cache-Control: no-store
`,
);
console.log(
  `Built static frontend. Backend ${backend ? "configured" : "not connected; scanning disabled until configured"}.`,
);
