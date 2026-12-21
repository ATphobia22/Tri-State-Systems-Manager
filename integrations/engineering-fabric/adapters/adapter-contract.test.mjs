import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../..", import.meta.url));
const validator = join(root, "integrations/engineering-fabric/canonical_model.py");
const hash = value => createHash("sha256").update(value).digest("hex");

async function fixture(extension = ".geojson", crs = "OGC:CRS84") {
  const directory = await mkdtemp(join(tmpdir(), "tsm-fabric-"));
  await mkdir(join(directory, "assets"));
  const bytes = Buffer.from("fixture-content-" + extension);
  const assetPath = "assets/model" + extension;
  await writeFile(join(directory, assetPath), bytes);
  const model = {
    schemaVersion: "TSM-CanonicalEngineeringModel-1.0",
    model: { id: "posey-screening-fixture", version: "1.2.3", createdAt: "2026-12-20T12:00:00Z", status: "screening" },
    spatialReference: { horizontalCrs: crs, verticalDatum: "NAVD88", coordinateEpoch: null, axisOrder: crs === "OGC:CRS84" ? "longitude-latitude" : "east-north", linearUnit: "metre", angularUnit: "degree", transformationPipeline: null, gridFiles: [] },
    units: { internalSystem: "SI", length: "m", elevation: "m", area: "m2", volume: "m3", time: "s" },
    assets: [{ id: "fixture-asset", role: "other", path: assetPath, mediaType: "application/octet-stream", sha256: hash(bytes), authorityClass: "screening-estimate", coordinateSpace: crs, unit: crs === "OGC:CRS84" ? "degree" : "m", sourceId: "fixture-source" }],
    provenance: { sources: [{ id: "fixture-source", uri: "urn:tsm:test-fixture", sha256: hash("source"), authorityClass: "screening-estimate", retrievedAt: "2026-12-20T12:00:00Z" }], transformations: [] },
    solverEvidence: []
  };
  const modelPath = join(directory, "model.json");
  await writeFile(modelPath, JSON.stringify(model, null, 2));
  return { directory, modelPath, model, bytes };
}

function run(args) { return spawnSync("python3", [validator, ...args], { encoding: "utf8" }); }

test("all six application adapter receipts preserve identity, CRS, units, provenance and solver evidence", async () => {
  const targets = [
    ["blender", ".glb"], ["unity", ".glb"], ["unreal", ".glb"],
    ["twinmotion", ".ifc"], ["mapbox", ".geojson"], ["natron", ".exr"]
  ];
  for (const [target, extension] of targets) {
    const f = await fixture(extension);
    try {
      const output = join(f.directory, "..", "out-" + target + "-" + f.directory.split("/").pop());
      const result = run(["export", f.modelPath, "--target", target, "--output", output]);
      assert.equal(result.status, 0, target + ": " + result.stderr);
      const receipt = JSON.parse(await readFile(join(output, "tsm-adapter-receipt.json"), "utf8"));
      assert.equal(receipt.target, target);
      assert.equal(receipt.modelId, f.model.model.id);
      assert.equal(receipt.modelVersion, f.model.model.version);
      assert.deepEqual(receipt.spatialReference, f.model.spatialReference);
      assert.deepEqual(receipt.units, f.model.units);
      assert.deepEqual(receipt.provenance, f.model.provenance);
      assert.deepEqual(receipt.solverEvidence, f.model.solverEvidence);
      assert.equal(receipt.authorityPolicy.canonicalModelRemainsAuthoritative, true);
      assert.equal(receipt.authorityPolicy.engineeringAcceptanceGranted, false);
    } finally { await rm(f.directory, { recursive: true, force: true }); }
  }
});

test("tampered assets fail SHA-256 verification", async () => {
  const f = await fixture();
  try {
    await writeFile(join(f.directory, f.model.assets[0].path), "tampered");
    const result = run(["validate", f.modelPath]);
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /SHA-256 mismatch/);
  } finally { await rm(f.directory, { recursive: true, force: true }); }
});

test("asset path traversal is rejected", async () => {
  const f = await fixture();
  try {
    f.model.assets[0].path = "../outside.geojson";
    await writeFile(f.modelPath, JSON.stringify(f.model));
    const result = run(["validate", f.modelPath]);
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /escapes model root/);
  } finally { await rm(f.directory, { recursive: true, force: true }); }
});

test("Mapbox refuses projected CRS and does not silently reproject", async () => {
  const f = await fixture(".geojson", "EPSG:2966");
  try {
    const result = run(["export", f.modelPath, "--target", "mapbox", "--output", join(f.directory, "..", "mapbox-" + f.directory.split("/").pop())]);
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /requires explicitly declared WGS84/);
  } finally { await rm(f.directory, { recursive: true, force: true }); }
});


test("Mapbox refuses latitude-longitude axis order", async () => {
  const f = await fixture(".geojson", "OGC:CRS84");
  try {
    f.model.spatialReference.axisOrder = "latitude-longitude";
    await writeFile(f.modelPath, JSON.stringify(f.model));
    const result = run(["export", f.modelPath, "--target", "mapbox", "--output", join(f.directory, "..", "mapbox-axis-" + f.directory.split("/").pop())]);
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /longitude-latitude axis order/);
  } finally { await rm(f.directory, { recursive: true, force: true }); }
});

test("unsupported native asset formats fail closed", async () => {
  const f = await fixture(".geojson");
  try {
    const result = run(["export", f.modelPath, "--target", "natron", "--output", join(f.directory, "..", "natron-" + f.directory.split("/").pop())]);
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /does not accept/);
  } finally { await rm(f.directory, { recursive: true, force: true }); }
});
