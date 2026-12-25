import { useState, type FormEvent } from 'react';
import { searchTelemetry, type TelemetrySearchRequest, type TelemetrySearchResponse } from '../lib/telemetry-api';
import { resolveApiBaseUrl } from '../lib/api-base';
import { isTelemetryNativeAvailable, searchTelemetryNative } from '../lib/telemetry-native-bridge';

type SpatialLayer = '' | 'idnr_floodways' | 'parcels';

function parseBoundingBox(value: string): [number, number, number, number] | undefined {
  if (!value.trim()) return undefined;
  const parts = value.split(',').map((part) => Number(part.trim()));
  if (parts.length !== 4 || parts.some((part) => !Number.isFinite(part))) {
    throw new TypeError('Enter four numeric coordinates: west,south,east,north.');
  }
  return [parts[0], parts[1], parts[2], parts[3]];
}

const panelStyle = {
  background: '#ffffff',
  border: '1px solid #cbd5e1',
  borderRadius: 12,
  padding: 18,
  marginTop: 18,
  color: '#17324d',
} as const;

export default function TelemetrySemanticSearchPanel(): JSX.Element {
  const [query, setQuery] = useState('');
  const [gaugeId, setGaugeId] = useState('');
  const [bboxText, setBboxText] = useState('');
  const [since, setSince] = useState('');
  const [until, setUntil] = useState('');
  const [spatialLayer, setSpatialLayer] = useState<SpatialLayer>('');
  const [response, setResponse] = useState<TelemetrySearchResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setError(null);
    setResponse(null);
    setLoading(true);
    try {
      const baseUrl = resolveApiBaseUrl() || window.location.origin;
      const request: TelemetrySearchRequest = {
        query,
        gauge_id: gaugeId.trim() || undefined,
        bbox: parseBoundingBox(bboxText),
        since: since ? new Date(since).toISOString() : undefined,
        until: until ? new Date(until).toISOString() : undefined,
        spatial_layer: spatialLayer || undefined,
        k: 32,
        max_candidates: 50000,
      };
      const result = isTelemetryNativeAvailable()
        ? await searchTelemetryNative(request)
        : await searchTelemetry(baseUrl, request);
      setResponse(result);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Telemetry search failed.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <section style={panelStyle} aria-labelledby="telemetry-semantic-search-title">
      <h2 id="telemetry-semantic-search-title" style={{ margin: '0 0 8px', fontSize: '1.15rem' }}>
        Verified telemetry semantic search
      </h2>
      <p style={{ margin: '0 0 14px', lineHeight: 1.55, color: '#475569' }}>
        Search source-verified USGS observations and NOAA flood-category metadata. PostgreSQL/PostGIS
        applies station, time, and spatial filters before TurboVec ranks the permitted candidates.
        A 00065 result is gage height in GAGE_DATUM, not NAVD88 water-surface elevation.
      </p>
      <form onSubmit={submit} style={{ display: 'grid', gap: 10, gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))' }}>
        <label style={{ display: 'grid', gap: 5, gridColumn: '1 / -1', fontWeight: 600 }}>
          Search query
          <input
            value={query}
            onChange={(event) => setQuery(event.currentTarget.value)}
            required
            maxLength={2048}
            placeholder="e.g. provisional gage height near floodway with moderate flood category"
            style={{ minHeight: 42, border: '1px solid #94a3b8', borderRadius: 7, padding: '8px 10px' }}
          />
        </label>
        <label style={{ display: 'grid', gap: 5, fontWeight: 600 }}>
          USGS station ID (optional)
          <input
            value={gaugeId}
            onChange={(event) => setGaugeId(event.currentTarget.value)}
            inputMode="numeric"
            pattern="[0-9]{8}"
            maxLength={8}
            placeholder="03378500"
            style={{ minHeight: 42, border: '1px solid #94a3b8', borderRadius: 7, padding: '8px 10px' }}
          />
        </label>
        <label style={{ display: 'grid', gap: 5, fontWeight: 600 }}>
          PostGIS layer (optional)
          <select
            value={spatialLayer}
            onChange={(event) => setSpatialLayer(event.currentTarget.value as SpatialLayer)}
            style={{ minHeight: 42, border: '1px solid #94a3b8', borderRadius: 7, padding: '8px 10px', background: '#fff' }}
          >
            <option value="">No polygon layer</option>
            <option value="idnr_floodways">IDNR floodways</option>
            <option value="parcels">Parcels</option>
          </select>
        </label>
        <label style={{ display: 'grid', gap: 5, fontWeight: 600 }}>
          Since (local time)
          <input
            type="datetime-local"
            value={since}
            onChange={(event) => setSince(event.currentTarget.value)}
            style={{ minHeight: 42, border: '1px solid #94a3b8', borderRadius: 7, padding: '8px 10px' }}
          />
        </label>
        <label style={{ display: 'grid', gap: 5, fontWeight: 600 }}>
          Until (local time)
          <input
            type="datetime-local"
            value={until}
            onChange={(event) => setUntil(event.currentTarget.value)}
            style={{ minHeight: 42, border: '1px solid #94a3b8', borderRadius: 7, padding: '8px 10px' }}
          />
        </label>
        <label style={{ display: 'grid', gap: 5, gridColumn: '1 / -1', fontWeight: 600 }}>
          WGS84 bounding box (optional)
          <input
            value={bboxText}
            onChange={(event) => setBboxText(event.currentTarget.value)}
            placeholder="west,south,east,north — EPSG:4326"
            style={{ minHeight: 42, border: '1px solid #94a3b8', borderRadius: 7, padding: '8px 10px' }}
          />
        </label>
        <div style={{ gridColumn: '1 / -1', display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          <button type="submit" disabled={loading || !query.trim()} style={{
            minHeight: 42, border: 0, borderRadius: 7, padding: '8px 16px',
            background: loading ? '#64748b' : '#155e75', color: '#fff', fontWeight: 700,
            cursor: loading ? 'wait' : 'pointer',
          }}>
            {loading ? 'Searching…' : 'Search verified telemetry'}
          </button>
          <span style={{ fontSize: 12, color: '#64748b' }}>User-triggered request; no background polling.</span>
        </div>
      </form>
      {error && <p role="alert" style={{ marginTop: 12, color: '#b91c1c' }}>{error}</p>}
      {response && (
        <div aria-live="polite" style={{ marginTop: 16 }}>
          <p style={{ color: '#475569', fontSize: 13 }}>
            {response.returned_count} results from {response.candidate_count} SQL-authorized candidates · {response.index} · {response.calibration_state} calibration
          </p>
          {response.results.length === 0 && <p>No indexed observations matched the filters.</p>}
          <div style={{ display: 'grid', gap: 10 }}>
            {response.results.map((item) => {
              const isStage = item.parameter_code === '00065';
              const displayedValue = isStage ? item.value_ft : item.value_raw;
              const unit = isStage ? 'ft · GAGE_DATUM' : 'cfs';
              return (
                <article key={String(item.vector_id) + item.time} style={{
                  border: '1px solid #dbe4ee', borderRadius: 8, padding: 12, background: '#f8fafc',
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
                    <strong>{item.site_no} · {isStage ? 'Gage height' : 'Discharge'}</strong>
                    <span style={{ fontSize: 12, color: '#475569' }}>Semantic score {item.score.toFixed(4)}</span>
                  </div>
                  <p style={{ margin: '5px 0', fontSize: 18, fontWeight: 700 }}>
                    {displayedValue === null ? 'Unavailable' : displayedValue.toLocaleString()} {unit}
                  </p>
                  <p style={{ margin: '4px 0', fontSize: 12, color: '#475569' }}>
                    {new Date(item.time).toLocaleString()} · {item.quality_status} (code {item.quality_code}) · {item.datum_gate_status}
                  </p>
                  <p style={{ margin: '4px 0', fontSize: 12, color: '#475569' }}>
                    NOAA observed: {item.nwps_observed_category ?? 'unavailable'} · forecast: {item.nwps_forecast_category ?? 'unavailable'}
                  </p>
                  <p style={{ margin: '4px 0', fontSize: 11, color: '#64748b', overflowWrap: 'anywhere' }}>
                    USGS SHA-256: {item.source_content_sha256}
                  </p>
                  {item.source_uri && <a href={item.source_uri} target="_blank" rel="noreferrer" style={{ color: '#0369a1', fontSize: 12 }}>Open USGS source</a>}
                </article>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
