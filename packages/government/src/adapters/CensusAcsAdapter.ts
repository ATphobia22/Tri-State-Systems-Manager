import { randomUUID } from 'node:crypto';
import { queryGovernmentJson, sha256, type EvidenceEnvelope } from '../index.ts';

export type CensusAcsDataset = 'acs1' | 'acs5';
export type CensusAcsGeography = 'state' | 'county' | 'place' | 'tract' | 'block group';

export interface CensusAcsRequest {
  readonly dataset: CensusAcsDataset;
  readonly year: 2024 | 2025;
  readonly geography: CensusAcsGeography;
  readonly stateFips?: string;
  readonly countyFips?: string;
  readonly tractCode?: string;
  readonly geographyCode?: string;
  readonly variables: readonly string[];
}

export interface CensusAcsEstimate {
  readonly estimate: number | null;
  readonly marginOfError: number | null;
  readonly rawEstimate: string;
  readonly rawMarginOfError: string;
}

export interface CensusAcsRecord {
  readonly geographyType: CensusAcsGeography;
  readonly geoid: string;
  readonly name: string;
  readonly vintage: number;
  readonly estimates: Readonly<Record<string, CensusAcsEstimate>>;
}

export interface CensusAcsResult {
  readonly dataset: CensusAcsDataset;
  readonly year: number;
  readonly geography: CensusAcsGeography;
  readonly variables: readonly string[];
  readonly queryUrl: string;
  readonly variableMetadataUrl: string;
  readonly records: readonly CensusAcsRecord[];
  readonly unavailable: readonly { readonly reason: string }[];
}

export interface CensusAcsAdapterOptions {
  readonly signal?: AbortSignal;
  readonly timeoutMs?: number;
  readonly fetcher?: typeof fetch;
}

const BASE_ENDPOINT = 'https://api.census.gov/data';
const VARIABLE_RE = /^[A-Z]{1,3}[0-9]{2,5}(?:_[A-Z0-9]{1,4}){1,3}$/;
const FIPS_RE = /^[0-9]{2}$/;
const COUNTY_RE = /^[0-9]{3}$/;
const TRACT_RE = /^[0-9]{6}$/;
const PLACE_RE = /^[0-9]{5}$/;
const MAX_VARIABLES = 24;
const SOURCE_BY_DATASET: Record<CensusAcsDataset, string> = {
  acs1: 'census-acs-2025-1year',
  acs5: 'census-acs-2024-5year',
};
const GEOGRAPHY_API_NAME: Record<CensusAcsGeography, string> = {
  state: 'state',
  county: 'county',
  place: 'place',
  tract: 'tract',
  'block group': 'block group',
};

function validateRequest(input: CensusAcsRequest): void {
  if (!input || !['acs1', 'acs5'].includes(input.dataset)) {
    throw new Error('CENSUS_ACS_DATASET_INVALID');
  }
  if ((input.dataset === 'acs1' && input.year !== 2025) ||
      (input.dataset === 'acs5' && input.year !== 2024)) {
    throw new Error('CENSUS_ACS_VINTAGE_NOT_PUBLISHED');
  }
  if (!Object.hasOwn(GEOGRAPHY_API_NAME, input.geography)) {
    throw new Error('CENSUS_ACS_GEOGRAPHY_INVALID');
  }
  if (!Array.isArray(input.variables) || input.variables.length < 1 ||
      input.variables.length > MAX_VARIABLES ||
      input.variables.some(value => typeof value !== 'string' || !VARIABLE_RE.test(value)) ||
      new Set(input.variables).size !== input.variables.length) {
    throw new Error('CENSUS_ACS_VARIABLE_INVALID');
  }
  if (input.dataset === 'acs1' && !['state', 'county', 'place'].includes(input.geography)) {
    throw new Error('CENSUS_ACS_ONE_YEAR_GEOGRAPHY_UNSUPPORTED');
  }
  if ((input.geography !== 'state' || input.stateFips !== undefined) &&
      !FIPS_RE.test(input.stateFips ?? '')) {
    throw new Error('CENSUS_ACS_GEOGRAPHY_INVALID:stateFips');
  }
  if (['tract', 'block group'].includes(input.geography) &&
      !COUNTY_RE.test(input.countyFips ?? '')) {
    throw new Error('CENSUS_ACS_GEOGRAPHY_INVALID:countyFips');
  }
  if (input.geography === 'block group' && !TRACT_RE.test(input.tractCode ?? '')) {
    throw new Error('CENSUS_ACS_GEOGRAPHY_INVALID:tractCode');
  }
  if (input.geographyCode !== undefined) {
    const pattern = input.geography === 'state' ? FIPS_RE
      : input.geography === 'county' ? COUNTY_RE
      : input.geography === 'place' ? PLACE_RE
      : input.geography === 'tract' ? TRACT_RE : /^[0-9]$/;
    if (!pattern.test(input.geographyCode)) {
      throw new Error('CENSUS_ACS_GEOGRAPHY_INVALID:geographyCode');
    }
  }
}

