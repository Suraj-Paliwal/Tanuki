/**
 * Every browser script parses as an ES module.
 *
 *     node --test tests/test_page_syntax.mjs
 *
 * `node --check file.js` exits 0 for a .js file that uses `import` even when the file has a
 * syntax error (found 2026-12-09: a broken string in experiment/replay.js passed it, and the
 * replay page failed in the browser). Each script is copied to a temporary .mjs and checked there.
 */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const DIRS = ['experiment', join('src', 'experiment'), 'src', 'tools'];

test('every browser and tool script parses as a module', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'tanuki-syntax-'));
  const bad = [];
  let n = 0;
  try {
    for (const d of DIRS) {
      for (const f of readdirSync(join(ROOT, d)).filter((x) => x.endsWith('.js') || x.endsWith('.mjs'))) {
        const copy = join(tmp, `script${n}.mjs`);
        writeFileSync(copy, readFileSync(join(ROOT, d, f)));
        const r = spawnSync(process.execPath, ['--check', copy], { encoding: 'utf8' });
        n++;
        if (r.status !== 0) bad.push(`${d}/${f}: ${(r.stderr.split('\n').find((l) => /Error/.test(l)) ?? r.stderr).trim()}`);
      }
    }
  } finally { rmSync(tmp, { recursive: true, force: true }); }
  assert.ok(n > 20, `only ${n} scripts found`);
  assert.deepEqual(bad, []);
});
