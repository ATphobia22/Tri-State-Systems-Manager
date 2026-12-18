import { useState } from 'react';

type TabKey = 'loma' | 'ec' | 'mannings' | 'runoff' | 'standards';

interface LomaResult {
  queriedAt: string;
  lon: number;
  lat: number;
  zone: string;
  sfha: string;
  firmPanel: string;
  firmEffDate: string;
  community: string;
  cid: string;
  refBfe: number | null;
  demFt: number | null;
  demAcq: string;
  marginFt: number | null;
  lomaStatus: string;
  lomaNote: string;
  errors: string[];
}

const NFHL = 'https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer';
const EPQS = 'https://epqs.nationalmap.gov/v1/json';
const MANNING_K_US = 1.4859;
const G_US = 32.174;

async function sha256Hex(text: string): Promise<string> {
  if (typeof crypto !== 'undefined' && crypto.subtle) {
    const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
    return Array.from(new Uint8Array(buf))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('');
  }
  return 'unavailable-in-non-secure-context';
}

function msToDate(ms: unknown): string {
  if (typeof ms !== 'number' || !Number.isFinite(ms)) return '—';
  return new Date(ms).toISOString().slice(0, 10);
}

export default function FloodplainPeWorkbench() {
  const [tab, setTab] = useState<TabKey>('loma');

  // Tab 1: Live LOMA / BFE Screener (pre-loaded with verified Bonebank Rd example)
  const [lon, setLon] = useState('-88.00535128');
  const [lat, setLat] = useState('37.84579909');
  const [surveyLag, setSurveyLag] = useState('');
  const [onFill, setOnFill] = useState(false);
  const [lomaLoading, setLomaLoading] = useState(false);
  const [lomaResult, setLomaResult] = useState<LomaResult | null>(null);

  // Tab 2: EC & TB-1 Flood Vents
  const [ecBfe, setEcBfe] = useState('369.0');
  const [ecLag, setEcLag] = useState('362.0');
  const [ecLfe, setEcLfe] = useState('371.5');
  const [ecFbReq, setEcFbReq] = useState('2.0');
  const [ecArea, setEcArea] = useState('600');
  const [ecCount, setEcCount] = useState('4');
  const [ecNetSqIn, setEcNetSqIn] = useState('640');
  const [ecBotHt, setEcBotHt] = useState('0.75');

  // Tab 3: Manning's Channel
  const [mWidth, setMWidth] = useState('10');
  const [mZ, setMZ] = useState('0');
  const [mDepth, setMDepth] = useState('4');
  const [mSlope, setMSlope] = useState('0.001');
  const [mN, setMN] = useState('0.03');

  // Tab 4: Rational + SCS-CN
  const [rC, setRC] = useState('0.5');
  const [rI, setRI] = useState('4.0');
  const [rA, setRA] = useState('10.0');
  const [cnP, setCnP] = useState('4.0');
  const [cnVal, setCnVal] = useState('80');
  const [cnArea, setCnArea] = useState('12');

  async function runLiveLomaLookup() {
    const x = Number(lon);
    const y = Number(lat);
    if (!Number.isFinite(x) || !Number.isFinite(y) || x < -180 || x > 180 || y < -90 || y > 90) {
      return;
    }
    setLomaLoading(true);
    const errors: string[] = [];
    const pt = `geometry=${encodeURIComponent(`${x},${y}`)}&geometryType=esriGeometryPoint&inSR=4326&spatialRel=esriSpatialRelIntersects&returnGeometry=false&f=json`;
    const bbox = `geometry=${encodeURIComponent(`${x - 0.015},${y - 0.015},${x + 0.015},${y + 0.015}`)}&geometryType=esriGeometryEnvelope&inSR=4326&spatialRel=esriSpatialRelIntersects&returnGeometry=false&resultRecordCount=10&f=json`;

    const safeJson = async (label: string, url: string) => {
      try {
        const res = await fetch(url);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return await res.json();
      } catch (err) {
        errors.push(`${label}: ${err instanceof Error ? err.message : String(err)}`);
        return null;
      }
    };

    const [hz, pan, pol, bfe, xs, epqs] = await Promise.all([
      safeJson('NFHL Zone', `${NFHL}/28/query?${pt}&outFields=DFIRM_ID,FLD_ZONE,SFHA_TF,STATIC_BFE`),
      safeJson('FIRM Panel', `${NFHL}/3/query?${pt}&outFields=DFIRM_ID,FIRM_PAN,EFF_DATE`),
      safeJson('Community', `${NFHL}/22/query?${pt}&outFields=POL_NAME1,CID`),
      safeJson('BFE Line', `${NFHL}/16/query?${bbox}&outFields=ELEV,V_DATUM`),
      safeJson('Cross-Section', `${NFHL}/14/query?${bbox}&outFields=WSEL_REG,V_DATUM`),
      safeJson('USGS EPQS', `${EPQS}?x=${x}&y=${y}&units=Feet&wkid=4326&includeDate=true`),
    ]);

    const hzA = hz?.features?.[0]?.attributes ?? {};
    const panA = pan?.features?.[0]?.attributes ?? {};
    const polA = pol?.features?.[0]?.attributes ?? {};
    const staticBfe = typeof hzA.STATIC_BFE === 'number' && hzA.STATIC_BFE > -9000 ? hzA.STATIC_BFE : null;
    const bfeLine = bfe?.features?.find((f: { attributes?: { ELEV?: number } }) => typeof f.attributes?.ELEV === 'number' && f.attributes.ELEV > -9000)?.attributes?.ELEV ?? null;
    const xsLine = xs?.features?.find((f: { attributes?: { WSEL_REG?: number } }) => typeof f.attributes?.WSEL_REG === 'number' && f.attributes.WSEL_REG > -9000)?.attributes?.WSEL_REG ?? null;
    const refBfe: number | null = staticBfe ?? bfeLine ?? xsLine;
    const demFt: number | null = typeof epqs?.value === 'number' && epqs.value > -9000 ? Number(epqs.value.toFixed(3)) : null;

    const lagNum = surveyLag.trim() !== '' && Number.isFinite(Number(surveyLag)) ? Number(surveyLag) : null;
    const activeElev = lagNum ?? demFt;
    const marginFt = activeElev !== null && refBfe !== null ? Number((activeElev - refBfe).toFixed(3)) : null;

    const zone = String(hzA.FLD_ZONE ?? 'UNKNOWN').toUpperCase();
    const inSfha = hzA.SFHA_TF === 'T' || zone.startsWith('A') || zone.startsWith('V');

    let lomaStatus = 'INSUFFICIENT_DATA';
    let lomaNote = 'Missing BFE or elevation data. Verify county FIS profile and obtain a licensed surveyor Elevation Certificate.';
    if (!inSfha && zone !== 'UNKNOWN') {
      lomaStatus = 'LIKELY_NOT_NEEDED_OUTSIDE_SFHA';
      lomaNote = `Mapped Zone ${zone} is outside the SFHA. Consider LOMA-OAS if lender questions the boundary.`;
    } else if (lagNum !== null && refBfe !== null) {
      if (lagNum >= refBfe) {
        lomaStatus = onFill ? 'INELIGIBLE_USE_LOMR_F' : 'POTENTIAL_LOMA_CANDIDATE';
        lomaNote = onFill
          ? 'Surveyed LAG is at/above BFE on fill — evaluate LOMR-F (requires community signature + fee).'
          : `Surveyed LAG (${lagNum.toFixed(2)} ft) is ${marginFt! >= 0 ? '+' : ''}${marginFt!.toFixed(2)} ft vs BFE. Confirm natural ground & submit via FEMA MIP.`;
      } else {
        lomaStatus = 'BELOW_BFE_UNLIKELY';
        lomaNote = `Surveyed LAG (${lagNum.toFixed(2)} ft) is ${marginFt!.toFixed(2)} ft below BFE. Standard LOMA unlikely; check Risk Rating 2.0 credits.`;
      }
    } else if (demFt !== null && refBfe !== null) {
      if (marginFt! >= 0) {
        lomaStatus = 'SCREENING_PROMISING_SURVEY_REQUIRED';
        lomaNote = `3DEP DEM (${demFt.toFixed(2)} ft) is +${marginFt!.toFixed(2)} ft above nearby BFE. Licensed surveyor LAG required before filing.`;
      } else {
        lomaStatus = 'SCREENING_BELOW_BFE_SURVEY_REQUIRED';
        lomaNote = `3DEP DEM (${demFt.toFixed(2)} ft) is ${marginFt!.toFixed(2)} ft below nearby BFE. Standard LOMA unlikely at this point; only a surveyor LAG is authoritative.`;
      }
    }

    setLomaResult({
      queriedAt: new Date().toISOString(),
      lon: x,
      lat: y,
      zone,
      sfha: String(hzA.SFHA_TF ?? '—'),
      firmPanel: String(panA.FIRM_PAN ?? '—'),
      firmEffDate: msToDate(panA.EFF_DATE),
      community: String(polA.POL_NAME1 ?? '—'),
      cid: String(polA.CID ?? '—'),
      refBfe,
      demFt,
      demAcq: String(epqs?.attributes?.AcquisitionDate ?? '—'),
      marginFt,
      lomaStatus,
      lomaNote,
      errors,
    });
    setLomaLoading(false);
  }

  async function downloadPacket() {
    if (!lomaResult) return;
    const body = {
      epistemic_class: 'DERIVED_ENGINEERING_SCREENING',
      seal_status: 'REQUIRES_LICENSED_PLS_OR_PE_REVIEW',
      human_authority_final: true,
      vertical_datum: 'NAVD88',
      result: lomaResult,
    };
    const json = JSON.stringify(body, null, 2);
    const payload_sha256 = await sha256Hex(json);
    const out = JSON.stringify({ ...body, payload_sha256 }, null, 2);
    const blob = new Blob([out], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `tsm-loma-screening-${lomaResult.lat.toFixed(4)}-${lomaResult.lon.toFixed(4)}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  // EC & TB-1 computed values
  const bfeN = Number(ecBfe);
  const lagN = Number(ecLag);
  const lfeN = Number(ecLfe);
  const fbReqN = Number(ecFbReq);
  const ffhFt = lfeN - lagN;
  const freeboardFt = lfeN - bfeN;
  const areaSqFt = Number(ecArea);
  const openCount = Number(ecCount);
  const netSqIn = Number(ecNetSqIn);
  const botHt = Number(ecBotHt);
  const tb1Compliant = openCount >= 2 && netSqIn >= areaSqFt && botHt <= 1.0;

  // Manning's computed values
  const b = Number(mWidth);
  const z = Number(mZ);
  const y = Number(mDepth);
  const s = Number(mSlope);
  const n = Number(mN);
  const mValid = b > 0 && z >= 0 && y > 0 && s > 0 && n > 0;
  const mArea = mValid ? (b + z * y) * y : 0;
  const mP = mValid ? b + 2 * y * Math.sqrt(1 + z * z) : 0;
  const mT = mValid ? b + 2 * z * y : 1;
  const mR = mValid ? mArea / mP : 0;
  const mQ = mValid ? (MANNING_K_US / n) * mArea * Math.pow(mR, 2 / 3) * Math.sqrt(s) : 0;
  const mV = mValid ? mQ / mArea : 0;
  const mFr = mValid ? mV / Math.sqrt(G_US * (mArea / mT)) : 0;
  const mRegime = mFr < 0.99 ? 'SUBCRITICAL' : mFr > 1.01 ? 'SUPERCRITICAL' : 'CRITICAL';

  // Rational & SCS-CN computed values
  const qRat = Number(rC) * Number(rI) * Number(rA);
  const cnNum = Math.min(100, Math.max(30, Number(cnVal)));
  const cnS = 1000 / cnNum - 10;
  const cnIa = 0.2 * cnS;
  const cnPrecip = Math.max(0, Number(cnP));
  const cnQIn = cnPrecip <= cnIa ? 0 : Math.pow(cnPrecip - cnIa, 2) / (cnPrecip - cnIa + cnS);
  const cnVolAcFt = (cnQIn / 12) * Math.max(0, Number(cnArea));

  const tabStyle = (active: boolean) => ({
    padding: '0.45rem 0.75rem',
    borderRadius: '6px',
    border: active ? '1px solid #38bdf8' : '1px solid #334155',
    background: active ? '#0f2942' : '#0f172a',
    color: active ? '#e0f2fe' : '#cbd5e1',
    cursor: 'pointer',
    fontWeight: active ? 600 : 400,
  });

  const inputStyle = {
    width: '100%',
    padding: '0.4rem 0.5rem',
    borderRadius: '6px',
    border: '1px solid #334155',
    background: '#0f172a',
    color: '#f8fafc',
  };

  return (
    <section
      className="tsm-workstation-panel"
      data-testid="tsm-floodplain-pe-workbench"
      aria-labelledby="tsm-pe-workbench-title"
      style={{ marginTop: '1.25rem' }}
    >
      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: '0.5rem', alignItems: 'center' }}>
        <div>
          <h2 id="tsm-pe-workbench-title" style={{ margin: 0 }}>
            PLS / PE / FEMA MIP Engineering &amp; LOMA Workbench
          </h2>
          <p style={{ margin: '0.25rem 0 0', fontSize: '0.9rem', color: '#94a3b8' }}>
            Screening tools grounded in FEMA NFHL, USGS 3DEP (<code>NAVD88</code>), 44 CFR 60.3(c)(5) / TB-1, NRCS TR-55 &amp; Indiana standards. Final determinations require a licensed PLS/PE &amp; FEMA MIP.
          </p>
        </div>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', marginTop: '0.85rem' }}>
        <button type="button" style={tabStyle(tab === 'loma')} onClick={() => setTab('loma')}>Live LOMA / BFE</button>
        <button type="button" style={tabStyle(tab === 'ec')} onClick={() => setTab('ec')}>EC &amp; TB-1 Vents</button>
        <button type="button" style={tabStyle(tab === 'mannings')} onClick={() => setTab('mannings')}>Manning&apos;s Channel</button>
        <button type="button" style={tabStyle(tab === 'runoff')} onClick={() => setTab('runoff')}>Rational &amp; TR-55</button>
        <button type="button" style={tabStyle(tab === 'standards')} onClick={() => setTab('standards')}>Standards &amp; Contacts</button>
      </div>

      {tab === 'loma' && (
        <div style={{ marginTop: '1rem' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '0.6rem' }}>
            <label>Longitude (WGS84)<input style={inputStyle} value={lon} onChange={(e) => setLon(e.target.value)} /></label>
            <label>Latitude (WGS84)<input style={inputStyle} value={lat} onChange={(e) => setLat(e.target.value)} /></label>
            <label>Surveyed LAG (ft NAVD88, opt.)<input style={inputStyle} placeholder="Leave blank for 3DEP DEM" value={surveyLag} onChange={(e) => setSurveyLag(e.target.value)} /></label>
            <label style={{ display: 'flex', alignItems: 'flex-end', gap: '0.4rem', paddingBottom: '0.45rem' }}>
              <input type="checkbox" checked={onFill} onChange={(e) => setOnFill(e.target.checked)} /> On engineered fill
            </label>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.6rem', marginTop: '0.75rem' }}>
            <button type="button" style={tabStyle(true)} onClick={runLiveLomaLookup} disabled={lomaLoading}>
              {lomaLoading ? 'Querying FEMA & USGS...' : 'Run Live Federal Lookup'}
            </button>
            {lomaResult && (
              <button type="button" style={tabStyle(false)} onClick={downloadPacket}>
                Download SHA-256 Screening JSON
              </button>
            )}
          </div>
          {lomaResult && (
            <div style={{ marginTop: '0.85rem', padding: '0.8rem', borderRadius: '8px', border: '1px solid #334155', background: '#0b1220' }}>
              <div><strong>Zone:</strong> {lomaResult.zone} (SFHA: {lomaResult.sfha}) · <strong>FIRM Panel:</strong> {lomaResult.firmPanel} (eff. {lomaResult.firmEffDate}) · <strong>CID:</strong> {lomaResult.cid} ({lomaResult.community})</div>
              <div style={{ marginTop: '0.35rem' }}><strong>Nearby BFE (NAVD88):</strong> {lomaResult.refBfe !== null ? `${lomaResult.refBfe.toFixed(1)} ft` : '—'} · <strong>3DEP 1m DEM (not a survey):</strong> {lomaResult.demFt !== null ? `${lomaResult.demFt.toFixed(3)} ft (acq. ${lomaResult.demAcq})` : '—'} · <strong>Gap:</strong> {lomaResult.marginFt !== null ? `${lomaResult.marginFt >= 0 ? '+' : ''}${lomaResult.marginFt.toFixed(2)} ft` : '—'}</div>
              <div style={{ marginTop: '0.4rem' }}><strong>Status:</strong> <code>{lomaResult.lomaStatus}</code> — {lomaResult.lomaNote}</div>
              {lomaResult.errors.length > 0 && (
                <div style={{ marginTop: '0.35rem', color: '#fbbf24', fontSize: '0.85rem' }}>Partial upstream errors: {lomaResult.errors.join(' | ')}</div>
              )}
            </div>
          )}
        </div>
      )}

      {tab === 'ec' && (
        <div style={{ marginTop: '1rem' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '0.6rem' }}>
            <label>BFE (ft NAVD88)<input style={inputStyle} value={ecBfe} onChange={(e) => setEcBfe(e.target.value)} /></label>
            <label>LAG (ft NAVD88)<input style={inputStyle} value={ecLag} onChange={(e) => setEcLag(e.target.value)} /></label>
            <label>LFE (ft NAVD88)<input style={inputStyle} value={ecLfe} onChange={(e) => setEcLfe(e.target.value)} /></label>
            <label>Req. Freeboard (ft)<input style={inputStyle} value={ecFbReq} onChange={(e) => setEcFbReq(e.target.value)} /></label>
            <label>Enclosed Area (sq ft)<input style={inputStyle} value={ecArea} onChange={(e) => setEcArea(e.target.value)} /></label>
            <label>Opening Count<input style={inputStyle} value={ecCount} onChange={(e) => setEcCount(e.target.value)} /></label>
            <label>Net Open Area (sq in)<input style={inputStyle} value={ecNetSqIn} onChange={(e) => setEcNetSqIn(e.target.value)} /></label>
            <label>Max Opening Bottom (ft)<input style={inputStyle} value={ecBotHt} onChange={(e) => setEcBotHt(e.target.value)} /></label>
          </div>
          <div style={{ marginTop: '0.85rem', padding: '0.8rem', borderRadius: '8px', border: '1px solid #334155', background: '#0b1220' }}>
            <strong>First Floor Height (LFE − LAG):</strong> {Number.isFinite(ffhFt) ? ffhFt.toFixed(2) : '—'} ft · <strong>Freeboard (LFE − BFE):</strong> {Number.isFinite(freeboardFt) ? freeboardFt.toFixed(2) : '—'} ft ({freeboardFt >= fbReqN ? 'MEETS' : 'BELOW'} {fbReqN} ft req.) · <strong>LAG ≥ BFE:</strong> {lagN >= bfeN ? 'YES' : 'NO'} · <strong>TB-1 Flood Openings:</strong> {tb1Compliant ? 'COMPLIANT' : 'NOT COMPLIANT'} (needs ≥2 openings, ≥{areaSqFt} sq in, bottom ≤1.0 ft)
          </div>
        </div>
      )}

      {tab === 'mannings' && (
        <div style={{ marginTop: '1rem' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '0.6rem' }}>
            <label>Bottom Width b (ft)<input style={inputStyle} value={mWidth} onChange={(e) => setMWidth(e.target.value)} /></label>
            <label>Side Slope z (H:1V)<input style={inputStyle} value={mZ} onChange={(e) => setMZ(e.target.value)} /></label>
            <label>Depth y (ft)<input style={inputStyle} value={mDepth} onChange={(e) => setMDepth(e.target.value)} /></label>
            <label>Bed Slope S (ft/ft)<input style={inputStyle} value={mSlope} onChange={(e) => setMSlope(e.target.value)} /></label>
            <label>Manning&apos;s n<input style={inputStyle} value={mN} onChange={(e) => setMN(e.target.value)} /></label>
          </div>
          <div style={{ marginTop: '0.85rem', padding: '0.8rem', borderRadius: '8px', border: '1px solid #334155', background: '#0b1220' }}>
            <strong>Q:</strong> {mQ.toFixed(2)} cfs · <strong>V:</strong> {mV.toFixed(2)} fps · <strong>A:</strong> {mArea.toFixed(2)} sq ft · <strong>R:</strong> {mR.toFixed(3)} ft · <strong>Fr:</strong> {mFr.toFixed(3)} (<code>{mRegime}</code>)
          </div>
        </div>
      )}

      {tab === 'runoff' && (
        <div style={{ marginTop: '1rem' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '0.6rem' }}>
            <label>Rational C (0–1)<input style={inputStyle} value={rC} onChange={(e) => setRC(e.target.value)} /></label>
            <label>Intensity i (in/hr)<input style={inputStyle} value={rI} onChange={(e) => setRI(e.target.value)} /></label>
            <label>Area A (acres)<input style={inputStyle} value={rA} onChange={(e) => setRA(e.target.value)} /></label>
            <label>TR-55 Precip P (in)<input style={inputStyle} value={cnP} onChange={(e) => setCnP(e.target.value)} /></label>
            <label>Curve Number CN<input style={inputStyle} value={cnVal} onChange={(e) => setCnVal(e.target.value)} /></label>
            <label>Watershed (acres)<input style={inputStyle} value={cnArea} onChange={(e) => setCnArea(e.target.value)} /></label>
          </div>
          <div style={{ marginTop: '0.85rem', padding: '0.8rem', borderRadius: '8px', border: '1px solid #334155', background: '#0b1220' }}>
            <strong>Rational Peak Q = C·i·A:</strong> {Number.isFinite(qRat) ? qRat.toFixed(2) : '—'} cfs · <strong>NRCS TR-55 Runoff:</strong> {cnQIn.toFixed(3)} in ({cnVolAcFt.toFixed(3)} acre-ft; S={cnS.toFixed(2)} in, I<sub>a</sub>={cnIa.toFixed(2)} in)
          </div>
        </div>
      )}

      {tab === 'standards' && (
        <ul style={{ marginTop: '0.9rem', lineHeight: 1.65 }}>
          <li><a href="https://hazards.fema.gov/femaportal/wps/portal/miphome" target="_blank" rel="noreferrer">FEMA Mapping Information Platform (MIP)</a> — Online LOMC, eLOMA, LOMR-F, LOMR · FMIX: <code>1-877-336-2627</code></li>
          <li><a href="https://experience.arcgis.com/experience/8bf315c8212f44c387f528be429327c5" target="_blank" rel="noreferrer">Indiana DNR INFIP 2.0 (eFARA)</a> · <code>water_inquiry@dnr.IN.gov</code> · <code>1-877-928-3755</code> (opt. 1)</li>
          <li><a href="https://www.in.gov/pla/license/" target="_blank" rel="noreferrer">Indiana PLA License Lookup</a> — Verify active PLS (<code>IC 25-21.5</code> / <code>865 IAC 1-12</code>) and PE (<code>864 IAC 1.1</code>) licenses</li>
          <li>USACE Louisville District Regulatory (Sec. 404 / Sec. 10): <code>(502) 315-6686</code> · PO Box 59, Louisville, KY 40201-0059</li>
          <li>Standards: <code>44 CFR 60.3(c)(2)/(5)</code>, <code>44 CFR 65.10</code>, <code>FEMA TB-1</code>, <code>NRCS TR-55</code>, <code>IC 14-28-1</code> / <code>SEA 242</code>, <code>EPSG:2966</code> / <code>EPSG:26916</code>, <code>NAVD88</code>, <code>GEOID18</code></li>
        </ul>
      )}
    </section>
  );
}
