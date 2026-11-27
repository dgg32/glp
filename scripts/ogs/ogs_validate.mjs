// Validate Neo4j Ontology Graph Spec models with the official JS library (there is no Python library).
// Usage: node ogs_validate.mjs [--set core,labelled,...] [--json] file.json|file.yaml ...
// Sets: core, labelled, consistentSchema, mappable, bulkImportable, wellConstrained, all.
// Prefer JSON input: the library's YAML decoder rejects unquoted URLs (valid YAML), see neo4j_extension.md.
import { readFileSync } from "node:fs";
import { GraphSpec, GraphModel, Validations } from "@neo4j/ontology-graph-spec";

const args = process.argv.slice(2);
let sets = ["core"];
let asJson = false;
while (args[0]?.startsWith("--")) {
  const flag = args.shift();
  if (flag === "--set") sets = args.shift().split(",");
  else if (flag === "--json") asJson = true;
}
const report = [];
let failed = 0;
for (const file of args) {
  const text = readFileSync(file, "utf8");
  const codec = /\.ya?ml$/.test(file) ? GraphSpec.Yaml : GraphSpec.Json;
  let model;
  try {
    model = codec.decodeFromString(text);
  } catch (e) {
    report.push({ file, set: "decode", issues: [{ code: "decode_error", message: e.message }] });
    failed++;
    continue;
  }
  for (const set of sets) {
    if (!Validations[set]) throw new Error(`unknown validator set ${set}`);
    const issues = GraphModel.validate(model, Validations[set]).asJsReadonlyArrayView()
      .map((i) => ({ code: i.code, path: i.path ?? "", message: i.message }));
    report.push({
      file, set,
      nodes: model.nodes.asJsReadonlyMapView().size,
      relationships: model.relationships.asJsReadonlyMapView().size,
      issues,
    });
    if (issues.length) failed++;
  }
}
if (asJson) console.log(JSON.stringify(report));
else for (const r of report) {
  console.log(`${r.file} [${r.set}]: ${r.nodes ?? "-"} nodes, ${r.relationships ?? "-"} relationships, ${r.issues.length} issue(s)`);
  for (const i of r.issues) console.log(`  ${i.code} ${i.path} ${i.message}`);
}
process.exit(failed ? 1 : 0);
