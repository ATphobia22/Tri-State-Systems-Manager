import triStateCounties from '../../../data/counties/tri_state_counties.json';

interface AnchorLandmark {
  readonly id: string;
  readonly name: string;
  readonly location: string;
  readonly coordinates: string;
  readonly identifiers: string;
  readonly datumAndSource: string;
}

const ANCHOR_LANDMARKS: readonly AnchorLandmark[] = [
  {
    id: 'jt-myers',
    name: 'John T. Myers Locks and Dam',
    location: 'Ohio River RM 846.0–846.2 · Posey County, IN / Union County, KY',
    coordinates: '37.7972°N, 87.9983°W (NAD83)',
    identifiers: 'USACE NID KY03060 · USGS 03322420 · NOAA NWPS UNWK2',
    datumAndSource: 'Gage altitude 310.95 ft NAVD88 · HEC-RAS FIS model-4449-JTMyers-FIS',
  },
  {
    id: 'mount-vernon',
    name: 'Mount Vernon, Indiana 47620',
    location: 'Posey County seat · Ohio River RM 829.2',
    coordinates: '37.9323°N, 87.8950°W (NAD83)',
    identifiers: 'NOAA NWPS MTVI3 · Posey County FIPS 18129 · DFIRM 18129C',
    datumAndSource: 'MTVI3 zero 318.59 ft NAVD88 · 1937 crest 59.21 ft (377.80 ft NAVD88) · IGIO 23,082 footprints',
  },
  {
    id: 'point-township',
    name: 'Point Township, Indiana 47620',
    location: 'Wabash–Ohio Confluence · 13101 Bonebank Rd · Hovey Lake FWA & Twin Swamps',
    coordinates: '37.8124°N, 87.9912°W (NAD83)',
    identifiers: 'Posey County T8S-R14W/R15W · DFIRM 18129C0265C · IDNR FWA / Nature Preserve',
    datumAndSource: 'FIS 18129CV000A Table 9 1% AEP 369.1 ft NAVD88 · BFE 375.0 ft · 3DEP + GEOID18',
  },
];

export default function TriStateAnchorFabricPanel(): JSX.Element {
  const counties = triStateCounties.counties;
  const base = import.meta.env.BASE_URL ?? '/';

  return (
    <section
      className="tsm-workstation-panel"
      data-testid="tsm-nine-county-anchor-fabric"
      aria-labelledby="tsm-nine-county-anchor-title"
      style={{ marginTop: '1.25rem' }}
    >
      <span className="tsm-workstation-eyebrow">
        REAL-WORLD FABRICS · 3DCITYDB v5.1.4 · CITYJSON 2.0 · 3D TILES 1.1 · TERRIAJS
      </span>
      <h2 id="tsm-nine-county-anchor-title" style={{ marginTop: '0.35rem', marginBottom: '0.5rem' }}>
        Tri-State River Valley Anchor Landmarks &amp; 9-County Digital Twin
      </h2>
      <p style={{ marginBottom: '0.9rem' }}>
        Canonical CRS: <strong>{triStateCounties.canonical_horizontal_crs}</strong> · Vertical:{' '}
        <strong>{triStateCounties.canonical_vertical_datum}</strong> · County inventory: {counties.length} counties.
        The build manifest records seven configured layer families per county; source and output availability
        remain subject to each layer&apos;s independent validation receipt.{' '}
        <a href={`${base}data/counties/tri-state-terria-catalog.json`} target="_blank" rel="noreferrer">
          Open the TerriaJS federated catalog
        </a>.
      </p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '0.85rem', marginBottom: '1rem' }}>
        {ANCHOR_LANDMARKS.map((landmark) => (
          <article
            key={landmark.id}
            data-testid={`tsm-anchor-${landmark.id}`}
            style={{ border: '1px solid #cbd5e1', borderRadius: '8px', padding: '0.75rem', background: '#ffffff' }}
          >
            <h3 style={{ margin: '0 0 0.25rem', fontSize: '1rem' }}>{landmark.name}</h3>
            <p style={{ margin: '0 0 0.25rem', fontSize: '0.85rem', color: '#334155' }}>{landmark.location}</p>
            <p style={{ margin: '0 0 0.25rem', fontSize: '0.82rem', color: '#475569' }}>{landmark.coordinates}</p>
            <p style={{ margin: '0 0 0.25rem', fontSize: '0.82rem', fontWeight: 600 }}>{landmark.identifiers}</p>
            <p style={{ margin: 0, fontSize: '0.8rem', color: '#475569' }}>{landmark.datumAndSource}</p>
          </article>
        ))}
      </div>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
          <thead>
            <tr style={{ textAlign: 'left', borderBottom: '2px solid #cbd5e1' }}>
              <th scope="col" style={{ padding: '0.4rem' }}>County</th>
              <th scope="col" style={{ padding: '0.4rem' }}>FIPS</th>
              <th scope="col" style={{ padding: '0.4rem' }}>DFIRM</th>
              <th scope="col" style={{ padding: '0.4rem' }}>Primary gage</th>
              <th scope="col" style={{ padding: '0.4rem' }}>Primary USGS 3DEP EPT</th>
              <th scope="col" style={{ padding: '0.4rem' }}>Pipeline state</th>
            </tr>
          </thead>
          <tbody>
            {counties.map((county) => (
              <tr key={county.fips} style={{ borderBottom: '1px solid #e2e8f0' }}>
                <td style={{ padding: '0.4rem', fontWeight: 600 }}>{county.name}, {county.state} ({county.seat})</td>
                <td style={{ padding: '0.4rem' }}>{county.fips}</td>
                <td style={{ padding: '0.4rem' }}>{county.dfirm}</td>
                <td style={{ padding: '0.4rem' }}>{county.primary_gage}</td>
                <td style={{ padding: '0.4rem', fontFamily: 'monospace', fontSize: '0.78rem' }}>{county.ept_projects[0]?.name ?? 'N/A'}</td>
                <td style={{ padding: '0.4rem' }}>{county.runnable ? 'Configured' : 'Not configured'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p style={{ marginTop: '0.75rem', fontSize: '0.8rem' }}>
        Configuration status does not assert that every terrain, imagery, boundary, or 3D tile payload is published.
        Missing outputs remain unavailable until the acquisition/build pipeline produces and verifies them.
      </p>
    </section>
  );
}
