import { useEffect, useMemo, useState, type CSSProperties, type FormEvent } from 'react';
import {
  appendEnvironmentalRecord,
  openEnvironmentalJournal,
  readCellJournalPage,
  type EnvironmentalJournalCursor,
  type EnvironmentalRecord,
} from '../lib/h3-environmental-journal';
import { toH3Cell } from '../lib/h3-spatial-fabric';
import { createUserReportedCellRecord } from '../lib/environmental-cell-entry';

const panelStyle: CSSProperties = {
  marginTop: 18,
  padding: 16,
  background: '#ffffff',
  border: '1px solid #cbd5e1',
  borderRadius: 12,
};
const fieldStyle: CSSProperties = {
  display: 'grid',
  gap: 5,
  minWidth: 0,
  fontWeight: 600,
};
const inputStyle: CSSProperties = {
  width: '100%',
  minHeight: 42,
  boxSizing: 'border-box',
  border: '1px solid #94a3b8',
  borderRadius: 7,
  padding: '8px 10px',
  color: '#17324d',
  background: '#ffffff',
  font: 'inherit',
};

export default function EnvironmentalCellJournal(): JSX.Element {
  const [database, setDatabase] = useState<IDBDatabase | null>(null);
  const [storageState, setStorageState] = useState<'opening' | 'ready' | 'unavailable'>('opening');
  const [storageError, setStorageError] = useState('');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [resolution, setResolution] = useState('9');
  const [kind, setKind] = useState<EnvironmentalRecord['kind']>('visitation');
  const [note, setNote] = useState('');
  const [activeCellId, setActiveCellId] = useState<string | null>(null);
  const [records, setRecords] = useState<EnvironmentalRecord[]>([]);
  const [hasOlderRecords, setHasOlderRecords] = useState(false);
  const [nextCursor, setNextCursor] = useState<EnvironmentalJournalCursor | null>(null);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let opened: IDBDatabase | null = null;
    try {
      void openEnvironmentalJournal().then((db) => {
        opened = db;
        if (cancelled) {
          db.close();
          return;
        }
        setDatabase(db);
        setStorageState('ready');
      }).catch((reason: unknown) => {
        if (!cancelled) {
          setStorageState('unavailable');
          setStorageError(reason instanceof Error ? reason.message : String(reason));
        }
      });
    } catch (reason) {
      setStorageState('unavailable');
      setStorageError(reason instanceof Error ? reason.message : String(reason));
    }
    return () => {
      cancelled = true;
      opened?.close();
    };
  }, []);

  const preview = useMemo(() => {
    if (!latitude.trim() || !longitude.trim()) return { cellId: null as string | null, error: '' };
    try {
      return {
        cellId: toH3Cell(Number(latitude), Number(longitude), Number(resolution)),
        error: '',
      };
    } catch (reason) {
      return {
        cellId: null as string | null,
        error: reason instanceof Error ? reason.message : String(reason),
      };
    }
  }, [latitude, longitude, resolution]);

  async function loadCellHistory(): Promise<void> {
    setError('');
    setStatus('');
    if (!database || !preview.cellId) {
      setError('Enter valid WGS84 latitude and longitude before loading a cell.');
      return;
    }
    setBusy(true);
    try {
      const page = await readCellJournalPage(database, preview.cellId, 100);
      setActiveCellId(preview.cellId);
      setRecords(page.items);
      setHasOlderRecords(page.hasMore);
      setNextCursor(page.nextCursor);
      setStatus(
        'Loaded the latest ' + page.items.length + ' local record(s) for this H3 cell.' +
        (page.hasMore ? ' Older records are available.' : ''),
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  async function loadOlderHistory(): Promise<void> {
    setError('');
    if (!database || !activeCellId || !nextCursor || busy) return;
    setBusy(true);
    try {
      const page = await readCellJournalPage(database, activeCellId, 100, nextCursor);
      setRecords((current) => [...page.items, ...current]);
      setHasOlderRecords(page.hasMore);
      setNextCursor(page.nextCursor);
      setStatus('Loaded ' + page.items.length + ' older local record(s).');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  async function saveEntry(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setError('');
    setStatus('');
    if (!database) {
      setError('Local IndexedDB is unavailable; no entry was saved.');
      return;
    }
    setBusy(true);
    try {
      const record = await createUserReportedCellRecord({
        latitude: Number(latitude),
        longitude: Number(longitude),
        resolution: Number(resolution),
        kind,
        note,
      });
      await appendEnvironmentalRecord(database, record);
      const page = await readCellJournalPage(database, record.cellId, 100);
      setActiveCellId(record.cellId);
      setRecords(page.items);
      setHasOlderRecords(page.hasMore);
      setNextCursor(page.nextCursor);
      setStatus('Saved locally. This entry is user-reported and not independently verified.');
      setNote('');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  const visibleRecords = [...records].reverse();

  return (
    <section style={panelStyle} aria-labelledby="environmental-cell-journal-title">
      <h2 id="environmental-cell-journal-title" style={{ margin: '0 0 6px', fontSize: '1.2rem' }}>
        H3 cell visits and environmental history
      </h2>
      <p style={{ lineHeight: 1.55, marginTop: 0 }}>
        Record a user-reported visit, weather note, seasonal change, or other environmental observation.
        Coordinates are entered manually and converted to a persistent H3 cell ID.
      </p>
      <p data-testid="environmental-cell-storage-status" role="status" style={{ fontSize: 13, color: storageState === 'ready' ? '#166534' : '#92400e' }}>
        Local IndexedDB: {storageState}
        {storageError ? ' — ' + storageError : ''}
      </p>

      <form onSubmit={(event) => void saveEntry(event)}>
        <fieldset disabled={storageState !== 'ready' || busy} style={{ border: 0, padding: 0, margin: 0 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12 }}>
            <label style={fieldStyle} htmlFor="environmental-cell-latitude">
              Latitude (WGS84)
              <input
                id="environmental-cell-latitude"
                data-testid="environmental-cell-latitude"
                type="number"
                step="any"
                min="-90"
                max="90"
                value={latitude}
                onChange={(event) => setLatitude(event.currentTarget.value)}
                style={inputStyle}
                required
              />
            </label>
            <label style={fieldStyle} htmlFor="environmental-cell-longitude">
              Longitude (WGS84)
              <input
                id="environmental-cell-longitude"
                data-testid="environmental-cell-longitude"
                type="number"
                step="any"
                min="-180"
                max="180"
                value={longitude}
                onChange={(event) => setLongitude(event.currentTarget.value)}
                style={inputStyle}
                required
              />
            </label>
            <label style={fieldStyle} htmlFor="environmental-cell-resolution">
              H3 resolution
              <select
                id="environmental-cell-resolution"
                data-testid="environmental-cell-resolution"
                value={resolution}
                onChange={(event) => setResolution(event.currentTarget.value)}
                style={inputStyle}
              >
                {[5, 7, 9, 11, 13, 15].map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
            <label style={fieldStyle} htmlFor="environmental-cell-kind">
              History type
              <select
                id="environmental-cell-kind"
                data-testid="environmental-cell-kind"
                value={kind}
                onChange={(event) => setKind(event.currentTarget.value as EnvironmentalRecord['kind'])}
                style={inputStyle}
              >
                <option value="visitation">Cell visit</option>
                <option value="weather">Weather note</option>
                <option value="season">Seasonal change</option>
                <option value="environment">Environmental note</option>
              </select>
            </label>
          </div>
          <p data-testid="environmental-cell-preview" style={{ fontFamily: 'ui-monospace, monospace', overflowWrap: 'anywhere' }}>
            H3 cell: {preview.cellId ?? 'not yet resolved'}
          </p>
          {preview.error && <p role="alert" style={{ color: '#b91c1c' }}>{preview.error}</p>}
          <label style={fieldStyle} htmlFor="environmental-cell-note">
            Observation note
            <textarea
              id="environmental-cell-note"
              data-testid="environmental-cell-note"
              value={note}
              onChange={(event) => setNote(event.currentTarget.value)}
              maxLength={2000}
              rows={3}
              style={{ ...inputStyle, minHeight: 88, resize: 'vertical' }}
              placeholder="Describe what you personally observed. Do not enter private personal or parcel information."
              required
            />
          </label>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 12 }}>
            <button
              type="submit"
              data-testid="environmental-cell-save"
              disabled={!preview.cellId || !note.trim() || busy || storageState !== 'ready'}
              style={{ minHeight: 42, padding: '8px 14px', border: 0, borderRadius: 7, background: '#155e75', color: '#ffffff', fontWeight: 700 }}
            >
              Save local history entry
            </button>
            <button
              type="button"
              data-testid="environmental-cell-load"
              onClick={() => void loadCellHistory()}
              disabled={!preview.cellId || busy || storageState !== 'ready'}
              style={{ minHeight: 42, padding: '8px 14px', border: '1px solid #64748b', borderRadius: 7, background: '#ffffff', color: '#17324d', fontWeight: 700 }}
            >
              Load cell history
            </button>
            {hasOlderRecords && activeCellId && (
              <button
                type="button"
                data-testid="environmental-cell-load-older"
                onClick={() => void loadOlderHistory()}
                disabled={busy || storageState !== 'ready'}
                style={{ minHeight: 42, padding: '8px 14px', border: '1px solid #64748b', borderRadius: 7, background: '#ffffff', color: '#17324d', fontWeight: 700 }}
              >
                Load older records
              </button>
            )}
          </div>
        </fieldset>
      </form>

      <p data-testid="environmental-cell-status" role="status" aria-live="polite">{status}</p>
      {error && <p role="alert" style={{ color: '#b91c1c' }}>{error}</p>}
      {activeCellId && <p style={{ fontFamily: 'ui-monospace, monospace', overflowWrap: 'anywhere' }}>History for {activeCellId}</p>}
      <ol style={{ paddingLeft: 22, display: 'grid', gap: 10 }}>
        {visibleRecords.map((record) => (
          <li key={record.recordId} data-testid="environmental-cell-entry">
            <strong>{record.kind}</strong> — {new Date(record.recordedAt).toLocaleString()}
            <div>{String(record.values.note ?? '')}</div>
            <small>
              {record.evidenceClass} · {String(record.values.reportingMode ?? 'recorded')} · SHA-256 {record.sourceSha256?.slice(0, 12) ?? 'unavailable'}…
            </small>
          </li>
        ))}
      </ol>
      {hasOlderRecords && <p>Showing {records.length} loaded records. Older records remain stored in IndexedDB and can be loaded on demand.</p>}
      {activeCellId && records.length === 0 && <p>No local records exist for this cell yet.</p>}
      <p style={{ fontSize: 12, lineHeight: 1.5, color: '#475569', marginBottom: 0 }}>
        Storage is local to this browser/device and is not synchronized to a server. The SHA-256 digest covers this entry&apos;s canonical content;
        it is not an external agency checksum. User-reported entries are not independently verified and are not engineering observations.
        Official USGS/NOAA data remains in the separate source-linked reader above.
      </p>
    </section>
  );
}
