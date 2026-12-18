// Build check (spec 07, decision 23): the Vazirmatn licence ships next to the fonts in dist/assets,
// and index.html links it. Runs as the last step of `npm run build`, so a build without it fails.
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

const dist = new URL('../dist/', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');
const assets = join(dist, 'assets');
const files = readdirSync(assets);
const problems = [];

const licence = files.find((f) => /^OFL-[\w-]+\.txt$/.test(f));
if (!licence) {
  problems.push('dist/assets has no OFL-*.txt (the Vazirmatn licence)');
} else {
  const text = readFileSync(join(assets, licence), 'utf-8');
  if (!text.includes('The Vazirmatn Project Authors') || !text.includes('SIL OPEN FONT LICENSE Version 1.1')) {
    problems.push(`dist/assets/${licence} is not the Vazirmatn SIL OFL 1.1 licence`);
  }
  const html = readFileSync(join(dist, 'index.html'), 'utf-8');
  if (!html.includes(`<link rel="license" href="/assets/${licence}"`)) {
    problems.push(`dist/index.html does not link /assets/${licence} as rel="license"`);
  }
}
for (const weight of ['Regular', 'Medium', 'Bold']) {
  if (!files.some((f) => f.startsWith(`Vazirmatn-${weight}-`) && f.endsWith('.woff2'))) {
    problems.push(`dist/assets has no Vazirmatn-${weight} woff2`);
  }
}

if (problems.length) {
  console.error('check-dist failed:\n- ' + problems.join('\n- '));
  process.exit(1);
}
console.log(`check-dist: ${licence} ships next to the Vazirmatn fonts in dist/assets`);
