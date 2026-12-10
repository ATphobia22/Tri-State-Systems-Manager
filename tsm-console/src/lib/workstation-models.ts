import type { SCSRunoffInput } from './hydrology-runoff';

export interface UniformEventRunoffForm {
  curveNumber: string;
  watershedAreaSqMi: string;
  rainfallInches: string;
  durationHours: string;
}

function parseRequiredNumber(raw: string, label: string): number {
  if (typeof raw !== 'string' || raw.trim() === '') throw new Error(label + ' is required');
  const value = Number(raw);
  if (!Number.isFinite(value)) throw new Error(label + ' must be a finite number');
  return value;
}

/** Convert explicitly supplied event totals to one uniform-rainfall interval. */
export function buildUniformEventRunoffInput(form: UniformEventRunoffForm): SCSRunoffInput {
  const curveNumber = parseRequiredNumber(form.curveNumber, 'Curve Number');
  const watershedAreaSqMi = parseRequiredNumber(form.watershedAreaSqMi, 'Watershed area');
  const rainfallInches = parseRequiredNumber(form.rainfallInches, 'Event rainfall');
  const durationHours = parseRequiredNumber(form.durationHours, 'Event duration');

  if (curveNumber <= 0 || curveNumber > 100) throw new Error('Curve Number must be greater than 0 and no greater than 100');
  if (watershedAreaSqMi <= 0) throw new Error('Watershed area must be greater than 0 square miles');
  if (rainfallInches < 0) throw new Error('Event rainfall cannot be negative');
  if (durationHours <= 0) throw new Error('Event duration must be greater than 0 hours');

  return {
    curveNumber,
    watershedAreaSqMi,
    rainfallTimeHrs: [0, durationHours],
    rainfallIntensityInPerHr: [rainfallInches / durationHours, 0],
  };
}

export interface PublishedBuildingEvidence {
  publishedFeatureCount: number;
  expectedAuthoritativeFeatureCount: number;
  countDifference: number;
  countRatioPercent: number;
  sourceIdsReconciled: boolean;
  sourceInventoryVerified: boolean;
  meshCoverageIndependentlyAccepted: boolean;
  completenessStatus: string;
  engineeringUse: boolean;
  regulatoryUse: boolean;
  geojsonCountIsNotMeshCount: boolean;
  authorityClass: string;
  description: string;
  coverageBasis: string;
  renderableMeshTileset: string | null;
}

function asRecord(value: unknown, label: string): Record<string, unknown> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) {
    throw new Error('Published tileset metadata is missing ' + label);
  }
  return value as Record<string, unknown>;
}

function readCount(value: unknown, label: string): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < 0) {
    throw new Error('Published tileset ' + label + ' must be a non-negative safe integer');
  }
  return value;
}

/** Read the actual public tileset extras; never infer mesh coverage from GeoJSON count. */
export function parsePublishedBuildingEvidence(payload: unknown): PublishedBuildingEvidence {
  const root = asRecord(payload, 'root');
  const asset = asRecord(root.asset, 'asset');
  const extras = asRecord(asset.extras, 'asset extras');
  const tsm = asRecord(extras.tsm, 'TSM metadata');
  const publishedFeatureCount = readCount(tsm.publishedFeatureCount, 'publishedFeatureCount');
  const expectedAuthoritativeFeatureCount = readCount(tsm.expectedAuthoritativeFeatureCount, 'expectedAuthoritativeFeatureCount');
  if (expectedAuthoritativeFeatureCount === 0) throw new Error('Published tileset expected feature count must be greater than zero');
  const completenessStatus = typeof tsm.completenessStatus === 'string' ? tsm.completenessStatus : 'UNKNOWN';
  return {
    publishedFeatureCount,
    expectedAuthoritativeFeatureCount,
    countDifference: expectedAuthoritativeFeatureCount - publishedFeatureCount,
    countRatioPercent: (publishedFeatureCount / expectedAuthoritativeFeatureCount) * 100,
    sourceIdsReconciled: tsm.sourceIdsReconciled === true,
    sourceInventoryVerified: tsm.sourceInventoryVerified === true,
    meshCoverageIndependentlyAccepted: tsm.meshCoverageIndependentlyAccepted === true,
    completenessStatus,
    engineeringUse: tsm.engineeringUse === true,
    regulatoryUse: tsm.regulatoryUse === true,
    geojsonCountIsNotMeshCount: tsm.geojsonCountIsNotMeshCount === true,
    authorityClass: typeof tsm.authorityClass === 'string' ? tsm.authorityClass : 'UNKNOWN',
    description: typeof tsm.description === 'string' ? tsm.description : 'No published description supplied.',
    coverageBasis: typeof tsm.coverageBasis === 'string' ? tsm.coverageBasis : 'Coverage basis not supplied.',
    renderableMeshTileset: typeof tsm.renderableMeshTileset === 'string' ? tsm.renderableMeshTileset : null,
  };
}

