// Build the editor bundle and its notices: node build.mjs (after npm ci).
// Writes src/raceplan/gui/static/vendor/codemirror.js, codemirror.LICENSES.txt and codemirror.manifest.json.
import {build} from 'esbuild';
import {createHash} from 'node:crypto';
import {readFileSync, writeFileSync, mkdirSync, readdirSync} from 'node:fs';
import {dirname, join, relative, sep} from 'node:path';
import {fileURLToPath} from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, '..', '..', 'src', 'raceplan', 'gui', 'static', 'vendor');
mkdirSync(out, {recursive: true});

const result = await build({
  entryPoints: [join(here, 'entry.js')], bundle: true, minify: true, format: 'iife', target: 'es2020',
  legalComments: 'none', charset: 'utf8', write: false, metafile: true, logLevel: 'warning'
});
const code = result.outputFiles[0].contents;
writeFileSync(join(out, 'codemirror.js'), code);

// Every npm package that contributed code, with its version and license text.
const packages = new Map();
for (const input of Object.keys(result.metafile.inputs)) {
  const parts = relative(here, input).split(sep).join('/').split('/');
  const at = parts.indexOf('node_modules');
  if (at < 0) continue;
  const name = parts[at + 1].startsWith('@') ? `${parts[at + 1]}/${parts[at + 2]}` : parts[at + 1];
  if (packages.has(name)) continue;
  const folder = join(here, 'node_modules', ...name.split('/'));
  const meta = JSON.parse(readFileSync(join(folder, 'package.json'), 'utf8'));
  const licenseFile = readdirSync(folder).find(file => /^licen[cs]e/i.test(file));
  if (!licenseFile) throw new Error(`no license file in ${name}`);
  packages.set(name, {version: meta.version, license: meta.license, text: readFileSync(join(folder, licenseFile), 'utf8')});
}
const names = [...packages.keys()].sort();
const notices = names.map(name => {
  const p = packages.get(name);
  return `${name} ${p.version} (${p.license})\n${'-'.repeat(60)}\n${p.text.trim()}\n`;
}).join('\n');
writeFileSync(join(out, 'codemirror.LICENSES.txt'),
  'Third-party code in codemirror.js (the editor panel of the RacePlan explorer)\n\n' + notices);
writeFileSync(join(out, 'codemirror.manifest.json'), JSON.stringify({
  file: 'codemirror.js', sha256: createHash('sha256').update(code).digest('hex'),
  packages: Object.fromEntries(names.map(name => [name, {version: packages.get(name).version,
                                                         license: packages.get(name).license}]))
}, null, 2) + '\n');
console.log(`codemirror.js ${(code.length / 1024).toFixed(0)} KiB, ${names.length} packages`);
