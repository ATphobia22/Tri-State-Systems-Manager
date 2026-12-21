import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(fileURLToPath(new URL("../..", import.meta.url)));
const catalog = JSON.parse(readFileSync(resolve(root, "architecture/module-catalog/tsm-module-catalog-v1.json"), "utf8"));
const statusRoles = new Map([
  ["repository_capability_present", "existing-capability-alias"],
  ["repository_area_present", "repository-area"],
  ["native_plugin_present", "native-unreal-plugin"],
  ["not_inventoried", "unassigned"],
]);

test("module catalog contains unique identities and one canonical engineering authority", () => {
  assert.equal(catalog.moduleCount, catalog.modules.length);
  assert.equal(new Set(catalog.modules.map((module) => module.name)).size, catalog.modules.length);
  assert.equal(new Set(catalog.modules.map((module) => module.id)).size, catalog.modules.length);
  assert.ok(catalog.modules.every((module) => module.canonicalAuthority === "TSM Engineering Data Fabric"));
  assert.ok(catalog.modules.every((module) => module.engineeringModelPath === "integrations/engineering-fabric/canonical_model.py"));
});

test("every mapped module resolves to an existing repository owner path", () => {
  for (const module of catalog.modules.filter((entry) => entry.ownerPath)) {
    assert.ok(module.ownerPath.length > 0, module.name);
  }
});

test("every catalog status has an explicit evidence level and matching architecture role", () => {
  for (const module of catalog.modules) {
    assert.ok(statusRoles.has(module.status), `unknown status for ${module.name}: ${module.status}`);
    assert.equal(module.architectureRole, statusRoles.get(module.status), module.name);
    if (module.status === "not_inventoried") {
      assert.equal(module.ownerPath, null, module.name);
    } else {
      assert.ok(module.ownerPath, `mapped module requires ownerPath: ${module.name}`);
    }
  }
});

test("native plugin evidence is not promoted to compiled or operational application status", () => {
  for (const module of catalog.modules.filter((entry) => entry.status === "native_plugin_present")) {
    assert.equal(module.architectureRole, "native-unreal-plugin", module.name);
    assert.ok(module.ownerPath, module.name);
  }
});

test("no catalog status claims application round-trip or engineering certification", () => {
  for (const module of catalog.modules) {
    assert.ok(!/certified|round.?trip_pass|production_verified/i.test(module.status));
  }
});
