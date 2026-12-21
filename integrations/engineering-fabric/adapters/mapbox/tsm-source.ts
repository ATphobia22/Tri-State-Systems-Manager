export interface TSMAdapterReceipt {
  schemaVersion: "TSM-AdapterReceipt-1.0";
  target: "mapbox";
  modelId: string;
  modelVersion: string;
  spatialReference: { horizontalCrs: string; verticalDatum: string | null; coordinateEpoch: number | null; axisOrder: string };
  units: Record<string, string>;
  assets: Array<{ id: string; role: string; packagePath: string; sha256: string; coordinateSpace: string; unit: string; authorityClass: string }>;
  provenance: unknown;
  solverEvidence: unknown[];
  authorityPolicy: { canonicalModelRemainsAuthoritative: true; adapterMayMutateCanonicalModel: false; implicitReprojection: false; implicitUnitConversion: false; engineeringAcceptanceGranted: false };
}

export function assertMapboxReceipt(receipt: TSMAdapterReceipt): void {
  if (receipt.schemaVersion !== "TSM-AdapterReceipt-1.0" || receipt.target !== "mapbox") throw new Error("Invalid TSM Mapbox adapter receipt.");
  if (!["EPSG:4326", "OGC:CRS84"].includes(receipt.spatialReference.horizontalCrs.toUpperCase())) throw new Error("Mapbox requires explicit WGS84 geographic coordinates; reproject upstream with transformation evidence.");
  if (receipt.spatialReference.axisOrder !== "longitude-latitude") throw new Error("RFC 7946 GeoJSON requires longitude, latitude coordinate order.");
  if (receipt.authorityPolicy.implicitReprojection || receipt.authorityPolicy.implicitUnitConversion) throw new Error("Implicit coordinate or unit conversion is forbidden.");
}

export function tsmMapSource(receipt: TSMAdapterReceipt, baseUrl: string): Array<{ type: "geojson"; data: string }> {
  assertMapboxReceipt(receipt);
  return receipt.assets.filter(asset => asset.packagePath.toLowerCase().endsWith(".geojson"))
    .map(asset => ({ type: "geojson", data: baseUrl.replace(/\/$/, "") + "/" + asset.packagePath }));
}
