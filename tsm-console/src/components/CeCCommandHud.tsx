import React, { useMemo, useState } from 'react';
import './CeCCommandHud.css';

export type EpistemicClass = 'OBSERVED' | 'DERIVED' | 'SCENARIO' | 'REGULATORY';

export interface StructureInspectionRecord {
  structureId: string;
  parcelId: string;
  firmPanel: string;
  sfhaZone: string;
  lagNavd88Ft: number;
  lfeNavd88Ft: number | null;
  effectiveBfeNavd88Ft: number;
  modeledWseNavd88Ft: number;
  provenanceSha256: string;
  epistemicClass: EpistemicClass;
  peCertificationState: 'SCREENING_UNVERIFIED' | 'PE_CERTIFIED';
  peLicenseNumber?: string;
}

export interface TimelineFrame {
  id: string;
  label: string;
  timestampIso: string;
  epistemicClass: EpistemicClass;
  gageStageFt: number;
  verifiedGageZeroNavd88Ft: number | null;
}

const TIMELINE_FRAMES: TimelineFrame[] = [
  {
    id: 'T0_2020_LIDAR',
    label: 't0: 2020 IN GIO Bare-Earth Baseline',
    timestampIso: '2020-04-15T12:00:00Z',
    epistemicClass: 'OBSERVED',
    gageStageFt: 14.2,
    verifiedGageZeroNavd88Ft: 329.85,
  },
  {
    id: 'T_NOW_USGS',
    label: 't_now: Live USGS Snapshot (Manual Gage-Zero Gate)',
    timestampIso: '2026-12-11T16:30:00Z',
    epistemicClass: 'OBSERVED',
    gageStageFt: 22.59,
    verifiedGageZeroNavd88Ft: null,
  },
  {
    id: 'T_PLUS_100YR',
    label: 't+n: 100-Yr HEC-RAS Design Flood Scenario',
    timestampIso: '2027-06-01T00:00:00Z',
    epistemicClass: 'SCENARIO',
    gageStageFt: 48.1,
    verifiedGageZeroNavd88Ft: 329.85,
  },
  {
    id: 'T_PLUS_BERM_P2',
    label: 't+n: Phase 2 Proposed Flood Berm + Compensatory Cut',
    timestampIso: '2028-09-01T00:00:00Z',
    epistemicClass: 'SCENARIO',
    gageStageFt: 48.1,
    verifiedGageZeroNavd88Ft: 329.85,
  },
];

interface CeCCommandHudProps {
  selectedStructure: StructureInspectionRecord | null;
  onExportTypstPacket: (structureId: string, frameId: string) => Promise<void>;
}