export interface PublicBuildReceipt {
  gitSha: string;
  githubRunId: string;
  generatedAtUtc: string;
  fileCount: number;
  totalAssetBytes: number;
  classification: 'RELEASE_BYTE_INTEGRITY_ONLY';
  publicationVerification: string;
  surveyAccuracyVerified: boolean;
  regulatoryAcceptance: boolean;
  tilesetSha256: string;
  tilesetBytes: number;
  buildingsGeoJsonSha256: string;
  buildingsGeoJsonBytes: number;
}

export function parsePublicBuildReceipt(payload: unknown): PublicBuildReceipt {
  const receipt = asRecord(payload, 'build receipt');
  if (receipt.schema !== 'tsm.cesium.published-release-receipt.v1'
    || receipt.classification !== 'RELEASE_BYTE_INTEGRITY_ONLY') {
    throw new Error('Public release receipt has an unexpected schema or classification');
  }
  if (typeof receipt.gitSha !== 'string' || !/^[0-9a-f]{40}$/.test(receipt.gitSha)) {
    throw new Error('Public release receipt has no valid immutable Git SHA');
  }
  if (typeof receipt.githubRunId !== 'string' || !/^[1-9][0-9]*$/.test(receipt.githubRunId)) {
    throw new Error('Public release receipt has no valid workflow run ID');
  }
  const fileCount = readCount(receipt.fileCount, 'receipt fileCount');
  const totalAssetBytes = readCount(receipt.totalAssetBytes, 'receipt totalAssetBytes');
  if (!Array.isArray(receipt.files) || receipt.files.length !== fileCount) {
    throw new Error('Public release receipt file inventory does not match fileCount');
  }
  const inventory = receipt.files.map((candidate: unknown, index: number) => {
    const entry = asRecord(candidate, 'file inventory entry ' + index);
    if (typeof entry.path !== 'string' || entry.path.trim() === ''
      || typeof entry.sha256 !== 'string' || !/^[0-9a-f]{64}$/.test(entry.sha256)) {
      throw new Error('Public release receipt contains an invalid file path or SHA-256 digest');
    }
    return { path: entry.path, sha256: entry.sha256, bytes: readCount(entry.bytes, entry.path + ' bytes') };
  });
  const paths = inventory.map((entry) => entry.path);
  const sortedPaths = [...paths].sort();
  if (new Set(paths).size !== paths.length || paths.some((value, index) => value !== sortedPaths[index])) {
    throw new Error('Public release receipt file paths must be sorted and unique');
  }
  if (inventory.reduce((sum, entry) => sum + entry.bytes, 0) !== totalAssetBytes) {
    throw new Error('Public release receipt totalAssetBytes does not match its file inventory');
  }
  const readArtifact = (path: string): { sha256: string; bytes: number } => {
    const entry = inventory.find((candidate) => candidate.path === path);
    if (!entry) throw new Error('Public release receipt is missing ' + path);
    return { sha256: entry.sha256, bytes: entry.bytes };
  };
  const tileset = readArtifact('3d-tiles/tileset.json');
  const buildingsGeoJson = readArtifact('3d-tiles/buildings-3d.json');
  if (typeof receipt.generatedAtUtc !== 'string' || Number.isNaN(Date.parse(receipt.generatedAtUtc))) {
    throw new Error('Public release receipt has an invalid generation timestamp');
  }
  return {
    gitSha: receipt.gitSha,
    githubRunId: receipt.githubRunId,
    generatedAtUtc: receipt.generatedAtUtc,
    fileCount,
    totalAssetBytes,
    classification: 'RELEASE_BYTE_INTEGRITY_ONLY',
    publicationVerification: typeof receipt.publicationVerification === 'string' ? receipt.publicationVerification : 'UNKNOWN',
    surveyAccuracyVerified: receipt.surveyAccuracyVerified === true,
    regulatoryAcceptance: receipt.regulatoryAcceptance === true,
    tilesetSha256: tileset.sha256,
    tilesetBytes: tileset.bytes,
    buildingsGeoJsonSha256: buildingsGeoJson.sha256,
    buildingsGeoJsonBytes: buildingsGeoJson.bytes,
  };
}
