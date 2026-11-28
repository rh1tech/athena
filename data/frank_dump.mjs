// frank-athena — dump the FRANK website's data (frank.rh1.tech repo) as JSON
// for data/extract_frank.py: the TypeScript tables transpiled with the site's
// own TypeScript, the content pages imported as the ES modules they are.
//   node data/frank_dump.mjs /path/to/frank.rh1.tech [ru] > dump.json
// With a locale (ru): its content pages (*-ru-ru.js), board pages (*.ru.md) and
// the site's i18n strings (src/i18n/locales/ru.ts) instead of the English ones.
import fs from "fs";
import path from "path";
import os from "os";
import { createRequire } from "module";
import { pathToFileURL } from "url";

const site = process.argv[2];
const lang = process.argv[3] || "";
const pageSuffix = lang ? `-${lang}-${lang}.js` : "-en-us.js";
const require = createRequire(path.join(site, "package.json"));
const ts = require("typescript");
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "frank-dump-"));

async function loadTs(rel) {
  const src = fs.readFileSync(path.join(site, rel), "utf8");
  const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 } }).outputText;
  const f = path.join(tmp, path.basename(rel).replace(/\.ts$/, ".mjs"));
  fs.writeFileSync(f, js);
  return import(pathToFileURL(f).href);
}

async function loadJs(file) {
  const f = path.join(tmp, path.basename(file).replace(/\.js$/, ".mjs"));
  fs.writeFileSync(f, fs.readFileSync(file, "utf8"));
  return (await import(pathToFileURL(f).href)).default;
}

const out = {};
out.boards = (await loadTs("src/data/boards.ts")).allBoards;
out.firmware = (await loadTs("src/data/firmware.ts")).firmwareList;
const fs2 = await loadTs("src/data/firmware-source.ts");
out.firmware_source = fs2.FIRMWARE;
out.firmware_order = fs2.FIRMWARE_ORDER;
out.pages = {};
const dir = path.join(site, "src/content/data");
for (const f of fs.readdirSync(dir).filter((x) => x.endsWith(pageSuffix)).sort())
  out.pages[f.slice(0, -pageSuffix.length)] = await loadJs(path.join(dir, f));
out.board_pages = {};
const bdir = path.join(site, "src/content/boards");
const boardRe = lang ? new RegExp(`^[a-z0-9_]+\\.${lang}\\.md$`) : /^[a-z0-9_]+\.md$/;
for (const f of fs.readdirSync(bdir).filter((x) => boardRe.test(x)).sort())
  out.board_pages[f.replace(/(\.[a-z]{2})?\.md$/, "")] = fs.readFileSync(path.join(bdir, f), "utf8");
if (lang) {
  const loc = await loadTs(`src/i18n/locales/${lang}.ts`);
  out.i18n = loc.default || loc[lang] || loc;
}
process.stdout.write(JSON.stringify(out, null, 1));
fs.rmSync(tmp, { recursive: true });
