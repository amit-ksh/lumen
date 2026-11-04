import { createRequire } from "node:module";
import { readFile, writeFile, mkdir, copyFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const require = createRequire(path.join(root, "apps/web/package.json"));
const icons = require("@hugeicons/core-free-icons");
const source = path.join(root, "references/mediguard-dashboard.html");
let html = await readFile(source, "utf8");
const names = [
  ...new Set(
    [...html.matchAll(/data-icon="([A-Za-z0-9]+)"/g)].map((match) => match[1]),
  ),
];
const escape = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll('"', "&quot;")
    .replaceAll("<", "&lt;");
const symbols = names
  .map((name) => {
    if (!icons[name]) throw new Error(`Unknown Hugeicon: ${name}`);
    const shapes = icons[name]
      .map(
        ([tag, attrs]) =>
          `<${tag} ${Object.entries(attrs)
            .filter(([key]) => key !== "key")
            .map(([key, value]) => `${key}="${escape(value)}"`)
            .join(" ")} />`,
      )
      .join("");
    return `<symbol id="${name}" viewBox="0 0 24 24">${shapes}</symbol>`;
  })
  .join("\n");
const block = `<!-- HUGEICONS_START -->\n<svg xmlns="http://www.w3.org/2000/svg" style="position:absolute;width:0;height:0;overflow:hidden" aria-hidden="true"><defs>${symbols}</defs></svg>\n<!-- HUGEICONS_END -->`;
if (html.includes("<!-- HUGEICONS_SYMBOLS -->")) {
  html = html.replace("<!-- HUGEICONS_SYMBOLS -->", block);
  await writeFile(source, html);
} else {
  for (const name of names) {
    if (!html.includes(`id="${name}"`)) {
      throw new Error(
        `Materialize the missing Hugeicon before publishing: ${name}`,
      );
    }
  }
}
const fontRoot = path.dirname(
  require.resolve("@fontsource/plus-jakarta-sans/package.json"),
);
await mkdir(path.join(root, "references/assets"), { recursive: true });
await copyFile(
  path.join(fontRoot, "files/plus-jakarta-sans-latin-500-normal.woff2"),
  path.join(root, "references/assets/plus-jakarta-latin.woff2"),
);
await copyFile(
  path.join(fontRoot, "LICENSE"),
  path.join(root, "references/assets/FONT-LICENSE.txt"),
);
await writeFile(
  path.join(root, "references/assets/HUGEICONS-LICENSE.txt"),
  await readFile(
    path.resolve(
      path.dirname(require.resolve("@hugeicons/core-free-icons")),
      "../../LICENSE.md",
    ),
    "utf8",
  ),
);
await mkdir(path.join(root, "apps/web/public/assets"), { recursive: true });
for (const weight of [400, 600, 700]) {
  const name = `plus-jakarta-${weight}.woff2`;
  await copyFile(
    path.join(fontRoot, `files/plus-jakarta-sans-latin-${weight}-normal.woff2`),
    path.join(root, "references/assets", name),
  );
  await copyFile(
    path.join(root, "references/assets", name),
    path.join(root, "apps/web/public/assets", name),
  );
}
await copyFile(source, path.join(root, "apps/web/public/prototype.html"));
await copyFile(
  path.join(root, "references/assets/plus-jakarta-latin.woff2"),
  path.join(root, "apps/web/public/assets/plus-jakarta-latin.woff2"),
);
console.log(`prototype: synced ${names.length} Hugeicons and local font`);
