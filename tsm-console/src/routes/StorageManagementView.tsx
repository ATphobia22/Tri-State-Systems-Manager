import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router';

type StorageProvider = {
  id: string;
  kind: 'local' | 'google-drive' | 's3-compatible';
  name: string;
  connection: 'reachable' | 'unavailable' | 'unverified';
  quota: { total?: number; used?: number; free?: number; trashed?: number; other?: number; objects?: number } | null;
};

type StorageEntry = {
  name: string;
  isDirectory: boolean;
  size: number | null;
  modifiedAt: string | null;
};

type StorageReceipt = {
  operationId: string;
  completedAt: string;
  bytes: number;
  sourceSha256: string;
  destinationSha256: string;
  status: 'verified' | 'verification_failed';
  verification: 'sha256';
  source: { providerId: string; path: string };
  destination: { providerId: string; path: string };
};

function formatBytes(value: number | undefined): string {
  if (value === undefined || !Number.isFinite(value)) return 'Not reported';
  if (value === 0) return '0 B';
  const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB'];
  const index = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  return (value / 1024 ** index).toFixed(index === 0 ? 0 : 2) + ' ' + units[index];
}

function providerLabel(provider: StorageProvider): string {
  if (provider.kind === 'local') return provider.name;
  if (provider.kind === 'google-drive') return 'Google Drive · ' + provider.name;
  return 'S3-compatible · ' + provider.name;
}

async function readJson(response: Response): Promise<Record<string, unknown>> {
  const payload = await response.json() as Record<string, unknown>;
  if (!response.ok) {
    const message = typeof payload.error === 'string' ? payload.error : 'Storage request failed.';
    throw new Error(message);
  }
  return payload;
}

