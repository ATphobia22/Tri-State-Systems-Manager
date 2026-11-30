import { useEffect, useState } from 'react';
import {
  parsePublicBuildReceipt,
  parsePublishedBuildingEvidence,
  type PublicBuildReceipt,
  type PublishedBuildingEvidence,
} from '../lib/workstation-models';

interface LoadState<T> {
  value: T | null;
  error: string | null;
}

interface TilesetTaskResult {
  evidence: PublishedBuildingEvidence;
  sha256: string;
}

interface ReceiptTaskResult {
  receipt: PublicBuildReceipt;
  digestVerified: boolean;
}

async function sha256Hex(bytes: ArrayBuffer): Promise<string> {
  if (!globalThis.crypto?.subtle) throw new Error('Web Crypto is unavailable; artifact digest was not verified');
  const digest = await globalThis.crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(digest), (value) => value.toString(16).padStart(2, '0')).join('');
}

async function verifyReceiptDigest(receiptBytes: ArrayBuffer, sidecarText: string): Promise<boolean> {
  const expected = sidecarText.trim().split(/\s+/)[0];
  if (!/^[0-9a-f]{64}$/.test(expected ?? '')) throw new Error('Receipt SHA-256 sidecar is malformed');
  const actual = await sha256Hex(receiptBytes);
  if (actual !== expected) throw new Error('Public release receipt SHA-256 does not match its sidecar');
  return true;
}

async function fetchTileset(base: string, signal: AbortSignal): Promise<TilesetTaskResult> {
  const response = await fetch(base + '3d-tiles/tileset.json', {
    signal,
    cache: 'no-cache',
    headers: { Accept: 'application/json' },
  });
  if (!response.ok) throw new Error('HTTP ' + response.status + ' while reading the published 3D Tiles metadata');
  const bytes = await response.arrayBuffer();
  const text = new TextDecoder().decode(bytes);
  const evidence = parsePublishedBuildingEvidence(JSON.parse(text) as unknown);
  return { evidence, sha256: await sha256Hex(bytes) };
}