export const CeCCommandHud: React.FC<CeCCommandHudProps> = ({
  selectedStructure,
  onExportTypstPacket,
}) => {
  const [frameIndex, setFrameIndex] = useState<number>(2);
  const [splitCompareMode, setSplitCompareMode] = useState<boolean>(false);
  const [layers, setLayers] = useState<Record<string, boolean>>({
    dtmNavd88: true,
    lod2Buildings: true,
    femaNfhl: true,
    idnrBestAvailable: false,
    subsurfaceUtilities: true,
    hecRasDepthGrid: true,
  });
  const [exporting, setExporting] = useState<boolean>(false);

  const activeFrame = TIMELINE_FRAMES[frameIndex];

  const derivedWseNavd88 = useMemo(() => {
    if (activeFrame.verifiedGageZeroNavd88Ft === null) {
      return null;
    }
    return Number((activeFrame.gageStageFt + activeFrame.verifiedGageZeroNavd88Ft).toFixed(2));
  }, [activeFrame]);

  const freeboardDeltaFt = useMemo(() => {
    if (!selectedStructure) return null;
    return Number(
      (selectedStructure.lagNavd88Ft - selectedStructure.effectiveBfeNavd88Ft).toFixed(2),
    );
  }, [selectedStructure]);

  const handleExport = async () => {
    if (!selectedStructure) return;
    setExporting(true);
    try {
      await onExportTypstPacket(selectedStructure.structureId, activeFrame.id);
    } finally {
      setExporting(false);
    }
  };

  return (
    <aside aria-label="CE-C 4D Engineering Command HUD" className="tsm-cec-hud">
      <header className="tsm-cec-hud-header">
        <div>
          <span className="tsm-cec-hud-datum">
            EPSG:2966 · NAVD88 (GEOID18) · HUMAN AUTHORITY FINAL
          </span>
          <h2>TSM CE-C 4D Command HUD</h2>
        </div>
        <button
          type="button"
          onClick={() => setSplitCompareMode((prev) => !prev)}
          className="tsm-cec-btn-secondary"
        >
          {splitCompareMode ? 'Exit Split-Screen' : 'Compare t0 vs t+n'}
        </button>
      </header>

      <section className="tsm-cec-card">
        <div className="tsm-cec-row-between">
          <span className="tsm-cec-label-sky">{activeFrame.label}</span>
          <span className="tsm-cec-badge-epistemic">{activeFrame.epistemicClass}</span>
        </div>
        <input
          type="range"
          min={0}
          max={TIMELINE_FRAMES.length - 1}
          step={1}
          value={frameIndex}
          onChange={(e) => setFrameIndex(Number(e.target.value))}
          aria-label="4D Temporal Timeline Scrubber"
          className="tsm-cec-slider"
        />
        <div className="tsm-cec-wse-note">
          {derivedWseNavd88 !== null ? (
            <span>
              Converted WSE: <strong>{derivedWseNavd88.toFixed(2)} ft NAVD88</strong> (Gage{' '}
              {activeFrame.gageStageFt.toFixed(2)} ft + Zero{' '}
              {activeFrame.verifiedGageZeroNavd88Ft?.toFixed(2)} ft)
            </span>
          ) : (
            <span className="tsm-cec-warn">
              Raw Gage Stage: {activeFrame.gageStageFt.toFixed(2)} ft GAGE_DATUM — NAVD88 conversion
              blocked pending verified station zero.
            </span>
          )}
        </div>
      </section>

      <section className="tsm-cec-layer-grid">
        {Object.entries(layers).map(([key, enabled]) => (
          <label key={key} className="tsm-cec-layer-item">
            <input
              type="checkbox"
              checked={enabled}
              onChange={() => setLayers((prev) => ({ ...prev, [key]: !prev[key] }))}
            />
            <code>{key}</code>
          </label>
        ))}
      </section>

      {selectedStructure ? (
        <section className="tsm-cec-card">
          <div className="tsm-cec-row-between">
            <strong>Structure {selectedStructure.structureId}</strong>
            <span
              className={
                selectedStructure.peCertificationState === 'PE_CERTIFIED'
                  ? 'tsm-cec-badge-certified'
                  : 'tsm-cec-badge-screening'
              }
            >
              {selectedStructure.peCertificationState}
            </span>
          </div>

          <dl className="tsm-cec-dl">
            <dt>Parcel / FIRM:</dt>
            <dd>
              {selectedStructure.parcelId} ({selectedStructure.firmPanel} · Zone{' '}
              {selectedStructure.sfhaZone})
            </dd>
            <dt>Effective BFE:</dt>
            <dd>{selectedStructure.effectiveBfeNavd88Ft.toFixed(2)} ft NAVD88</dd>
            <dt>Lowest Adjacent Grade (LAG):</dt>
            <dd>{selectedStructure.lagNavd88Ft.toFixed(2)} ft NAVD88</dd>
            <dt>Lowest Floor Elev (LFE):</dt>
            <dd>
              {selectedStructure.lfeNavd88Ft !== null
                ? `${selectedStructure.lfeNavd88Ft.toFixed(2)} ft NAVD88`
                : 'UNVERIFIED'}
            </dd>
            <dt>LAG vs BFE Freeboard:</dt>
            <dd
              className={
                freeboardDeltaFt !== null && freeboardDeltaFt >= 0
                  ? 'tsm-cec-ok'
                  : 'tsm-cec-bad'
              }
            >
              {freeboardDeltaFt !== null
                ? `${freeboardDeltaFt >= 0 ? '+' : ''}${freeboardDeltaFt.toFixed(2)} ft`
                : 'N/A'}
            </dd>
            <dt>SHA-256 Provenance:</dt>
            <dd title={selectedStructure.provenanceSha256}>
              {selectedStructure.provenanceSha256.slice(0, 16)}…
            </dd>
          </dl>

          <button
            type="button"
            disabled={exporting}
            onClick={handleExport}
            className="tsm-cec-btn-primary"
          >
            {exporting ? 'Compiling Typst PE Packet...' : 'Export Certified Typst Packet (PDF)'}
          </button>
        </section>
      ) : (
        <p className="tsm-cec-empty">
          Select a structure or parcel in the 3D viewport to inspect NAVD88 elevations and SHA-256
          provenance.
        </p>
      )}
    </aside>
  );
};

export default CeCCommandHud;
