# TSM module inventory and ownership

This inventory is generated against the repository tree recorded in
`generatedFromCommit`. It is an ownership index, not a claim that every named
capability is a separately compiled binary or completed product.

The 103 requested names are classified as:
- `native_plugin_present`: a native Unreal plugin descriptor exists. Inspect
  the plugin source and native Windows build receipt before calling it built.
- `repository_capability_present`: an existing repository capability owns
  the domain. The TSM-prefixed name is an alias/facade in the catalog, not a
  second implementation.
- `repository_area_present`: related files or assets exist under a directory, but this is not proof of a compiled module.
- `not_inventoried`: no implementation path was found for the requested name.
  It remains unassigned; no empty module, fake service, generated terrain, or
  placeholder implementation is created to inflate coverage.

The single engineering authority is
`integrations/engineering-fabric/canonical_model.py` and its schema. All
module outputs that carry engineering geometry must preserve model identity,
version, CRS, vertical datum, axis order, units, provenance and solver evidence.
Presentation outputs never acquire engineering authority.

## Validation

Run:

    node scripts/ci/validate-tsm-module-catalog.mjs
    node --test tests/contracts/tsm-module-catalog.test.mjs

The validator checks every mapped owner path against the checkout and prevents
missing modules from being mislabeled as implementations.

## Windows/native acceptance

The native Windows acceptance matrix is maintained separately from this
inventory. Linux contract CI cannot certify proprietary Windows applications.
Blender, Unity, Unreal, Twinmotion, Mapbox and Natron must each produce a
versioned import/export receipt on a Windows host. Twinmotion's documented
Datasmith workflow is import/export or Direct Link and includes operator steps;
NatronRenderer supports headless project rendering. A successful CLI launch
alone is not a round-trip.
