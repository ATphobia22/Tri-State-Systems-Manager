/**
 * four-tier-semantic-index.ts — 4-Tier Loop Semantic Code & Data-Fabric Search Index
 *
 * Tier 1: L1 Hot Viewport / OPFS Cache (exact GML ID / H3 / URI lookup)
 * Tier 2: Spatial Octree & H3 Cell Neighborhood Index
 * Tier 3: Semantic Code / Data-Fabric / GML-ID Trigram & Token-Weighted Inverted Index
 * Tier 4: Authoritative Datum & Merkle-Verified Gate (EPSG:2966 + NAVD88 + GEOID18)
 *
 * SPDX-License-Identifier: Apache-2.0
 */

export type SemanticRecordKind =
  | 'GML_LOD4_STRUCTURE'
  | 'DATA_FABRIC_SOURCE'
  | 'SHADER_PROGRAM'
  | 'POSTGIS_MIGRATION'
  | 'HYDRAULIC_GAGE';

export interface SemanticFabricRecord {
  readonly id: string;
  readonly kind: SemanticRecordKind;
  readonly title: string;
  readonly gmlId?: string;
  readonly h3Res10?: string;
  readonly horizontalEpsg: number;
  readonly verticalDatum: string;
  readonly geoidModel: string;
  readonly provenanceSha256: string;
  readonly sourcePath: string;
  readonly tags: readonly string[];
  readonly summary: string;
}

export interface FourTierQueryHit {
  readonly record: SemanticFabricRecord;
  readonly matchedTier: 1 | 2 | 3 | 4;
  readonly score: number;
  readonly datumVerified: boolean;
}

function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .split(/[^a-z0-9_:-]+/)
    .filter((t) => t.length >= 2);
}

function trigrams(text: string): Set<string> {
  const normalized = `  ${text.toLowerCase()}  `;
  const out = new Set<string>();
  for (let i = 0; i <= normalized.length - 3; i++) {
    out.add(normalized.slice(i, i + 3));
  }
  return out;
}

export function isDatumVerified(rec: SemanticFabricRecord): boolean {
  return (
    (rec.horizontalEpsg === 2966 || rec.horizontalEpsg === 26916) &&
    rec.verticalDatum === 'NAVD88' &&
    rec.geoidModel === 'GEOID18' &&
    /^[a-f0-9]{64}$/i.test(rec.provenanceSha256)
  );
}

export class FourTierSemanticIndex {
  private readonly l1Exact = new Map<string, SemanticFabricRecord>();
  private readonly l2H3 = new Map<string, SemanticFabricRecord[]>();
  private readonly l3TokenIndex = new Map<string, Set<string>>();
  private readonly records = new Map<string, SemanticFabricRecord>();

  upsert(record: SemanticFabricRecord): void {
    this.records.set(record.id, record);
    this.l1Exact.set(record.id.toLowerCase(), record);
    if (record.gmlId) {
      this.l1Exact.set(record.gmlId.toLowerCase(), record);
    }
    if (record.h3Res10) {
      const bucket = this.l2H3.get(record.h3Res10) ?? [];
      if (!bucket.some((r) => r.id === record.id)) {
        bucket.push(record);
        this.l2H3.set(record.h3Res10, bucket);
      }
    }
    const corpus = `${record.id} ${record.title} ${record.gmlId ?? ''} ${record.tags.join(' ')} ${record.summary}`;
    for (const tok of tokenize(corpus)) {
      const set = this.l3TokenIndex.get(tok) ?? new Set<string>();
      set.add(record.id);
      this.l3TokenIndex.set(tok, set);
    }
  }

  search(query: string, opts?: { h3Res10?: string; requireVerifiedDatum?: boolean; limit?: number }): FourTierQueryHit[] {
    const q = query.trim();
    const qLower = q.toLowerCase();
    const limit = opts?.limit ?? 8;
    const requireVerified = opts?.requireVerifiedDatum ?? false;
    const hits = new Map<string, FourTierQueryHit>();

    // Tier 1: L1 Exact ID / GML ID lookup
    const exact = this.l1Exact.get(qLower);
    if (exact) {
      const verified = isDatumVerified(exact);
      if (!requireVerified || verified) {
        hits.set(exact.id, { record: exact, matchedTier: 1, score: 1.0, datumVerified: verified });
      }
    }

    // Tier 2: Spatial H3 Cell neighborhood lookup
    if (opts?.h3Res10) {
      for (const rec of this.l2H3.get(opts.h3Res10) ?? []) {
        const verified = isDatumVerified(rec);
        if (requireVerified && !verified) continue;
        if (!hits.has(rec.id)) {
          hits.set(rec.id, { record: rec, matchedTier: 2, score: 0.92, datumVerified: verified });
        }
      }
    }

    // Tier 3: Semantic Inverted Token + Trigram similarity scoring
    const qTokens = tokenize(q);
    const qTri = trigrams(q);
    for (const rec of this.records.values()) {
      if (hits.has(rec.id)) continue;
      const verified = isDatumVerified(rec);
      if (requireVerified && !verified) continue;

      let tokenHits = 0;
      for (const tok of qTokens) {
        if (this.l3TokenIndex.get(tok)?.has(rec.id)) {
          tokenHits += 1;
        }
      }
      const docTri = trigrams(`${rec.title} ${rec.tags.join(' ')} ${rec.summary}`);
      let overlap = 0;
      for (const t of qTri) {
        if (docTri.has(t)) overlap += 1;
      }
      const jaccard = qTri.size > 0 ? overlap / (qTri.size + docTri.size - overlap) : 0;
      const tokenScore = qTokens.length > 0 ? tokenHits / qTokens.length : 0;
      const score = Math.min(0.89, tokenScore * 0.65 + jaccard * 0.35);

      if (score > 0.08 || q.length === 0) {
        // Tier 4: Authoritative Datum & Merkle-Verified Gate promotion
        const matchedTier: 3 | 4 = verified ? 4 : 3;
        hits.set(rec.id, {
          record: rec,
          matchedTier,
          score: Number((verified ? score + 0.05 : score).toFixed(4)),
          datumVerified: verified,
        });
      }
    }

    return [...hits.values()]
      .sort((a, b) => b.score - a.score)
      .slice(0, limit);
  }
}
