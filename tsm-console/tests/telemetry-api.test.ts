import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { calibrateTelemetryIndex, ingestUSGSGauge, searchTelemetry } from '../src/lib/telemetry-api';

afterEach(() => vi.restoreAllMocks());

describe('TSM telemetry API client', () => {
  it('posts text search to the canonical endpoint and returns results', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
      results: [], candidate_count: 0, returned_count: 0,
      index: 'turbovec-idmap',
      calibration_state: 'uncalibrated',
      filtering: 'postgresql-postgis-allowlist-before-vector-search',
    }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    const result = await searchTelemetry('https://api.example.test', {
      query: 'gage stage near floodway',
      spatial_layer: 'idnr_floodways',
      bbox: [-88, 37, -87, 39],
    });
    expect(result.index).toBe('turbovec-idmap');
    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toBe('https://api.example.test/api/v1/telemetry/search/text');
    expect(JSON.parse(String(init?.body))).toMatchObject({ query: 'gage stage near floodway' });
    expect(init?.cache).toBe('no-store');
    expect(init?.credentials).toBe('include');
    expect(new Headers(init?.headers).get('X-TSM-CSRF')).toBe('1');
  });

  it('requires HTTPS outside localhost', async () => {
    expect(() => searchTelemetry('http://api.example.test', { query: 'stage' })).toThrow(/HTTPS/);
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
      results: [], candidate_count: 0, returned_count: 0, index: 'turbovec-idmap', calibration_state: 'uncalibrated', filtering: 'sql',
    }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    await expect(searchTelemetry('http://localhost:8000', { query: 'stage' })).resolves.toMatchObject({
      candidate_count: 0,
    });
  });

  it('rejects invalid station IDs and geographic extents before network access', () => {
    expect(() => ingestUSGSGauge('https://api.example.test', '../etc/passwd')).toThrow(/eight-digit/);
    expect(() => searchTelemetry('https://api.example.test', {
      query: 'stage', bbox: [10, 20, 5, 30],
    })).toThrow(/EPSG:4326/);
  });

  it('surfaces API error details', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(
      JSON.stringify({ detail: 'database unavailable' }),
      { status: 503, headers: { 'Content-Type': 'application/json' } },
    ));
    await expect(searchTelemetry('https://api.example.test', { query: 'stage' }))
      .rejects.toThrow(/database unavailable/);
  });
});


describe('calibrateTelemetryIndex', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('sends a bounded representative sample request through the TSM BFF', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({
        status: 'CALIBRATED',
        calibration_state: 'calibrated',
        sample_size: 1024,
        sample_sha256: 'a'.repeat(64),
        embedding_model: 'test-1536',
        embedding_config_sha256: 'b'.repeat(64),
        indexed_vector_count: 4096,
      }), { status: 200, headers: { 'Content-Type': 'application/json' } }),
    );
    const result = await calibrateTelemetryIndex('https://api.example.test', 1024);
    expect(result.calibration_state).toBe('calibrated');
    const call = fetchMock.mock.calls[0];
    expect(String(call?.[0])).toBe('https://api.example.test/api/v1/telemetry/calibrate');
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ sample_size: 1024 });
  });

  it('rejects calibration samples outside the supported range', () => {
    expect(() => calibrateTelemetryIndex('https://api.example.test', 512)).toThrow(RangeError);
    expect(() => calibrateTelemetryIndex('https://api.example.test', 4096)).toThrow(RangeError);
  });
});
