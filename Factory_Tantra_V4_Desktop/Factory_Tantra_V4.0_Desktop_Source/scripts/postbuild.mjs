// Writes dist/version.json (read by the server's Developer > Versions screen).
import { readFileSync, writeFileSync } from "node:fs";
const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url)));
writeFileSync(new URL("../dist/version.json", import.meta.url), JSON.stringify({ version: pkg.version, built_at: new Date().toISOString() }));
console.log("version.json written:", pkg.version);
