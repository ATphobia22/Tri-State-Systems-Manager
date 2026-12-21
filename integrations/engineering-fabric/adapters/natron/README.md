# Natron adapter

Natron is a compositing and presentation endpoint, not an engineering geometry
authority. The canonical adapter package supplies imagery, image sequences,
EXR plates and a receipt sidecar. Use the receipt to associate each plate with
the canonical model ID/version, CRS, vertical datum, units and source hashes.

The adapter intentionally does not claim that Natron imports GIS geometry or
performs coordinate transformations. Build composites from verified render
outputs produced by Blender, Unreal or another approved renderer. Preserve the
TSM receipt beside the Natron project and final render. Do not replace model
evidence with composited imagery.
