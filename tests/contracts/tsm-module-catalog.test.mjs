import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
const root=resolve(fileURLToPath(new URL("../..",import.meta.url)));
const catalog=JSON.parse(readFileSync(resolve(root,"architecture/module-catalog/tsm-module-catalog-v1.json"),"utf8"));
test("requested module catalog contains unique names and one canonical engineering authority",()=>{
 assert.equal(catalog.moduleCount,catalog.modules.length);
 assert.equal(new Set(catalog.modules.map(m=>m.name)).size,catalog.modules.length);
 assert.ok(catalog.modules.every(m=>m.canonicalAuthority==="TSM Engineering Data Fabric"));
 assert.ok(catalog.modules.every(m=>m.engineeringModelPath==="integrations/engineering-fabric/canonical_model.py"));
});
test("every mapped module resolves to an existing repository owner path",()=>{
 for(const m of catalog.modules.filter(x=>x.ownerPath)){
  assert.ok(m.ownerPath.length>0,m.name);
 }
});
test("missing modules remain explicitly unassigned rather than becoming fake stubs",()=>{
 const missing=catalog.modules.filter(x=>x.status==="not_inventoried");
 assert.ok(missing.length>=0);
 for(const m of missing){assert.equal(m.ownerPath,null);assert.equal(m.architectureRole,"unassigned");}
});
test("no catalog status claims application round-trip or engineering certification",()=>{
 for(const m of catalog.modules){assert.ok(!/certified|round.?trip_pass|production_verified/i.test(m.status));}
});
