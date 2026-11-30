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

async function fetchJson(url: string, signal: AbortSignal): Promise<unknown> {
  const response = await fetch(url, { signal, cache: 'no-cache', headers: { Accept: 'application/json' } });
  if (!response.ok) throw new Error('HTTP ' + response.status + ' while reading ' + url);
  return response.json() as Promise<unknown>;
}

async function verifyReceiptDigest(receiptText: string, sidecarText: string): Promise<boolean> {
  if (!globalThis.crypto?.subtle) throw new Error('Web Crypto is unavailable; receipt digest was not verified');
  const expected = sidecarText.trim().split(/\s+/)[0];
  if (!/^[0-9a-f]{64}$/.test(expected ?? '')) throw new Error('Receipt SHA-256 sidecar is malformed');
  const digest = await globalThis.crypto.subtle.digest('SHA-256', new TextEncoder().encode(receiptText));
  const actual = Array.from(new Uint8Array(digest), (value) => value.toString(16).padStart(2, '0')).join('');
  if (actual !== expected) throw new Error('Public release receipt SHA-256 does not match its sidecar');
  return true;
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
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    const base = import.meta.env.BASE_URL;
    const load = async (): Promise<void> => {
      const tileTask = fetchJson(base + '3d-tiles/tileset.json', controller.signal)
        .then((payload) => setTiles({ value: parsePublishedBuildingEvidence(payload), error: null }))
        .catch((cause: unknown) => {
          if (!controller.signal.aborted) setTiles({ value: null, error: cause instanceof Error ? cause.message : 'Published tileset metadata unavailable.' });
        });
      const receiptTask = Promise.all([
        fetch(base + 'cesium-release-receipt.json', { signal: controller.signal, cache: 'no-cache' }),
        fetch(base + 'cesium-release-receipt.json.sha256', { signal: controller.signal, cache: 'no-cache' }),
      ]).then(async ([bodyResponse, sidecarResponse]) => {
        if (!bodyResponse.ok || !sidecarResponse.ok) throw new Error('Public build receipt or SHA-256 sidecar is unavailable');
        const [body, sidecar] = await Promise.all([bodyResponse.text(), sidecarResponse.text()]);
        const digestVerified = await verifyReceiptDigest(body, sidecar);
        const parsed = parsePublicBuildReceipt(JSON.parse(body) as unknown);
        setReceipt({ value: { ...parsed, digestVerified }, error: null });
      }).catch((cause: unknown) => {
        if (!controller.signal.aborted) setReceipt({ value: null, error: cause instanceof Error ? cause.message : 'Public build receipt unavailable.' });
      });
      await Promise.all([tileTask, receiptTask]);
      if (!controller.signal.aborted) setLoading(false);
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
          <p className="tsm-workstation-method">The count ratio is not geographic coverage, a complete building census, identity reconciliation, or a measured-height acceptance result. GeoJSON feature count is not the 3D mesh count.</p>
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
            </>
          ) : <p role="alert">{receipt.error ?? 'Public build receipt not yet available.'}</p>}
          <p className="tsm-workstation-method">A matching SHA-256 sidecar checks bytes; it is not a digital signature, source-authenticity proof, survey-accuracy result, or regulatory approval.</p>
        </article>
      </div>
      <p className="tsm-workstation-method">A successful Pages deploy and a verified build receipt do not convert partial source coverage into complete or certified data.</p>
    </section>
  );
}
