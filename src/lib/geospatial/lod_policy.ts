/** CityGML / public twin LoD policy — fail-closed indoor. */
export const CANONICAL_EPSG = 26916 as const;
export const LOD3_PRECISION = {
  positionalMaxM: 0.5,
  heightMaxM: 0.5,
  mlsRelativeCm: [1, 3] as const,
} as const;
export const LOD4_INDOOR = {
  minLod: 4.0,
  maxLod: 4.2,
  publicAllowsIndoor: false,
} as const;
export type HeightSource = "OBSERVED" | "DERIVED" | "UNAVAILABLE";
export function publicAllowsIndoor(): boolean {
  return LOD4_INDOOR.publicAllowsIndoor;
}
export function classifyBuildingLod(input: {
  hasRoofSurfaces: boolean;
  hasOpenings: boolean;
  hasInterior: boolean;
  heightSource: HeightSource;
}): 0 | 1 | 2 | 3 | 4 {
  if (input.hasInterior && publicAllowsIndoor()) return 4;
  if (input.hasInterior && !publicAllowsIndoor()) {
    return input.hasOpenings ? 3 : input.hasRoofSurfaces ? 2 : 1;
  }
  if (input.hasOpenings) return 3;
  if (input.hasRoofSurfaces) return 2;
  if (input.heightSource !== "UNAVAILABLE") return 1;
  return 0;
}
export function validateLod3Openings(args: {
  openingCount: number;
  positionalErrorM: number;
  heightErrorM: number;
}): { ok: boolean; reasons: string[] } {
  const reasons: string[] = [];
  if (args.openingCount < 1) reasons.push("lod3_requires_openings");
  if (args.positionalErrorM > LOD3_PRECISION.positionalMaxM) reasons.push("positional_error_exceeds_0_5m");
  if (args.heightErrorM > LOD3_PRECISION.heightMaxM) reasons.push("height_error_exceeds_0_5m");
  return { ok: reasons.length === 0, reasons };
}