function buildQueryUrl(input: CensusAcsRequest): URL {
  const url = new URL(`${BASE_ENDPOINT}/${input.year}/acs/${input.dataset}`);
  const variables = ['NAME', ...input.variables.flatMap(variable => [variable + 'E', variable + 'M'])];
  url.searchParams.set('get', variables.join(','));
  const requestedCode = input.geographyCode ?? (input.geography === 'state' && input.stateFips ? input.stateFips : '*');
  url.searchParams.set('for', `${GEOGRAPHY_API_NAME[input.geography]}:${requestedCode}`);
  if (input.stateFips && input.geography !== 'state') {
    url.searchParams.append('in', `state:${input.stateFips}`);
  }
  if (input.countyFips) url.searchParams.append('in', `county:${input.countyFips}`);
  if (input.tractCode) url.searchParams.append('in', `tract:${input.tractCode}`);
  return url;
}

function numericOrNull(raw: string | undefined): number | null {
  if (raw === undefined || raw === '' ||
      ['-', '*****', '-666666666', '-888888888', '-999999999'].includes(raw)) return null;
  const value = Number(raw);
  return Number.isFinite(value) ? value : null;
}

function parsePayload(
  payload: unknown,
  input: CensusAcsRequest,
  queryUrl: string,
): CensusAcsResult | null {
  if (!Array.isArray(payload) || payload.length < 2 ||
      !Array.isArray(payload[0]) || !payload[0].every(x => typeof x === 'string')) {
    return null;
  }
  const headers = payload[0] as string[];
  const required = ['NAME', ...input.variables.flatMap(variable => [variable + 'E', variable + 'M'])];
  const geographyColumns = input.geography === 'state' ? ['state']
    : input.geography === 'county' || input.geography === 'place' ? ['state', input.geography]
    : input.geography === 'tract' ? ['state', 'county', 'tract']
    : ['state', 'county', 'tract', 'block group'];
  if ([...required, ...geographyColumns].some(column => !headers.includes(column))) return null;

  const records: CensusAcsRecord[] = [];
  for (const rawRow of payload.slice(1)) {
    if (!Array.isArray(rawRow) || rawRow.length !== headers.length ||
        !rawRow.every(value => typeof value === 'string')) return null;
    const row = Object.fromEntries(headers.map((header, index) => [header, rawRow[index] as string]));
    const geoid = geographyColumns.map(column => row[column]).join('');
    const expectedGeoidLength: Record<CensusAcsGeography, number> = {
      state: 2, county: 5, place: 7, tract: 11, 'block group': 12,
    };
    if (!/^\d+$/.test(geoid) || geoid.length !== expectedGeoidLength[input.geography]) return null;
    const estimates: Record<string, CensusAcsEstimate> = {};
    for (const variable of input.variables) {
      const rawEstimate = row[variable + 'E'];
      const rawMarginOfError = row[variable + 'M'];
      estimates[variable] = {
        estimate: numericOrNull(rawEstimate),
        marginOfError: numericOrNull(rawMarginOfError),
        rawEstimate,
        rawMarginOfError,
      };
    }
    records.push({
      geographyType: input.geography,
      geoid,
      name: row.NAME,
      vintage: input.year,
      estimates,
    });
  }
  return {
    dataset: input.dataset,
    year: input.year,
    geography: input.geography,
    variables: input.variables,
    queryUrl,
    variableMetadataUrl: `${BASE_ENDPOINT}/${input.year}/acs/${input.dataset}/variables.json`,
    records,
    unavailable: [],
  };
}

