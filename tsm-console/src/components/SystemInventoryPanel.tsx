/**
 * Searchable System & Project Inventory with persistent localStorage checkboxes,
 * Select-All / Clear controls, category filters, and SHA-256 JSON manifest download.
 */
import { useEffect, useMemo, useState } from 'react';
import inventoryData from '../data/system-project-inventory.json';

export type InventoryStatus =
  | 'INTEGRATED'
  | 'BACKEND_ADAPTER'
  | 'CLI_OPTIONAL'
  | 'RESEARCH_REFERENCE';

export interface SystemInventoryItem {
  id: string;
  name: string;
  category: string;
  license: string;
  status: InventoryStatus;
  defaultEnabled: boolean;
  role: string;
  url: string;
}

const STORAGE_KEY = 'tsm.systemInventory.enabled.v1';
const ITEMS = inventoryData as SystemInventoryItem[];

const STATUS_STYLE: Record<InventoryStatus, { label: string; bg: string; fg: string }> = {
  INTEGRATED: { label: 'INTEGRATED', bg: '#dcfce7', fg: '#166534' },
  BACKEND_ADAPTER: { label: 'BACKEND ADAPTER', bg: '#e0f2fe', fg: '#0369a1' },
  CLI_OPTIONAL: { label: 'OPTIONAL CLI', bg: '#fef3c7', fg: '#92400e' },
  RESEARCH_REFERENCE: { label: 'REFERENCE ONLY', bg: '#f1f5f9', fg: '#475569' },
};

function loadInitialEnabled(): Record<string, boolean> {
  const defaults: Record<string, boolean> = {};
  for (const item of ITEMS) defaults[item.id] = item.defaultEnabled;
  try {
    const raw = globalThis.localStorage?.getItem(STORAGE_KEY);
    if (!raw) return defaults;
    const parsed = JSON.parse(raw) as unknown;
    if (parsed && typeof parsed === 'object') {
      const merged = { ...defaults };
      for (const item of ITEMS) {
        const val = (parsed as Record<string, unknown>)[item.id];
        if (typeof val === 'boolean') merged[item.id] = val;
      }
      return merged;
    }
  } catch {
    // Ignore storage errors (private browsing / restricted environment).
  }
  return defaults;
}

