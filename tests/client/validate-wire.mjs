import { readFileSync } from "node:fs";
import * as validators from "../../apps/web/src/lib/api/generated/validators.cjs";

const expectedNode = readFileSync(
  new URL("../../.nvmrc", import.meta.url),
  "utf8",
).trim();
if (process.versions.node !== expectedNode)
  throw new Error("pinned_node_required");
let input = "";
for await (const chunk of process.stdin) {
  input += chunk;
  if (Buffer.byteLength(input) > 1_048_576)
    throw new Error("wire_sample_too_large");
}
let rows;
try {
  rows = JSON.parse(input);
} catch {
  throw new Error("invalid_wire_samples");
}
if (!Array.isArray(rows) || rows.length > 1000)
  throw new Error("invalid_wire_samples");
for (const row of rows) {
  const key = `${row.phase}_${row.operation}`;
  if (
    !Object.hasOwn(validators, key) ||
    typeof validators[key] !== "function"
  ) {
    throw new Error("unknown_wire_operation");
  }
  if (!validators[key](row.value)) {
    // Operation IDs come from the checked schema; never print validation values/errors/secrets.
    process.stderr.write(`wire_contract_mismatch: ${key}\n`);
    process.exit(1);
  }
}
process.stdout.write(`wire_contracts_validated: ${rows.length}\n`);
