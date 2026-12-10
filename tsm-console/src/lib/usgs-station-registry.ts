export interface GaugeStation {
  stationId: string;
  name: string;
  river: string;
  sourceUri: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export function isUsgsStationId(value: unknown): value is string {
  return typeof value === 'string' && /^[0-9]{8}$/.test(value);
}

export function safeUsgsLocationUri(value: unknown, stationId: unknown): string | null {
  if (typeof value !== 'string' || !isUsgsStationId(stationId)) return null;
  try {
    const url = new URL(value);
    const expectedPath = '/monitoring-location/USGS-' + stationId;
    if (url.origin !== 'https://waterdata.usgs.gov'
      || (url.pathname !== expectedPath && url.pathname !== expectedPath + '/')
      || url.search !== ''
      || url.hash !== ''
      || url.username !== ''
      || url.password !== '') {
      return null;
    }
    return url.toString();
  } catch {
    return null;
  }
}

export function parseGaugeStationRegistry(payload: unknown): GaugeStation[] {
  if (!isRecord(payload) || payload.type !== 'FeatureCollection' || !Array.isArray(payload.features)) {
    return [];
  }

  const seen = new Set<string>();
  const stations: GaugeStation[] = [];
  for (const feature of payload.features) {
    if (!isRecord(feature) || !isRecord(feature.properties)) continue;
    const properties = feature.properties;
    const stationId = properties.stationId;
    const name = properties.name;
    const river = properties.river;
    const sourceUri = safeUsgsLocationUri(properties.sourceUri, stationId);
    if (!isUsgsStationId(stationId)
      || typeof name !== 'string' || name.trim() === ''
      || typeof river !== 'string' || river.trim() === ''
      || sourceUri === null
      || seen.has(stationId)) {
      continue;
    }
    seen.add(stationId);
    stations.push({ stationId, name: name.trim(), river: river.trim(), sourceUri });
  }
  return stations;
}