export default function SystemInventoryPanel(): JSX.Element {
  const [enabled, setEnabled] = useState<Record<string, boolean>>(loadInitialEnabled);
  const [query, setQuery] = useState('');
  const [activeCategory, setActiveCategory] = useState('All');
  const [exportNote, setExportNote] = useState('');

  useEffect(() => {
    try {
      globalThis.localStorage?.setItem(STORAGE_KEY, JSON.stringify(enabled));
    } catch {
      // Non-fatal in private browsing.
    }
  }, [enabled]);

  const categories = useMemo(
    () => ['All', ...Array.from(new Set(ITEMS.map((item) => item.category)))],
    [],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return ITEMS.filter((item) => {
      if (activeCategory !== 'All' && item.category !== activeCategory) return false;
      if (!q) return true;
      return (
        item.name.toLowerCase().includes(q)
        || item.category.toLowerCase().includes(q)
        || item.license.toLowerCase().includes(q)
        || item.status.toLowerCase().includes(q)
        || item.role.toLowerCase().includes(q)
      );
    });
  }, [activeCategory, query]);

  const enabledTotal = useMemo(
    () => ITEMS.reduce((acc, item) => acc + (enabled[item.id] ? 1 : 0), 0),
    [enabled],
  );

  const handleToggle = (id: string): void => {
    setEnabled((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const handleSelectAllFiltered = (): void => {
    setEnabled((prev) => {
      const next = { ...prev };
      for (const item of filtered) next[item.id] = true;
      return next;
    });
  };

  const handleClearFiltered = (): void => {
    setEnabled((prev) => {
      const next = { ...prev };
      for (const item of filtered) next[item.id] = false;
      return next;
    });
  };

  const handleDownloadManifest = async (): Promise<void> => {
    const selectedItems = ITEMS.filter((item) => Boolean(enabled[item.id]));
    const manifest: Record<string, unknown> = {
      schema_version: '1.0.0',
      project: 'Tri-State Systems Manager',
      exported_at_utc: new Date().toISOString(),
      total_catalog_items: ITEMS.length,
      enabled_count: selectedItems.length,
      human_authority_final: true,
      note: 'REFERENCE_ONLY items (e.g., proprietary CAD/BIM/Datasmith) are catalog references, not browser-installed integrations.',
      enabled_items: selectedItems,
    };
    const encoded = new TextEncoder().encode(JSON.stringify(manifest, null, 2));
    let digestHex = 'unavailable';
    try {
      if (globalThis.crypto?.subtle) {
        const digest = await globalThis.crypto.subtle.digest('SHA-256', encoded);
        digestHex = Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('');
      }
    } catch {
      digestHex = 'unavailable';
    }
    manifest.payload_sha256 = digestHex;
    const blob = new Blob([JSON.stringify(manifest, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `tsm-system-manifest-${selectedItems.length}items.json`;
    a.click();
    URL.revokeObjectURL(url);
    setExportNote(`Exported ${selectedItems.length}/${ITEMS.length} items · SHA-256 ${digestHex.slice(0, 12)}…`);
  };

  return (
    <section
      className="tsm-workstation-panel"
      data-testid="tsm-system-inventory-panel"
      aria-labelledby="tsm-system-inventory-title"
      style={{ marginTop: '1.25rem' }}
    >
      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: '0.75rem', alignItems: 'center' }}>
        <div>
          <span className="tsm-workstation-eyebrow">
            SEARCHABLE SYSTEM &amp; PROJECT INVENTORY · LOCAL STATE · MANIFEST EXPORT
          </span>
          <h2 id="tsm-system-inventory-title" style={{ margin: '0.25rem 0 0.35rem' }}>
            Tool, Solver, Interop &amp; Assurance Inventory ({enabledTotal}/{ITEMS.length} enabled)
          </h2>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem' }}>
          <button type="button" className="tsm-hud-pill-btn" onClick={handleSelectAllFiltered}>
            Select all ({filtered.length})
          </button>
          <button type="button" className="tsm-hud-pill-btn" onClick={handleClearFiltered}>
            Clear ({filtered.length})
          </button>
          <button
            type="button"
            className="tsm-hud-pill-btn is-active"
            onClick={() => void handleDownloadManifest()}
          >
            Download JSON Manifest
          </button>
        </div>
      </div>

      {exportNote && (
        <p role="status" aria-live="polite" style={{ fontSize: '0.82rem', color: '#0369a1', margin: '0.35rem 0 0.65rem', fontWeight: 600 }}>
          {exportNote}
        </p>
      )}

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.6rem', margin: '0.75rem 0' }}>
        <input
          type="search"
          aria-label="Search system and project inventory"
          placeholder="Search Cesium, PostGIS, PDAL, SWMM, HEC-RAS, Typst, Revit…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          style={{
            flex: '1 1 260px',
            padding: '0.45rem 0.65rem',
            borderRadius: '6px',
            border: '1px solid #cbd5e1',
            fontSize: '0.88rem',
          }}
        />
        <select
          aria-label="Filter inventory by category"
          value={activeCategory}
          onChange={(e) => setActiveCategory(e.target.value)}
          style={{
            padding: '0.45rem 0.65rem',
            borderRadius: '6px',
            border: '1px solid #cbd5e1',
            fontSize: '0.86rem',
            background: '#ffffff',
          }}
        >
          {categories.map((cat) => (
            <option key={cat} value={cat}>{cat}</option>
          ))}
        </select>
      </div>

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fill, minmax(270px, 1fr))',
          gap: '0.65rem',
          maxHeight: '420px',
          overflowY: 'auto',
          paddingRight: '0.25rem',
        }}
      >
        {filtered.map((item) => {
          const badge = STATUS_STYLE[item.status];
          const checked = Boolean(enabled[item.id]);
          return (
            <label
              key={item.id}
              style={{
                display: 'flex',
                flexDirection: 'column',
                gap: '0.25rem',
                border: checked ? '1.5px solid #0284c7' : '1px solid #cbd5e1',
                borderRadius: '8px',
                padding: '0.65rem 0.75rem',
                background: checked ? '#f0f9ff' : '#ffffff',
                cursor: 'pointer',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '0.4rem' }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontWeight: 700, fontSize: '0.9rem' }}>
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => handleToggle(item.id)}
                  />
                  {item.name}
                </span>
                <span
                  style={{
                    fontSize: '0.65rem',
                    fontWeight: 700,
                    padding: '0.12rem 0.42rem',
                    borderRadius: '999px',
                    background: badge.bg,
                    color: badge.fg,
                    whiteSpace: 'nowrap',
                  }}
                >
                  {badge.label}
                </span>
              </div>
              <span style={{ fontSize: '0.78rem', color: '#334155', lineHeight: 1.4 }}>{item.role}</span>
              <span style={{ fontSize: '0.72rem', color: '#64748b' }}>
                {item.category} · {item.license} ·{' '}
                <a href={item.url} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()}>
                  Docs
                </a>
              </span>
            </label>
          );
        })}
      </div>
    </section>
  );
}
