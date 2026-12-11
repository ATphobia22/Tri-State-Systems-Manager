/**
 * 3D Tiles 1.1 & Geodetic State Contract for Tri-State Systems Manager.
 * Enforces explicit provenance state words, NAVD88 vertical datum, and
 * target candidate count (23,082 Posey County IGIO structures).
 */

export type TilesetStateWord = 'B' | 'D' | 'C' | 'T' | 'S' | 'R';

export interface TilesetStateContract {
  readonly vertical_datum: 'NAVD88';
  readonly horizontal_crs: 'EPSG:2966' | 'EPSG:4326';
  readonly state_word: TilesetStateWord;
  readonly expectedTargetCount: 23082;
  readonly extensions: readonly ['EXT_mesh_features', 'EXT_structural_metadata'];
}

export const POSEY_TILESET_STATE_CONTRACT: TilesetStateContract = {
  vertical_datum: 'NAVD88',
  horizontal_crs: 'EPSG:2966',
  state_word: 'D',
  expectedTargetCount: 23082,
  extensions: ['EXT_mesh_features', 'EXT_structural_metadata'],
};

export function validateTilesetContractMetadata(meta: Partial<TilesetStateContract>): boolean {
  return (
    meta.vertical_datum === 'NAVD88' &&
    (meta.horizontal_crs === 'EPSG:2966' || meta.horizontal_crs === 'EPSG:4326') &&
    meta.expectedTargetCount === 23082
  );
}
