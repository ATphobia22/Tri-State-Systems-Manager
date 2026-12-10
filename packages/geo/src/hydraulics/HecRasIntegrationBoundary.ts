/**
 * HEC-RAS integration boundary for TSM.
 *
 * Fail-closed boundary: TSM does not ship or directly execute the proprietary
 * HEC-RAS binary, and imported WSE results require explicit human PE review
 * (`humanReviewed: true`) before acceptance.
 * Imported results remain MODEL_SIMULATION until human PE sign-off.
 */

export const HEC_RAS_AUTHORITY = "MODEL_SIMULATION" as const;

export type HecRasProjectRef = {
  projectId: string;
  geometryPath?: string;
  planPath?: string;
  unsteadyFlowPath?: string;
  /** Absolute path to .hdf plan results when available */
  hdfResultsPath?: string;
  notes?: string;
};

export type HecRasResultSummary = {
  projectId: string;
  profileName: string;
  wseFt: number | null;
  depthFt: number | null;
  riverStation?: string;
  verticalDatumLabel: string;
  sourceExportUri?: string;
  importedAt: string;
  authority: typeof HEC_RAS_AUTHORITY;
  humanReviewed: boolean;
  toolChain?: string;
};

export type HecRasInvokeResult =
  | {
      ok: false;
      reason: string;
      authority: typeof HEC_RAS_AUTHORITY;
      nextSteps: string[];
    }
  | { ok: true; mode: "IMPORT_ONLY"; summary: HecRasResultSummary };

/**
 * Fail-closed solver boundary: TSM does not execute HEC-RAS directly.
 * Returns ok: false with actionable operator bridge steps.
 */
export function invokeHecRasSolver(ref: HecRasProjectRef): HecRasInvokeResult {
  return {
    ok: false,
    reason: `Project ${ref.projectId}: HEC-RAS binary execution is not bundled in TSM; run externally via an operator-verified bridge and import reviewed HDF results.`,
    authority: HEC_RAS_AUTHORITY,
    nextSteps: [
      "Windows COM: integrations/hydro/python/rascontrol_bridge.py (rascontrol).",
      "Cross-platform API/HDF: pip install ras-commander -> ras_commander_bridge.py.",
      "Geometry text: parserasgeo_bridge.py (no RAS exe required).",
      "Inundation libraries: NOAA-OWP/ras2fim on Windows after RAS plans complete.",
      "Import reviewed outputs via importHecRasResultSummary({ humanReviewed: true, ... }).",
    ],
  };
}

export function importHecRasResultSummary(
  summary: Omit<HecRasResultSummary, "authority"> & { authority?: string }
): HecRasInvokeResult {
  if (!summary.humanReviewed) {
    return {
      ok: false,
      reason: "humanReviewed=true is required before importing HEC-RAS WSE results.",
      authority: HEC_RAS_AUTHORITY,
      nextSteps: [
        "Verify datum (NAVD88), profile, and river station against the HEC-RAS HDF/plan report.",
        "Re-submit with humanReviewed: true after engineering review.",
      ],
    };
  }
  if (summary.wseFt != null && !Number.isFinite(summary.wseFt)) {
    return {
      ok: false,
      reason: "wseFt must be finite or null.",
      authority: HEC_RAS_AUTHORITY,
      nextSteps: ["Export numeric WSE from RAS HDF/table"],
    };
  }
  const normalized: HecRasResultSummary = {
    ...summary,
    authority: HEC_RAS_AUTHORITY,
    humanReviewed: true,
  };
  return { ok: true, mode: "IMPORT_ONLY", summary: normalized };
}

export const HEC_RAS_INTEGRATION_NOTES = Object.freeze({
  usace_product: "HEC-RAS",
  download: "https://www.hec.usace.army.mil/software/hec-ras/",
  open_source_drivers: [
    "https://github.com/gpt-cmdr/ras-commander",
    "https://github.com/mikebannis/rascontrol",
    "https://github.com/mikebannis/parserasgeo",
    "https://github.com/NOAA-OWP/ras2fim",
    "https://github.com/Dewberry/hecrasio",
    "https://github.com/psu-efd/pyHMT2D",
  ],
  registry: "integrations/hydro/tsm-hydro-digital-twin-toolchain-registry-v1.json",
});
