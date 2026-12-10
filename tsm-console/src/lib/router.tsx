/** React Router data router for the community-scale engineering console. */

import { createBrowserRouter, redirect, useLoaderData, type ActionFunctionArgs } from 'react-router';
import { getSession, requireAuthenticatedMutation } from './auth';
import { SITE } from '../types/site';
import { appendEvidence, getMerkleState } from './merkle';
import { unavailableStage } from './stage';
import { t } from './design-tokens';
import RootLayout from '../components/RootLayout';
import RouteErrorPage from '../components/RouteErrorPage';
import NotFoundView from '../routes/NotFoundView';
import FourDWorkstationView from '../routes/FourDWorkstationView';
import MemorialView from '../routes/MemorialView';
import NeedsView from '../routes/NeedsView';
import LedgerView from '../routes/LedgerView';
import BenefitView from '../routes/BenefitView';
import LineageView from '../routes/LineageView';
import RiverWatchView from '../routes/RiverWatchView';
import EngineeringSectionView from '../routes/EngineeringSectionView';
import LoginView from '../routes/LoginView';
import LoginCallbackView from '../routes/LoginCallbackView';
import PublicDataFabricDashboard from '../components/PublicDataFabricDashboard';
import type { RootLoaderData, MemorialLoaderData, ArchitectureLoaderData, NeedsLoaderData, LedgerLoaderData, LineageLoaderData, BenefitLoaderData, MapTwinLoaderData, EvidenceBlock, InterventionRecord, DataContractSummary } from '../types/loaders';

let interventions: InterventionRecord[] = [];
let contracts: DataContractSummary[] = [
  { id: 'tsm-hydro-001', title: 'Tri-State River Stage Observations', owner: 'USGS / NOAA NWS', classification: 'public', jurisdiction: 'Federal', validation_status: 'review_required', content_hash: 'sha256:pending' },
  { id: 'tsm-fema-posey-001', title: 'Posey County FIS / FIRM Reference', owner: 'FEMA', classification: 'public', jurisdiction: 'Federal', validation_status: 'review_required', content_hash: 'sha256:pending' },
  { id: 'tsm-engineering-community-001', title: 'Community Engineering Evidence', owner: 'TSM Engineering Evidence', classification: 'internal', jurisdiction: 'Indiana', validation_status: 'review_required', content_hash: 'sha256:pending' },
];

async function rootLoader(): Promise<RootLoaderData> {
  const stage = unavailableStage();
  return {
    auth: getSession(),
    stage,
    systemClock: new Date().toISOString(),
    communitySummary: { scope: 'Lower Wabash–Ohio Confluence Community', township: 'Point Township / regional community scope', county: SITE.county, region: SITE.region },
  };
}

async function memorialLoader(): Promise<MemorialLoaderData> {
  return { memorialName: 'In Memory of Beverly Ann Tucker', dedication: 'This work is dedicated to Beverly Ann Tucker, whose love for family and community inspires everything built here. A memorial only — not governance, not policy.' };
}

async function architectureLoader(): Promise<ArchitectureLoaderData> {
  return { trustPlanes: [
    { level: 1, name: 'Evidence & Data Governance Plane', description: 'Authoritative ingestion (USGS/NOAA/3DEP/NFHL), immutable snapshots, SHA-256 content addressing, provenance manifests, resilient ingestion.' },
    { level: 2, name: 'Scientific & Simulation Plane', description: 'Versioned model inputs, explicit uncertainty propagation, traceable HAZUS/BCA adapters, explicit CRS/datum transformations; derived geometry tagged DERIVED, never AUTHORITATIVE.' },
    { level: 3, name: 'Governance & Decision Plane', description: 'Jurisdiction profiles, machine-readable policies, human approval gates, AI governance, evidence-ledger adjudication, public audit trail; no AI result silently becomes a regulatory determination.' },
    { level: 4, name: 'Public Experience / Visualization Plane', description: 'MapLibre/WebGPU clients, 2D/3D terrain, telemetry displays, accessibility-first low-bandwidth UI, downloadable evidence packages, source provenance visible in UI.' },
  ], coreFlow: ['Source', 'Evidence', 'Validation', 'Context', 'Model', 'Human Decision', 'Outcome'] };
}