async function fetchReceipt(base: string, signal: AbortSignal): Promise<ReceiptTaskResult> {
  const [bodyResponse, sidecarResponse] = await Promise.all([
    fetch(base + 'cesium-release-receipt.json', { signal, cache: 'no-cache' }),
    fetch(base + 'cesium-release-receipt.json.sha256', { signal, cache: 'no-cache' }),
  ]);
  if (!bodyResponse.ok || !sidecarResponse.ok) throw new Error('Public build receipt or SHA-256 sidecar is unavailable');
  const [bodyBytes, sidecarText] = await Promise.all([bodyResponse.arrayBuffer(), sidecarResponse.text()]);
  const digestVerified = await verifyReceiptDigest(bodyBytes, sidecarText);
  const receiptText = new TextDecoder().decode(bodyBytes);
  const receipt = parsePublicBuildReceipt(JSON.parse(receiptText) as unknown);
  return { receipt, digestVerified };
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KiB';
  if (bytes < 1024 * 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + ' MiB';
  return (bytes / (1024 * 1024 * 1024)).toFixed(2) + ' GiB';
}

export default function PublishedReleaseEvidence(): JSX.Element {
  const [tiles, setTiles] = useState<LoadState<PublishedBuildingEvidence>>({ value: null, error: null });
  const [receipt, setReceipt] = useState<LoadState<PublicBuildReceipt & { digestVerified: boolean }>>({ value: null, error: null });
  const [tilesetByteStatus, setTilesetByteStatus] = useState<'verified' | 'mismatch' | 'unavailable'>('unavailable');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    const base = import.meta.env.BASE_URL;
    const load = async (): Promise<void> => {
      const [tileResult, receiptResult] = await Promise.allSettled([
        fetchTileset(base, controller.signal),
        fetchReceipt(base, controller.signal),
      ]);
      if (controller.signal.aborted) return;

      if (tileResult.status === 'fulfilled') {
        setTiles({ value: tileResult.value.evidence, error: null });
      } else {
        setTiles({ value: null, error: tileResult.reason instanceof Error ? tileResult.reason.message : 'Published tileset metadata unavailable.' });
      }

      if (receiptResult.status === 'fulfilled') {
        setReceipt({ value: { ...receiptResult.value.receipt, digestVerified: receiptResult.value.digestVerified }, error: null });
      } else {
        setReceipt({ value: null, error: receiptResult.reason instanceof Error ? receiptResult.reason.message : 'Public build receipt unavailable.' });
      }

      if (tileResult.status === 'fulfilled' && receiptResult.status === 'fulfilled') {
        setTilesetByteStatus(tileResult.value.sha256 === receiptResult.value.receipt.tilesetSha256 ? 'verified' : 'mismatch');
      }
      setLoading(false);
    };
    void load();
    return () => controller.abort();
  }, []);

  const evidence = tiles.value;
  const build = receipt.value;

  return (
    <section className="tsm-workstation-panel" aria-labelledby="tsm-release-evidence-title">
      <div className="tsm-workstation-panel-heading">
        <span className="tsm-workstation-eyebrow">PUBLICATION · LIVE ARTIFACT METADATA</span>
        <h2 id="tsm-release-evidence-title">Release evidence</h2>
        <p>Values below are read from the deployed artifact, not copied into the interface.</p>
      </div>
      {loading && <p role="status">Reading published release metadata…</p>}
      <div className="tsm-release-evidence-grid">
        <article className="tsm-release-evidence-card">
          <h3>Posey building screening inventory</h3>
          {evidence ? (
            <>
              <strong className="tsm-release-count">{evidence.publishedFeatureCount.toLocaleString()} / {evidence.expectedAuthoritativeFeatureCount.toLocaleString()}</strong>
              <p>Published GeoJSON feature count / archived source-identity target.</p>
              <dl>
                <dt>Count ratio only</dt><dd>{evidence.countRatioPercent.toFixed(4)}%</dd>
                <dt>Difference between counts</dt><dd>{evidence.countDifference.toLocaleString()}</dd>
                <dt>Authority class</dt><dd><code>{evidence.authorityClass}</code></dd>
                <dt>Identity reconciliation</dt><dd>{evidence.sourceIdsReconciled ? 'Verified' : 'Not verified'}</dd>
                <dt>Source inventory</dt><dd>{evidence.sourceInventoryVerified ? 'Verified' : 'Not verified'}</dd>
                <dt>Mesh coverage accepted</dt><dd>{evidence.meshCoverageIndependentlyAccepted ? 'Yes' : 'No'}</dd>
                <dt>Completeness</dt><dd><code>{evidence.completenessStatus}</code></dd>
                <dt>Engineering use</dt><dd>{evidence.engineeringUse ? 'Enabled in metadata' : 'Not authorized'}</dd>
                <dt>Regulatory use</dt><dd>{evidence.regulatoryUse ? 'Enabled in metadata' : 'Not authorized'}</dd>
              </dl>
              {evidence.renderableMeshTileset && <p>Separate renderable mesh path: <code>{evidence.renderableMeshTileset}</code></p>}
              <p>{evidence.description}</p>
              <p className="tsm-workstation-method">{evidence.coverageBasis}</p>
            </>
          ) : <p role="alert">{tiles.error ?? 'Published tileset metadata not yet available.'}</p>}
          <p className="tsm-workstation-method">The count ratio is not geographic coverage, a complete building census, identity reconciliation, or a measured-height acceptance result. {evidence?.geojsonCountIsNotMeshCount ? 'Published metadata explicitly states that GeoJSON feature count is not the 3D mesh count.' : 'The metadata does not establish a GeoJSON-to-mesh count relationship.'}</p>
          {tilesetByteStatus === 'verified' && <p role="status"><strong>Published tileset bytes match the SHA-256 in the build receipt.</strong></p>}
          {tilesetByteStatus === 'mismatch' && <p role="alert"><strong>Published tileset SHA-256 does not match the build receipt.</strong></p>}
          {tilesetByteStatus === 'unavailable' && <p className="tsm-workstation-method">Published byte comparison awaits an available build receipt and SHA-256 sidecar.</p>}
        </article>
        <article className="tsm-release-evidence-card">
          <h3>Downloadable build receipt</h3>
          {build ? (
            <>
              <p><strong>{build.digestVerified ? 'SHA-256 sidecar matched' : 'Digest not verified'}</strong> · byte-integrity receipt</p>
              <dl>
                <dt>Git commit</dt><dd><code>{build.gitSha}</code></dd>
                <dt>Workflow run</dt><dd><a href={'https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/' + build.githubRunId} target="_blank" rel="noopener noreferrer">#{build.githubRunId}</a></dd>
                <dt>Generated UTC</dt><dd>{build.generatedAtUtc}</dd>
                <dt>Files inventoried</dt><dd>{build.fileCount.toLocaleString()}</dd>
                <dt>Total asset bytes</dt><dd>{formatBytes(build.totalAssetBytes)}</dd>
                <dt>3D Tiles metadata SHA-256</dt><dd><code>{build.tilesetSha256}</code> · {formatBytes(build.tilesetBytes)}</dd>
                <dt>Building GeoJSON SHA-256</dt><dd><code>{build.buildingsGeoJsonSha256}</code> · {formatBytes(build.buildingsGeoJsonBytes)}</dd>
                <dt>Publication check in build receipt</dt><dd>{build.publicationVerification}</dd>
                <dt>Survey accuracy verified</dt><dd>{build.surveyAccuracyVerified ? 'Yes' : 'No'}</dd>
                <dt>Regulatory acceptance</dt><dd>{build.regulatoryAcceptance ? 'Yes' : 'No'}</dd>
              </dl>
              <p><a href={import.meta.env.BASE_URL + 'cesium-release-receipt.json'} download>Download receipt JSON</a> · <a href={import.meta.env.BASE_URL + 'cesium-release-receipt.json.sha256'} download>Download SHA-256 sidecar</a></p>
            </>
          ) : <p role="alert">{receipt.error ?? 'Public build receipt not yet available.'}</p>}
          <p className="tsm-workstation-method">The GeoJSON digest is read from the receipt inventory; the browser does not download the full GeoJSON file. A matching SHA-256 sidecar checks receipt bytes; it is not a digital signature, source-authenticity proof, survey-accuracy result, or regulatory approval.</p>
        </article>
      </div>
      <p className="tsm-workstation-method">A successful Pages deploy and a verified build receipt do not convert partial source coverage into complete or certified data.</p>
    </section>
  );
}
