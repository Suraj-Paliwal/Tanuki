/**
 * Every browser and tool script parses as an ES module.
 *
 *     node --test tests/test_page_syntax.mjs
 *
 * `node --check file.js` exits 0 for a .js file that uses `import` even when the file has a
 * syntax error (found 2026-12-09: a broken string in experiment/replay.js passed it, and the
 * replay page failed in the browser). Each script is copied to a temporary .mjs and checked
 * there. A deliberately broken script shows the check catches what `node --check` misses (R66-F07).
 */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
// Every folder with scripts the pages load or the tools run (vendor code excluded).
const DIRS = ['experiment', join('src', 'experiment'), 'src', join('src', 'bench'), 'tools', join('tools', 'ipad_bench')];

/** The scripts (path -> source) that do not parse as modules, with the parser's message. */
function moduleSyntaxErrors(files) {
  const tmp = mkdtempSync(join(tmpdir(), 'tanuki-syntax-'));
  const bad = [];
  try {
    files.forEach(([name, source], i) => {
      const copy = join(tmp, `script${i}.mjs`);
      writeFileSync(copy, source);
      const r = spawnSync(process.execPath, ['--check', copy], { encoding: 'utf8' });
      if (r.status !== 0) bad.push(`${name}: ${(r.stderr.split('\n').find((l) => /Error/.test(l)) ?? r.stderr).trim()}`);
    });
  } finally { rmSync(tmp, { recursive: true, force: true }); }
  return bad;
}

test('the check catches a module syntax error that node --check on a .js file lets through', () => {
  const broken = "import x from './y.js';\nconst s = [1].join('\n');\nexport default s;\n";
  const tmp = mkdtempSync(join(tmpdir(), 'tanuki-broken-'));
  try {
    const f = join(tmp, 'broken.js');
    writeFileSync(f, broken);
    const plain = spawnSync(process.execPath, ['--check', f], { encoding: 'utf8' });
    assert.equal(plain.status, 0, 'this Node version lets the broken .js through (why this test exists)');
  } finally { rmSync(tmp, { recursive: true, force: true }); }
  assert.equal(moduleSyntaxErrors([['broken.js', broken]]).length, 1);
  assert.deepEqual(moduleSyntaxErrors([['fine.js', "import x from './y.js';\nexport default x;\n"]]), []);
});

test('every browser and tool script parses as a module', () => {
  const files = [];
  for (const d of DIRS) {
    for (const f of readdirSync(join(ROOT, d)).filter((x) => x.endsWith('.js') || x.endsWith('.mjs'))) {
      files.push([`${d}/${f}`, readFileSync(join(ROOT, d, f))]);
    }
  }
  assert.ok(files.some(([n]) => n.endsWith('capture-processor.js')), 'the capture worklet is checked');
  assert.ok(files.length > 25, `only ${files.length} scripts found`);
  assert.deepEqual(moduleSyntaxErrors(files), []);
});
