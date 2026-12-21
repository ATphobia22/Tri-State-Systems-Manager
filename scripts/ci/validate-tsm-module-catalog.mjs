#!/usr/bin/env node
import { readFileSync, existsSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";

const root = resolve(fileURLToPath(new URL("../..", import.meta.url)));
const file = resolve(root, "architecture/module-catalog/tsm-module-catalog-v1.json");
const catalog = JSON.parse(readFileSync(file, "utf8"));
const statusRoles = new Map([
  ["repository_capability_present", "existing-capability-alias"],
  ["repository_area_present", "repository-area"],
  ["native_plugin_present", "native-unreal-plugin"],
  ["not_inventoried", "unassigned"],
]);

assert.equal(catalog.schemaVersion, "TSM-ModuleCatalog-1.0");
assert.equal(catalog.moduleCount, catalog.modules.length);
assert.equal(catalog.modules.length, 103);
assert.equal(new Set(catalog.modules.map((module) => module.name)).size, catalog.modules.length, "duplicate module names");
assert.equal(new Set(catalog.modules.map((module) => module.id)).size, catalog.modules.length, "duplicate module IDs");
assert.equal(catalog.canonicalAuthority.runtime, "integrations/engineering-fabric/canonical_model.py");

for (const module of catalog.modules) {
  assert.ok(module.name.startsWith("TSM"), "invalid module namespace: " + module.name);
  assert.equal(module.canonicalAuthority, "TSM Engineering Data Fabric");
  assert.equal(module.engineeringModelPath, catalog.canonicalAuthority.runtime);
  assert.ok(statusRoles.has(module.status), "unknown evidence status: " + module.name);
  assert.equal(module.architectureRole, statusRoles.get(module.status), "status/role mismatch: " + module.name);
  assert.equal(module.adapterPolicy, "must-preserve-model-id-version-crs-vertical-datum-axis-order-units-provenance-solver-evidence");

  if (module.status === "not_inventoried") {
    assert.equal(module.ownerPath, null, "uninventoried module must not claim an owner path: " + module.name);
  } else {
    assert.ok(module.ownerPath, "mapped module requires ownerPath: " + module.name);
    assert.ok(existsSync(resolve(root, module.ownerPath)), "mapped owner path missing: " + module.name + " -> " + module.ownerPath);
  }
}

console.log(JSON.stringify({
  status: "ok",
  modules: catalog.moduleCount,
  nativePlugins: catalog.modules.filter((module) => module.status === "native_plugin_present").length,
  mappedCapabilities: catalog.modules.filter((module) => module.status === "repository_capability_present").length,
  repositoryAreas: catalog.modules.filter((module) => module.status === "repository_area_present").length,
  notInventoried: catalog.modules.filter((module) => module.status === "not_inventoried").length,
}));
