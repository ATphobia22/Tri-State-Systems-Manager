/**
 * Online-first, static-Pages-compatible USGS + NOAA NWS NWPS current stage reader.
 * Auto-fetches live federal observations on load & station change (with manual refresh),
 * zero polling intervals, zero synthetic values, and strict datum labeling.
 * Sources:
 * - https://api.waterdata.usgs.gov/docs/ogcapi/
 * - https://api.water.noaa.gov/nwps/v1/
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { isUsgsStationId, parseGaugeStationRegistry, type GaugeStation } from '../lib/usgs-station-registry';

interface GaugeObservation {
  value: number;
  unit: string;
  timestamp: string;
  approval: string;
  qualifier: string;
  sourceUrl: string;
  stationId: string;
  dischargeCfs: number | null;
}

interface NwpsFloodCategories {
  lid: string | null;
  actionFt: number | null;
  minorFt: number | null;
  moderateFt: number | null;
  majorFt: number | null;
  datum: string | null;
}

const ENDPOINT = 'https://api.waterdata.usgs.gov/ogcapi/v1/collections/latest-continuous/items';
const NWPS_ENDPOINT = 'https://api.water.noaa.gov/nwps/v1/gauges';

function parseOptionalNumber(raw: unknown): number | null {
  if (typeof raw === 'number' && Number.isFinite(raw) && raw > -900) return raw;
  if (typeof raw === 'string' && raw.trim()) {
    const n = Number(raw);
    if (Number.isFinite(n) && n > -900) return n;
  }
  return null;
}

export default function PagesUSGSGaugeReader(): JSX.Element {
  const [stations, setStations] = useState<GaugeStation[]>([]);
  const [stationId, setStationId] = useState('03378500');
  const [status, setStatus] = useState('Connecting online-first to USGS Water Data OGC API & NOAA NWS NWPS…');
  const [busy, setBusy] = useState(false);
  const [reading, setReading] = useState<GaugeObservation | null>(null);
  const [nwps, setNwps] = useState<NwpsFloodCategories | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${import.meta.env.BASE_URL}data/tsm-river-gauge-locations.geojson`, { signal: controller.signal })
      .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then((payload: unknown) => {
        const items = parseGaugeStationRegistry(payload);
        setStations(items);
        if (items.length && !items.some((s) => s.stationId === stationId)) setStationId(items[0]!.stationId);
      })
      .catch((e: unknown) => {
        if (e instanceof Error && e.name === 'AbortError') return;
        setStatus('Station registry could not be loaded from the deployed Pages artifact.');
      });
    return () => { controller.abort(); abortRef.current?.abort(); };
    // The initial station ID is intentionally the existing published local registry default.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const getReading = useCallback(async (targetId?: string): Promise<void> => {
    const activeId = targetId ?? stationId;
    if (!isUsgsStationId(activeId) || !stations.some((s) => s.stationId === activeId)) {
      setStatus('Select a verified registry station first.');
      return;
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setReading(null);
    setNwps(null);
    setBusy(true);
    setStatus('Online-first: requesting live USGS stage (00065), discharge (00060), and NOAA NWS NWPS thresholds…');
    const timeout = setTimeout(() => controller.abort(), 20000);

    const url = new URL(ENDPOINT);
    url.searchParams.set('monitoring_location_id', `USGS-${activeId}`);
    url.searchParams.set('parameter_code', '00065');
    url.searchParams.set('limit', '3');
    url.searchParams.set('f', 'json');

    const dischargeUrl = new URL(ENDPOINT);
    dischargeUrl.searchParams.set('monitoring_location_id', `USGS-${activeId}`);
    dischargeUrl.searchParams.set('parameter_code', '00060');
    dischargeUrl.searchParams.set('limit', '2');
    dischargeUrl.searchParams.set('f', 'json');

    try {
      const [stageRes, flowRes, nwpsRes] = await Promise.allSettled([
        fetch(url.toString(), { signal: controller.signal, headers: { Accept: 'application/geo+json, application/json' } }),
        fetch(dischargeUrl.toString(), { signal: controller.signal, headers: { Accept: 'application/geo+json, application/json' } }),
        fetch(`${NWPS_ENDPOINT}/${activeId}`, { signal: controller.signal, headers: { Accept: 'application/json' } }),
      ]);

      if (stageRes.status !== 'fulfilled' || !stageRes.value.ok) {
        const msg = stageRes.status === 'fulfilled' ? `USGS HTTP ${stageRes.value.status}` : String(stageRes.reason);
        throw new Error(msg);
      }

      const data = await stageRes.value.json() as { type?: string; features?: { properties?: Record<string, unknown> }[] };
      if (data.type !== 'FeatureCollection') throw new Error('USGS did not return an OGC feature collection');
      const features = (data.features ?? []).filter((f) => f.properties?.monitoring_location_id === `USGS-${activeId}`
        && f.properties?.parameter_code === '00065');
      const records = features.map((f) => {
        const p = f.properties ?? {};
        const raw = p.value;
        const numeric = typeof raw === 'number' ? raw : typeof raw === 'string' && raw.trim() ? Number(raw) : Number.NaN;
        const time = typeof p.time === 'string' ? p.time : '';
        const unit = typeof p.unit_of_measure === 'string' ? p.unit_of_measure : '';
        const approval = Array.isArray(p.approval_status) ? p.approval_status.join(', ') : typeof p.approval_status === 'string' ? p.approval_status : 'unreported';
        const qualifier = typeof p.qualifier === 'string' ? p.qualifier : Array.isArray(p.qualifier) ? p.qualifier.join(', ') : '';
        return { value: numeric, timestamp: time, unit, approval, qualifier };
      }).filter((p) => Number.isFinite(p.value) && p.timestamp);
      records.sort((a, b) => Date.parse(b.timestamp) - Date.parse(a.timestamp));

      let dischargeCfs: number | null = null;
      if (flowRes.status === 'fulfilled' && flowRes.value.ok) {
        const flowJson = await flowRes.value.json() as { features?: { properties?: Record<string, unknown> }[] };
        const flowFeat = (flowJson.features ?? []).find((f) => f.properties?.parameter_code === '00060');
        dischargeCfs = parseOptionalNumber(flowFeat?.properties?.value);
      }

      if (nwpsRes.status === 'fulfilled' && nwpsRes.value.ok) {
        const nwpsJson = await nwpsRes.value.json() as {
          lid?: string;
          flood?: {
            categories?: {
              action?: { stage?: unknown };
              minor?: { stage?: unknown };
              moderate?: { stage?: unknown };
              major?: { stage?: unknown };
            };
            stageDatum?: string;
          };
        };
        const cats = nwpsJson.flood?.categories;
        setNwps({
          lid: typeof nwpsJson.lid === 'string' ? nwpsJson.lid : null,
          actionFt: parseOptionalNumber(cats?.action?.stage),
          minorFt: parseOptionalNumber(cats?.minor?.stage),
          moderateFt: parseOptionalNumber(cats?.moderate?.stage),
          majorFt: parseOptionalNumber(cats?.major?.stage),
          datum: typeof nwpsJson.flood?.stageDatum === 'string' ? nwpsJson.flood.stageDatum : null,
        });
      }

      if (records.length === 0) {
        setStatus('USGS returned no usable recent gage-height observation for this station. No value was filled in.');
      } else {
        const record = records[0]!;
        setReading({
          value: record.value,
          unit: record.unit || 'unit not reported',
          timestamp: record.timestamp,
          approval: record.approval,
          qualifier: record.qualifier,
          sourceUrl: url.toString(),
          stationId: activeId,
          dischargeCfs,
        });
        setStatus('Live online-first USGS observation received. Stage is on its original gage reference, not NAVD88.');
      }
    } catch (e: unknown) {
      if (e instanceof Error && e.name === 'AbortError') return;
      setStatus(`Live USGS request unavailable: ${e instanceof Error ? e.message : String(e)}. Open the official station link to inspect the source; no observation is inferred.`);
    } finally {
      clearTimeout(timeout);
      setBusy(false);
    }
  }, [stationId, stations]);

  // Online-first: automatically fetch live stage when station registry loads or station changes.
  useEffect(() => {
    if (stations.some((s) => s.stationId === stationId)) {
      void getReading(stationId);
    }
  }, [stationId, stations, getReading]);

  const station = stations.find((s) => s.stationId === stationId);
  const maxScaleFt = Math.max(
    reading?.value ?? 0,
    nwps?.majorFt ?? 0,
    nwps?.moderateFt ?? 0,
    nwps?.minorFt ?? 0,
    nwps?.actionFt ?? 0,
    10,
  ) * 1.1;

  const floodBadge = (() => {
    if (!reading || !nwps) return null;
    if (nwps.majorFt !== null && reading.value >= nwps.majorFt) return { label: 'MAJOR FLOOD STAGE', bg: '#991b1b' };
    if (nwps.moderateFt !== null && reading.value >= nwps.moderateFt) return { label: 'MODERATE FLOOD STAGE', bg: '#c2410c' };
    if (nwps.minorFt !== null && reading.value >= nwps.minorFt) return { label: 'MINOR FLOOD STAGE', bg: '#b45309' };
    if (nwps.actionFt !== null && reading.value >= nwps.actionFt) return { label: 'ACTION STAGE', bg: '#a16207' };
    return { label: 'BELOW ACTION STAGE', bg: '#166534' };
  })();

  return (
    <section aria-label="Direct source current USGS gage height reader">
      <h2>Current river conditions — online-first from USGS &amp; NOAA NWS</h2>
      <p>Automatically fetches the latest observation from public federal APIs (USGS Water Data OGC &amp; NOAA NWS NWPS) with graceful fallback. Never an emergency warning or certified water-surface elevation.</p>
      <label htmlFor="tsm-pages-gauge-select">Gauge station{' '}
        <select
          id="tsm-pages-gauge-select"
          value={stationId}
          onChange={(e) => {
            setStationId(e.target.value);
            setReading(null);
            setNwps(null);
          }}
        >
          {stations.map((s) => <option key={s.stationId} value={s.stationId}>{s.name}</option>)}
        </select>
      </label>
      {station && (
        <p className="tsm-atlas-note">
          USGS {station.stationId} · {station.river} ·{' '}
          <a href={station.sourceUri} target="_blank" rel="noopener noreferrer">Official monitoring location and fallback</a>
        </p>
      )}
      <button className="tsm-atlas-reset" type="button" onClick={() => void getReading()} disabled={busy || !station}>
        {busy ? 'Contacting USGS & NWPS…' : 'Refresh live gage height (00065)'}
      </button>
      <p role="status" aria-live="polite" className="tsm-atlas-note">{status}</p>
      {reading && (
        <article className="tsm-atlas-history-record">
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center', marginBottom: '0.4rem' }}>
            <h3 style={{ margin: 0 }}>Latest retrieved stage</h3>
            {floodBadge && (
              <span style={{ fontSize: '0.72rem', fontWeight: 700, padding: '0.15rem 0.5rem', borderRadius: '999px', background: floodBadge.bg, color: '#ffffff' }}>
                {floodBadge.label}
              </span>
            )}
          </div>
          <p>
            <strong>{reading.value} {reading.unit}</strong>
            {reading.dischargeCfs !== null ? ` · Discharge: ${reading.dischargeCfs.toLocaleString()} cfs` : ''}
            {' '}— station gage reference ONLY; no NAVD88 conversion.
          </p>

          {nwps && (nwps.actionFt !== null || nwps.minorFt !== null) && (
            <div style={{ margin: '0.65rem 0', padding: '0.55rem', borderRadius: '6px', background: '#f8fafc', border: '1px solid #cbd5e1' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: '#475569', marginBottom: '0.25rem' }}>
                <span>NOAA NWPS Flood-Stage Scale {nwps.lid ? `(${nwps.lid})` : ''}</span>
                <span>0 to {maxScaleFt.toFixed(1)} ft</span>
              </div>
              <div style={{ position: 'relative', height: '14px', borderRadius: '7px', background: '#e2e8f0', overflow: 'hidden' }}>
                <div
                  style={{
                    width: `${Math.min(100, Math.max(2, (reading.value / maxScaleFt) * 100))}%`,
                    height: '100%',
                    background: floodBadge?.bg ?? '#0284c7',
                    transition: 'width 0.3s ease',
                  }}
                />
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', marginTop: '0.35rem', fontSize: '0.74rem', color: '#334155' }}>
                {nwps.actionFt !== null && <span>Action: {nwps.actionFt} ft</span>}
                {nwps.minorFt !== null && <span>Minor: {nwps.minorFt} ft</span>}
                {nwps.moderateFt !== null && <span>Moderate: {nwps.moderateFt} ft</span>}
                {nwps.majorFt !== null && <span>Major: {nwps.majorFt} ft</span>}
                {nwps.datum && <span>NWPS Datum: {nwps.datum}</span>}
              </div>
            </div>
          )}

          <dl>
            <dt>Station</dt><dd>USGS-{reading.stationId}</dd>
            <dt>Observed at</dt><dd>{reading.timestamp}</dd>
            <dt>Approval</dt><dd>{reading.approval}</dd>
            <dt>Qualifiers</dt><dd>{reading.qualifier || 'none reported'}</dd>
          </dl>
          <a href={reading.sourceUrl} target="_blank" rel="noopener noreferrer">Inspect exact USGS data request</a>
        </article>
      )}
      <p className="tsm-atlas-note">Online-first on load/selection without background polling. Confirm timestamp and provisional approval before interpreting.</p>
    </section>
  );
}
