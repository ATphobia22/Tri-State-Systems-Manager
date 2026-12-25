import { afterEach, describe, expect, it, vi } from 'vitest';
import { ingestUSGSGauge, searchTelemetry } from '../src/lib/telemetry-api';

afterEach(() => vi.restoreAllMocks());

describe('TSM telemetry API client', () => {
  it('posts text search to the canonical endpoint and returns results', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
      results: [], candidate_count: 0, returned_count: 0,
      index: 'turbovec-idmap',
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
  });

  it('requires HTTPS outside localhost', async () => {
    expect(() => searchTelemetry('http://api.example.test', { query: 'stage' })).toThrow(/HTTPS/);
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
      results: [], candidate_count: 0, returned_count: 0, index: 'turbovec-idmap', filtering: 'sql',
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
