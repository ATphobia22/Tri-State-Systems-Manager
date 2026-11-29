/** Road-closure feed is intentionally unavailable until an authoritative state source is configured. */
export type ClosureSeverity = 'advisory' | 'lane' | 'full' | 'emergency';

export interface RoadClosure {
  id: string;
  route: string;
  countyFips: string;
  severity: ClosureSeverity;
  startIso: string;
  endIso?: string;
  geomWgs84?: GeoJSON.Geometry;
  source: string;
}

export class RoadClosureFeedUnavailableError extends Error {
  readonly code = 'ROAD_CLOSURE_FEED_NOT_CONFIGURED';

  constructor() {
    super('No authoritative INDOT/IDOT/KYTC road-closure provider is configured; refusing to synthesize closure records.');
    this.name = 'RoadClosureFeedUnavailableError';
  }
}

/**
 * Do not turn unknown or absent fields into plausible-looking closure records.
 * A real adapter must validate source identity, timestamps, geometry, county
 * FIPS, severity, and source freshness before returning any record.
 */
export function ingestClosures(_raw: unknown[]): never {
  throw new RoadClosureFeedUnavailableError();
}
