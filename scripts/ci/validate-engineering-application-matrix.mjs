import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const matrixPath = path.join(root, 'config/engineering-applications.json');
const allowedStates = new Set(['partial', 'external-optional', 'planned']);
const requiredIds = ['blender', 'unity', 'mapbox', 'natron', 'unreal', 'twinmotion'];

function requireCondition(condition, message) {
  if (!condition) throw new Error(message);
}

const matrix = JSON.parse(await readFile(matrixPath, 'utf8'));
requireCondition(matrix.schemaVersion === 1, 'Engineering application matrix schemaVersion must be 1.');
requireCondition(matrix.installationPolicy?.bundleThirdPartyApplications === false, 'Third-party applications must not be bundled by default.');
requireCondition(matrix.installationPolicy?.automaticCredentialProvisioning === false, 'Credential provisioning must remain disabled.');
requireCondition(matrix.installationPolicy?.automaticCertificateIssuance === false, 'Certificate issuance must remain disabled.');
requireCondition(matrix.installationPolicy?.operatorConsentRequired === true, 'Third-party installation must require operator consent.');
requireCondition(Array.isArray(matrix.commonContracts) && matrix.commonContracts.length >= 8, 'At least eight common exchange contracts are required.');
requireCondition(Array.isArray(matrix.governmentSources) && matrix.governmentSources.length >= 5, 'Government source register is incomplete.');
requireCondition(Array.isArray(matrix.applications), 'Application list is missing.');
const ids = matrix.applications.map((application) => application.id);
requireCondition(new Set(ids).size === ids.length, 'Application IDs must be unique.');
for (const id of requiredIds) requireCondition(ids.includes(id), `Required application is missing: ${id}`);

for (const application of matrix.applications) {
  requireCondition(allowedStates.has(application.state), `Invalid integration state for ${application.id}: ${application.state}`);
  requireCondition(application.license?.bundleInTsm === false, `${application.id} must not be silently bundled.`);
  requireCondition(Array.isArray(application.interfaces?.officialDocs) && application.interfaces.officialDocs.length > 0, `${application.id} needs official developer references.`);
  requireCondition(Array.isArray(application.gates) && application.gates.length >= 3, `${application.id} needs explicit acceptance gates.`);
  requireCondition(application.authorityClass !== 'engineering-authority', `${application.id} cannot claim engineering authority.`);
}
const unity = matrix.applications.find((application) => application.id === 'unity');
requireCondition(unity.interfaces.cli.includes('unity mcp'), 'Unity integration must use the current Unity CLI MCP route.');
requireCondition(unity.policy.some((entry) => entry.includes('deprecated')), 'Unity MCP deprecation boundary must be documented.');
const mapbox = matrix.applications.find((application) => application.id === 'mapbox');
requireCondition(mapbox.interfaces.primaryRuntime === 'MapLibre GL JS', 'MapLibre must remain the default offline renderer.');
requireCondition(mapbox.policy.some((entry) => entry.includes('access token')), 'Mapbox token requirement must be explicit.');
const blender = matrix.applications.find((application) => application.id === 'blender');
const natron = matrix.applications.find((application) => application.id === 'natron');
requireCondition(blender.license.spdx.startsWith('GPL-'), 'Blender GPL boundary must be explicit.');
requireCondition(natron.license.spdx.startsWith('GPL-'), 'Natron GPL boundary must be explicit.');
requireCondition(matrix.releaseGates.length >= 5, 'Platform release gates are incomplete.');
process.stdout.write(`Validated ${matrix.applications.length} application integrations, ${matrix.commonContracts.length} exchange contracts and ${matrix.governmentSources.length} government sources.\n`);