export default function StorageManagementView(): JSX.Element {
  const [providers, setProviders] = useState<StorageProvider[]>([]);
  const [policy, setPolicy] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [sourceProvider, setSourceProvider] = useState('local');
  const [sourcePath, setSourcePath] = useState('');
  const [destinationProvider, setDestinationProvider] = useState('');
  const [destinationPath, setDestinationPath] = useState('');
  const [browseProvider, setBrowseProvider] = useState('local');
  const [browsePath, setBrowsePath] = useState('');
  const [entries, setEntries] = useState<StorageEntry[]>([]);
  const [listing, setListing] = useState(false);
  const [receipt, setReceipt] = useState<StorageReceipt | null>(null);
  const [copying, setCopying] = useState(false);

  const refreshProviders = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const payload = await readJson(await fetch('/api/storage/providers', {
        method: 'GET',
        credentials: 'include',
        headers: { Accept: 'application/json' },
      }));
      const next = Array.isArray(payload.providers) ? payload.providers as StorageProvider[] : [];
      setProviders(next);
      setPolicy(payload.policy && typeof payload.policy === 'object' ? payload.policy as Record<string, unknown> : null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Storage providers could not be loaded.');
      setProviders([]);
      setPolicy(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refreshProviders(); }, [refreshProviders]);

  useEffect(() => {
    if (!providers.length) return;
    const local = providers.find((provider) => provider.id === 'local')?.id || providers[0].id;
    if (!providers.some((provider) => provider.id === sourceProvider)) setSourceProvider(local);
    if (!providers.some((provider) => provider.id === destinationProvider)) {
      setDestinationProvider(providers.find((provider) => provider.id !== local)?.id || local);
    }
    if (!providers.some((provider) => provider.id === browseProvider)) setBrowseProvider(local);
  }, [providers, sourceProvider, destinationProvider, browseProvider]);

  async function browse(): Promise<void> {
    setListing(true);
    setError('');
    try {
      const query = new URLSearchParams({ provider: browseProvider });
      if (browsePath) query.set('path', browsePath);
      const payload = await readJson(await fetch('/api/storage/list?' + query.toString(), {
        method: 'GET',
        credentials: 'include',
        headers: { Accept: 'application/json' },
      }));
      setEntries(Array.isArray(payload.entries) ? payload.entries as StorageEntry[] : []);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Storage listing failed.');
      setEntries([]);
    } finally {
      setListing(false);
    }
  }

  async function copyFile(event: React.FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setCopying(true);
    setError('');
    setReceipt(null);
    try {
      const payload = await readJson(await fetch('/api/storage/copy', {
        method: 'POST',
        credentials: 'include',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
          'X-TSM-CSRF': '1',
        },
        body: JSON.stringify({ sourceProvider, sourcePath, destinationProvider, destinationPath }),
      }));
      const result = payload.receipt as StorageReceipt;
      setReceipt(result);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Storage copy failed.');
    } finally {
      setCopying(false);
    }
  }

  const canCopy = providers.length > 0 && sourcePath.trim().length > 0 && destinationPath.trim().length > 0
    && sourceProvider !== destinationProvider || (sourcePath.trim().length > 0 && destinationPath.trim().length > 0);

  return (
    <main style={{ minHeight: '100vh', background: '#0b1220', color: '#e5e7eb', padding: 28, boxSizing: 'border-box', fontFamily: 'system-ui, sans-serif' }}>
      <div style={{ maxWidth: 1120, margin: '0 auto' }}>
        <p style={{ margin: '0 0 8px', color: '#94a3b8', fontSize: 13 }}>
          <Link to="/ops-dashboard" style={{ color: '#7dd3fc' }}>Operations</Link> / Storage
        </p>
        <h1 style={{ fontSize: 28, margin: '0 0 8px' }}>Storage management</h1>
        <p style={{ maxWidth: 850, color: '#aab6c5', lineHeight: 1.6 }}>
          Manage the local offline store, multiple Google Drive accounts, and S3-compatible object stores.
          Credentials stay in the operator-managed rclone configuration and are never returned to this page.
        </p>

        <section style={{ marginTop: 24, padding: 18, border: '1px solid #334155', borderRadius: 12, background: '#111c2e' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
            <h2 style={{ margin: 0, fontSize: 18 }}>Configured providers</h2>
            <button type="button" onClick={() => void refreshProviders()} disabled={loading} style={buttonStyle}>
              {loading ? 'Refreshing…' : 'Refresh providers'}
            </button>
          </div>
          {providers.length === 0 && !loading && !error && <p style={{ color: '#94a3b8' }}>No storage providers are available.</p>}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 12, marginTop: 14 }}>
            {providers.map((provider) => (
              <article key={provider.id} style={{ border: '1px solid #334155', borderRadius: 10, padding: 14, background: '#0d1727' }}>
                <strong>{providerLabel(provider)}</strong>
                <p style={{ margin: '8px 0', color: provider.connection === 'reachable' ? '#86efac' : '#fbbf24', fontSize: 13 }}>
                  {provider.connection === 'reachable' ? 'Reachable' : provider.connection === 'unavailable' ? 'Connection unavailable' : 'Configured · not verified'}
                </p>
                {provider.quota ? (
                  <div style={{ color: '#aab6c5', fontSize: 12, lineHeight: 1.6 }}>
                    <div>Used: {formatBytes(provider.quota.used)}</div>
                    <div>Free: {formatBytes(provider.quota.free)}</div>
                    <div>Total: {formatBytes(provider.quota.total)}</div>
                  </div>
                ) : <p style={{ margin: 0, color: '#64748b', fontSize: 12 }}>Quota not reported by provider.</p>}
              </article>
            ))}
          </div>
          {policy && <p style={{ margin: '14px 0 0', color: '#94a3b8', fontSize: 12 }}>
            Transfer policy: single-file copy · immutable destination · SHA-256 verification · deletes and sync disabled · limit {formatBytes(Number(policy.maximumTransferBytes))}
          </p>}
        </section>

        <section style={{ marginTop: 18, padding: 18, border: '1px solid #334155', borderRadius: 12, background: '#111c2e' }}>
          <h2 style={{ margin: '0 0 12px', fontSize: 18 }}>Browse a provider</h2>
          <div style={fieldRowStyle}>
            <label style={labelStyle}>Provider
              <select value={browseProvider} onChange={(event) => setBrowseProvider(event.target.value)} style={inputStyle}>
                {providers.map((provider) => <option key={provider.id} value={provider.id}>{providerLabel(provider)}</option>)}
              </select>
            </label>
            <label style={labelStyle}>Relative folder path
              <input value={browsePath} onChange={(event) => setBrowsePath(event.target.value)} placeholder="e.g. Posey/source" style={inputStyle} />
            </label>
            <button type="button" onClick={() => void browse()} disabled={listing || !providers.length} style={buttonStyle}>
              {listing ? 'Loading…' : 'List files'}
            </button>
          </div>
          {entries.length > 0 && (
            <div style={{ overflowX: 'auto', marginTop: 14 }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                <thead><tr><th style={cellStyle}>Name</th><th style={cellStyle}>Type</th><th style={cellStyle}>Size</th><th style={cellStyle}>Action</th></tr></thead>
                <tbody>
                  {entries.map((entry) => (
                    <tr key={entry.name}>
                      <td style={cellStyle}>{entry.name}</td>
                      <td style={cellStyle}>{entry.isDirectory ? 'Folder' : 'File'}</td>
                      <td style={cellStyle}>{entry.size === null ? '—' : formatBytes(entry.size)}</td>
                      <td style={cellStyle}>
                        <button type="button" disabled={entry.isDirectory} onClick={() => {
                          setSourceProvider(browseProvider);
                          setSourcePath(browsePath ? browsePath + '/' + entry.name : entry.name);
                        }} style={smallButtonStyle}>Use as source</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {entries.length === 0 && !listing && <p style={{ color: '#64748b', fontSize: 12 }}>No files listed yet. Browse a provider path to inspect its first level.</p>}
        </section>

        <section style={{ marginTop: 18, padding: 18, border: '1px solid #334155', borderRadius: 12, background: '#111c2e' }}>
          <h2 style={{ margin: '0 0 8px', fontSize: 18 }}>Copy and verify one file</h2>
          <p style={{ margin: '0 0 14px', color: '#94a3b8', fontSize: 13, lineHeight: 1.5 }}>
            Destination files are never overwritten. TSM computes SHA-256 on the source and destination after transfer and records a local receipt.
          </p>
          <form onSubmit={(event) => void copyFile(event)}>
            <div style={fieldRowStyle}>
              <label style={labelStyle}>Source provider
                <select value={sourceProvider} onChange={(event) => setSourceProvider(event.target.value)} style={inputStyle}>
                  {providers.map((provider) => <option key={provider.id} value={provider.id}>{providerLabel(provider)}</option>)}
                </select>
              </label>
              <label style={labelStyle}>Source file path
                <input required value={sourcePath} onChange={(event) => setSourcePath(event.target.value)} placeholder="relative/path/file.ext" style={inputStyle} />
              </label>
            </div>
            <div style={{ ...fieldRowStyle, marginTop: 12 }}>
              <label style={labelStyle}>Destination provider
                <select value={destinationProvider} onChange={(event) => setDestinationProvider(event.target.value)} style={inputStyle}>
                  {providers.map((provider) => <option key={provider.id} value={provider.id}>{providerLabel(provider)}</option>)}
                </select>
              </label>
              <label style={labelStyle}>Destination file path
                <input required value={destinationPath} onChange={(event) => setDestinationPath(event.target.value)} placeholder="relative/path/file.ext" style={inputStyle} />
              </label>
            </div>
            <button type="submit" disabled={copying || !canCopy} style={{ ...buttonStyle, marginTop: 14, opacity: copying || !canCopy ? 0.55 : 1 }}>
              {copying ? 'Copying and verifying…' : 'Copy file and verify SHA-256'}
            </button>
          </form>
          {receipt && (
            <div style={{ marginTop: 16, padding: 14, borderRadius: 8, background: '#0b2b25', border: '1px solid #166534' }}>
              <strong style={{ color: '#86efac' }}>SHA-256 verified</strong>
              <p style={{ margin: '6px 0', fontSize: 12, color: '#cbd5e1' }}>Operation: {receipt.operationId}</p>
              <p style={{ margin: '6px 0', fontSize: 12, color: '#cbd5e1' }}>Bytes: {formatBytes(receipt.bytes)}</p>
              <p style={{ margin: '6px 0', fontSize: 12, overflowWrap: 'anywhere' }}>SHA-256: {receipt.sourceSha256}</p>
            </div>
          )}
        </section>

        {error && <p role="alert" style={{ marginTop: 16, color: '#fca5a5', border: '1px solid #7f1d1d', padding: 12, borderRadius: 8 }}>{error}</p>}
        <p style={{ marginTop: 20, color: '#64748b', fontSize: 12, lineHeight: 1.6 }}>
          Configure Drive accounts and S3-compatible remotes outside the browser with rclone. This interface does not create OAuth clients, store cloud credentials, delete objects, or publish engineering evidence. Storage integrity is not engineering or regulatory validation.
        </p>
      </div>
    </main>
  );
}

const buttonStyle: React.CSSProperties = { border: '1px solid #475569', borderRadius: 8, background: '#1e3a5f', color: '#f8fafc', padding: '9px 13px', cursor: 'pointer', fontSize: 13 };
const smallButtonStyle: React.CSSProperties = { ...buttonStyle, padding: '5px 8px', fontSize: 12 };
const inputStyle: React.CSSProperties = { width: '100%', boxSizing: 'border-box', border: '1px solid #475569', borderRadius: 7, background: '#0b1220', color: '#e5e7eb', padding: '9px 10px', marginTop: 6 };
const labelStyle: React.CSSProperties = { display: 'block', flex: '1 1 240px', color: '#cbd5e1', fontSize: 12 };
const fieldRowStyle: React.CSSProperties = { display: 'flex', alignItems: 'end', gap: 12, flexWrap: 'wrap' };
const cellStyle: React.CSSProperties = { padding: '9px 8px', borderBottom: '1px solid #334155', textAlign: 'left', color: '#cbd5e1' };
