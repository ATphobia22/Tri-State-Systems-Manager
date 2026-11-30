import { describe, expect, it } from 'vitest';
import {
  alignIfcToSdf,
  IfcAlignmentUnavailableError,
} from '../../src/lib/earthwork/ifc_alignment_stub';

describe('IFC-to-SDF implementation boundary', () => {
  it('does not create a synthetic job ID or claim a parsed alignment', () => {
    expect(() => alignIfcToSdf({
      ifcPath: 'survey.ifc',
      targetCrs: 'EPSG:26916',
      verticalDatum: 'NAVD88',
      operatorId: 'operator-1',
    })).toThrow(IfcAlignmentUnavailableError);
  });

  it('provides a stable machine-readable unavailable code', () => {
    try {
      alignIfcToSdf({
        ifcPath: 'survey.ifc',
        targetCrs: 'EPSG:26916',
        verticalDatum: 'NAVD88',
      });
      throw new Error('expected IFC alignment to be unavailable');
    } catch (error) {
      expect(error).toMatchObject({ code: 'IFC_ALIGNMENT_NOT_IMPLEMENTED' });
    }
  });
});
