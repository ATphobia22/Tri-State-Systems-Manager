/** IFC 4.3 grading → SDF alignment boundary. No parser is configured yet. */
export interface IfcEarthworkJob {
  ifcPath: string;
  targetCrs: 'EPSG:26916';
  verticalDatum: 'NAVD88';
  operatorId?: string;
}

export class IfcAlignmentUnavailableError extends Error {
  readonly code = 'IFC_ALIGNMENT_NOT_IMPLEMENTED';

  constructor() {
    super('IFC alignment is unavailable: no IFC 4.3 parser, source validation, or tested SDF transformation is configured. No job was created and no delta layer was written.');
    this.name = 'IfcAlignmentUnavailableError';
  }
}

/** Fail closed; never mint a job ID or imply an IFC model was parsed. */
export function alignIfcToSdf(_job: IfcEarthworkJob): never {
  throw new IfcAlignmentUnavailableError();
}