async function needsLoader({ request }: { request: Request }): Promise<NeedsLoaderData> {
  const url = new URL(request.url); const locationId = url.searchParams.get('location') || 'tri_state';
  const baselines: Record<string, NeedsLoaderData> = {
    tri_state: { selectedLocation: { id: 'tri_state', level: 'region', name: 'Tri-State River Valley' }, metrics: { housing: 47, mobility: 23, healthcare: 40, employment: 28, food: 15, education: 18, safety: 12 }, dataContractId: 'tsm-casoa-aggregate-001', deidentified: true, source: 'Indiana CASOA / FSSA Aggregate' },
    posey: { selectedLocation: { id: 'posey', level: 'county', name: 'Posey County' }, metrics: { housing: 42, mobility: 28, healthcare: 35, employment: 25, food: 12, education: 15, safety: 10 }, dataContractId: 'tsm-casoa-aggregate-001', deidentified: true, source: 'Indiana CASOA / FSSA Aggregate' },
    point: { selectedLocation: { id: 'point', level: 'township', name: 'Point Township' }, metrics: { housing: 38, mobility: 45, healthcare: 42, employment: 30, food: 18, education: 20, safety: 8 }, dataContractId: 'tsm-casoa-aggregate-001', deidentified: true, source: 'Indiana CASOA / FSSA Aggregate' },
    mt_vernon: { selectedLocation: { id: 'mt_vernon', level: 'municipality', name: 'Mount Vernon' }, metrics: { housing: 52, mobility: 18, healthcare: 38, employment: 32, food: 22, education: 25, safety: 15 }, dataContractId: 'tsm-casoa-aggregate-001', deidentified: true, source: 'Indiana CASOA / FSSA Aggregate' },
  };
  return baselines[locationId] || baselines.tri_state;
}

async function ledgerLoader(): Promise<LedgerLoaderData> { const { leaves, root } = getMerkleState(); const blocks: EvidenceBlock[] = leaves.map((l) => { const p = l.payload as Record<string, unknown>; return { evidence_id: l.id, source_org: String(p.source_org || ''), source_uri: String(p.source_uri || ''), tier: (p.tier as EvidenceBlock['tier']) ?? 1, state: 'OBSERVED', sha256_hash: l.hash, validation_status: (p.validation_status as EvidenceBlock['validation_status']) || 'pending', acquired_at: l.createdAt, confidence_score: 0.95 }; }); return { blocks, merkleRoot: root, totalCount: blocks.length }; }
async function ledgerAction({ request }: ActionFunctionArgs) {
  requireAuthenticatedMutation(request);
  const form = await request.formData();
  const source_org = String(form.get('source_org') || '').trim();
  const source_uri = String(form.get('source_uri') || '').trim();
  const tier = Number.parseInt(String(form.get('tier') || '1'), 10);
  const reviewer_identity = String(form.get('reviewer_identity') || '').trim();
  const review_reason = String(form.get('review_reason') || '').trim();
  await appendEvidence({
    source_org,
    source_uri,
    tier,
    human_authorization: {
      human_authorized: true,
      reviewer_identity,
      review_reason,
      reviewed_at: new Date().toISOString(),
    },
  });
  return redirect('/ledger');
}
async function lineageLoader(): Promise<LineageLoaderData> { return { contracts: [...contracts] }; }
async function lineageAction({ request }: ActionFunctionArgs) { requireAuthenticatedMutation(request); const form = await request.formData(); const id = String(form.get('id') || '').trim(); const title = String(form.get('title') || '').trim(); const owner = String(form.get('owner') || '').trim(); const classification = String(form.get('classification') || 'internal') as DataContractSummary['classification']; const jurisdiction = String(form.get('jurisdiction') || 'Indiana').trim(); if (!id || !title || !owner) return { error: 'Missing fields' }; contracts = [{ id, title, owner, classification, jurisdiction, validation_status: 'pending', content_hash: 'sha256:pending' }, ...contracts]; return redirect('/lineage'); }
async function benefitLoader(): Promise<BenefitLoaderData> { return { interventions: [...interventions] }; }
async function benefitAction({ request }: ActionFunctionArgs) { requireAuthenticatedMutation(request); const form = await request.formData(); const name = String(form.get('name') || '').trim(); const cost = String(form.get('cost') || '').trim(); if (!name || !cost) return { error: 'Missing fields' }; const rec: InterventionRecord = { id: `INT-${Date.now()}`, intervention_name: name, cost_estimate: cost, safety_impact: null, economic_impact: null, health_impact: null, equity_impact: null, resilience_impact: null, ai_confidence: 0, funding_probability: 0, human_authorization_required: true, status: 'pending_human_review' }; interventions = [rec, ...interventions]; return redirect('/benefit'); }
async function mapTwinLoader(): Promise<MapTwinLoaderData> { const stage = unavailableStage(); return { site: SITE, stage, fema: { communityNumber: SITE.femaCommunities.mountVernon, bfe_ft: SITE.elevations.bfe_ft, lag_ft: SITE.elevations.lag_ft, clearance_ft: SITE.elevations.clearanceAboveBfe_ft, noRiseTolerance_ft: null }, boundingEnvelope: SITE.boundingEnvelope }; }
function ArchitectureView() { const data = useLoaderData() as ArchitectureLoaderData; return <div style={{ padding: '1.5rem 2rem', maxWidth: 900, margin: '0 auto' }}><h1 style={{ color: t.color.text.primary }}>Four Trust Planes</h1><p style={{ color: t.color.text.secondary, fontSize: t.font.size.lg }}>{data.coreFlow.join(' → ')}</p>{data.trustPlanes.map((p) => <div key={p.level} style={{ background: t.color.surface.card, borderRadius: t.radius.lg, padding: '1rem', marginBottom: 8 }}><strong style={{ color: t.color.accent.brand }}>L{p.level}</strong>{' '}<span style={{ color: t.color.text.primary }}>{p.name}</span><p style={{ color: t.color.text.secondary, fontSize: t.font.size.base, margin: '0.35rem 0 0' }}>{p.description}</p></div>)}</div>; }