function buildFailureEnvelope(
  result: CensusAcsResult,
  reason: string,
  observed?: EvidenceEnvelope<unknown>,
): EvidenceEnvelope<CensusAcsResult> {
  const retrievedAt = new Date().toISOString();
  const sourceId = SOURCE_BY_DATASET[result.dataset];
  const failedResult: CensusAcsResult = { ...result, unavailable: [{ reason }] };
  const traceId = observed?.traceId ?? randomUUID();
  const outputHash = sha256(failedResult);
  const inputHash = observed?.hashes.input ?? sha256({ sourceId, queryUrl: result.queryUrl });
  return {
    result: failedResult,
    traceId,
    hash: outputHash,
    citations: observed?.citations ?? [
      { url: result.queryUrl, title: 'Census ACS API (attempted)', retrievedAt },
    ],
    evidence: observed?.evidence ?? [{
      sourceId,
      authority: 'CENSUS',
      retrievedAt,
      sha256: sha256({ queryUrl: result.queryUrl, reason }),
      mediaType: 'application/json',
    }],
    provenance: {
      traceId,
      provider: sourceId,
      providerVersion: observed?.provenance.providerVersion ?? '1',
      generatedAt: observed?.provenance.generatedAt ?? retrievedAt,
      inputHash,
      outputHash,
      status: 'UNAVAILABLE',
    },
    hashes: { input: inputHash, output: outputHash },
  };
}

export class CensusAcsAdapter {
  readonly sourceIds = Object.freeze(Object.values(SOURCE_BY_DATASET));
  readonly endpoint = BASE_ENDPOINT;

  async getEstimates(
    input: CensusAcsRequest,
    options: CensusAcsAdapterOptions = {},
  ): Promise<EvidenceEnvelope<CensusAcsResult>> {
    validateRequest(input);
    const queryUrl = buildQueryUrl(input).toString();
    const emptyResult: CensusAcsResult = {
      dataset: input.dataset,
      year: input.year,
      geography: input.geography,
      variables: input.variables,
      queryUrl,
      variableMetadataUrl: `${BASE_ENDPOINT}/${input.year}/acs/${input.dataset}/variables.json`,
      records: [],
      unavailable: [],
    };
    try {
      const sourceId = SOURCE_BY_DATASET[input.dataset];
      const envelope = await queryGovernmentJson<unknown>(sourceId, queryUrl, options);
      const parsed = parsePayload(envelope.result, input, queryUrl);
      if (!parsed || parsed.records.length === 0) {
        return buildFailureEnvelope(
          emptyResult,
          parsed ? 'Census returned no records for the requested geography and vintage'
            : 'Census response did not match the requested estimate/MOE schema',
          envelope,
        );
      }
      const outputHash = sha256(parsed);
      return {
        ...envelope,
        result: parsed,
        hash: outputHash,
        provenance: { ...envelope.provenance, outputHash },
        hashes: { ...envelope.hashes, output: outputHash },
      };
    } catch (error) {
      return buildFailureEnvelope(
        emptyResult,
        'Census ACS request unavailable: ' + (error instanceof Error ? error.message : String(error)),
      );
    }
  }
}
