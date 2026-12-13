import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const attributes = await readFile(new URL('../../tools/agriculture/farmvibes-ai/.gitattributes', import.meta.url), 'utf8');

test('Render API image checkout does not smudge the unavailable, unused CDL workbook', () => {
  const lines = attributes.split(/\r?\n/).map((line) => line.trim());
  const exception = lines.find((line) => line.startsWith('op_resources/cdl_metadata/CDL_codes_names_colors.xls '));
  assert.ok(exception, 'the broken upstream LFS object must have an explicit path-scoped checkout exception');
  assert.match(exception, /-filter/);
  assert.match(exception, /-diff/);
  assert.match(exception, /-merge/);
});