function RouteLoadingFallback({ label }: { label: string }) {
  return (
    <div role="status" aria-live="polite" style={{ padding: '2rem', color: t.color.text.secondary, background: t.color.surface.base, minHeight: '40vh', fontSize: t.font.size.base }}>
      Loading {label}…
    </div>
  );
}

const routerBasename = import.meta.env.BASE_URL.endsWith('/')
  ? import.meta.env.BASE_URL.slice(0, -1) || '/'
  : import.meta.env.BASE_URL;

export const appRoutes = [
  { path: 'login', element: <LoginView /> },
  { path: 'login/callback', element: <LoginCallbackView /> },
  { id: 'root', path: '/', loader: rootLoader, element: <RootLayout />, errorElement: <RouteErrorPage />, children: [
  { index: true, loader: import.meta.env.VITE_TSM_PAGES_WORKSTATION_HOME === 'true' ? () => redirect('/workstation') : memorialLoader, element: <MemorialView /> },
  { path: 'workstation', element: <FourDWorkstationView /> },
  { path: 'memorial', loader: memorialLoader, element: <MemorialView /> },
  { path: 'index.html', loader: memorialLoader, element: <MemorialView /> },
  { path: 'architecture', loader: architectureLoader, element: <ArchitectureView /> },
  { path: 'atlas', hydrateFallbackElement: <RouteLoadingFallback label="the real-world 4D engineering atlas" />, lazy: async () => ({ Component: (await import('../routes/AtlasGraphicsGuard')).default }) },
  { path: 'experiences', hydrateFallbackElement: <RouteLoadingFallback label="interactive experiences" />, lazy: async () => ({ Component: (await import('../routes/ExperiencesView')).default }) },
  { path: 'scene-studio', hydrateFallbackElement: <RouteLoadingFallback label="scene studio" />, lazy: async () => ({ Component: (await import('../routes/SceneStudioView')).default }) },
  { path: 'data-fabric', element: <PublicDataFabricDashboard /> },
  { path: 'river-watch', element: <RiverWatchView /> },
  { path: 'engineering-section', element: <EngineeringSectionView /> },
  { path: 'needs', loader: needsLoader, element: <NeedsView /> },
  { path: 'ledger', loader: ledgerLoader, action: ledgerAction, element: <LedgerView /> },
  { path: 'lineage', loader: lineageLoader, action: lineageAction, element: <LineageView /> },
  { path: 'benefit', loader: benefitLoader, action: benefitAction, element: <BenefitView /> },
  { path: 'map', loader: mapTwinLoader, hydrateFallbackElement: <RouteLoadingFallback label="the hydraulic map" />, lazy: async () => ({ Component: (await import('../routes/MapLibreMap')).default }) },
  { path: 'map-plane', hydrateFallbackElement: <RouteLoadingFallback label="the twelve-layer MapLibre plane" />, lazy: async () => ({ Component: (await import('../routes/MapPlaneView')).default }) },
  { path: 'cinematic', hydrateFallbackElement: <RouteLoadingFallback label="the cinematic 3D twin" />, lazy: async () => ({ Component: (await import('../routes/CinematicView')).default }) },
  { path: 'cinematic-engineering', hydrateFallbackElement: <RouteLoadingFallback label="the cinematic engineering experience" />, lazy: async () => ({ Component: (await import('../routes/CinematicEngineeringExperienceView')).default }) },
  { path: 'workspaces', hydrateFallbackElement: <RouteLoadingFallback label="workspace shell" />, lazy: async () => ({ Component: (await import('../workspaces/WorkspaceShell')).default }) },
  { path: 'experience/living-river', hydrateFallbackElement: <RouteLoadingFallback label="Living River Valley" />, lazy: async () => ({ Component: (await import('../experiences/LivingRiverValleyView')).default }) },
  { path: 'experience/scenario-sandbox', hydrateFallbackElement: <RouteLoadingFallback label="scenario sandbox" />, lazy: async () => ({ Component: (await import('../experiences/EngineeringScenarioSandboxView')).default }) },
  { path: 'experience/evidence-storyboard', hydrateFallbackElement: <RouteLoadingFallback label="evidence storyboard" />, lazy: async () => ({ Component: (await import('../experiences/EvidenceCinemaStoryboardView')).default }) },
  { path: 'eoc', loader: mapTwinLoader, hydrateFallbackElement: <RouteLoadingFallback label="the EOC surface" />, lazy: async () => ({ Component: (await import('../routes/MapLibreEocView')).default }) },
  { path: 'twin', loader: mapTwinLoader, hydrateFallbackElement: <RouteLoadingFallback label="the twin canvas" />, lazy: async () => ({ Component: (await import('../routes/TwinCanvasView')).default }) },
  { path: 'digital-twin', loader: mapTwinLoader, hydrateFallbackElement: <RouteLoadingFallback label="the twin summary" />, lazy: async () => ({ Component: (await import('../routes/MapTwinView')).default }) },
  { path: 'digital-twin-v2', loader: mapTwinLoader, hydrateFallbackElement: <RouteLoadingFallback label="the unified 3D twin" />, lazy: async () => ({ Component: (await import('../routes/UnifiedTwinView')).default }) },
  { path: 'globe', hydrateFallbackElement: <RouteLoadingFallback label="the 3D map (MapLibre GL)" />, lazy: async () => ({ Component: (await import('../routes/GlobeView')).default }) },
  { path: 'terrain-3d', hydrateFallbackElement: <RouteLoadingFallback label="3D terrain (MapLibre)" />, lazy: async () => ({ Component: (await import('../routes/GlobeView')).default }) },
  { path: 'photorealistic-3d', hydrateFallbackElement: <RouteLoadingFallback label="photorealistic 3D (Cesium ion, opt-in)" />, lazy: async () => ({ Component: (await import('../routes/CesiumPhotorealisticView')).default }) },
  { path: 'cesium', hydrateFallbackElement: <RouteLoadingFallback label="the Cesium 4D twin" />, lazy: async () => ({ Component: (await import('../routes/CesiumRegionalTwinView')).default }) },
  { path: 'platform', hydrateFallbackElement: <RouteLoadingFallback label="platform capabilities index" />, lazy: async () => ({ Component: (await import('../routes/PlatformCapabilitiesView')).default }) },
  { path: 'flood-sim', hydrateFallbackElement: <RouteLoadingFallback label="the flood simulator" />, lazy: async () => ({ Component: (await import('../components/FloodSimulator')).default }) },
  { path: 'spatial-planes', hydrateFallbackElement: <RouteLoadingFallback label="the spatial data fabric" />, lazy: async () => ({ Component: (await import('../components/TriStateRiverValleyMap')).default }) },
  { path: 'posey-resilience', hydrateFallbackElement: <RouteLoadingFallback label="the Posey resilience platform" />, lazy: async () => ({ Component: (await import('../routes/PoseyResilienceDashboard')).default }) },
  { path: 'ops-dashboard', hydrateFallbackElement: <RouteLoadingFallback label="the operations dashboard" />, lazy: async () => ({ Component: (await import('../routes/OpsDashboardView')).default }) },
  { path: 'storage', hydrateFallbackElement: <RouteLoadingFallback label="storage management" />, lazy: async () => ({ Component: (await import('../routes/StorageManagementView')).default }) },
  { path: 'facility-status', hydrateFallbackElement: <RouteLoadingFallback label="facility status dashboard" />, lazy: async () => ({ Component: (await import('../routes/FacilityStatusView')).default }) },
  { path: 'updates', hydrateFallbackElement: <RouteLoadingFallback label="project updates" />, lazy: async () => ({ Component: (await import('../routes/ProjectUpdatesView')).default }) },
  { path: '*', element: <NotFoundView /> },
] },
];

let cachedRouter: ReturnType<typeof createBrowserRouter> | null = null;
export function getRouter(): ReturnType<typeof createBrowserRouter> {
  if (!cachedRouter) {
    cachedRouter = createBrowserRouter(appRoutes, { basename: routerBasename });
  }
  return cachedRouter;
}
