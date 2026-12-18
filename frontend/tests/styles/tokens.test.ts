/// <reference types="vite/client" />
// Spec 07, F4 [v3], decisions 28d, 28e and 28g: the v3 palette and shape tokens, and WCAG contrast
// recomputed from the token values (text 4.5:1, state graphics and focus 3:1). The pairs are
// required here, and tokens.css must list each one in its comment with the measured ratio, so the
// comment can't drift from the values. The near-breach token keeps its own test (thresholds.test.ts).
import tokensCss from '../../src/styles/tokens.css?raw';

const withoutComments = tokensCss.replace(/\/\*[\s\S]*?\*\//g, '');
const comments = (tokensCss.match(/\/\*[\s\S]*?\*\//g) ?? []).join('\n');

function tokens(): Map<string, string> {
  const map = new Map<string, string>();
  for (const m of withoutComments.matchAll(/(--[a-z0-9-]+)\s*:\s*([^;]+);/g)) map.set(m[1], m[2].trim());
  return map;
}
const T = tokens();

function hex(name: string): string {
  const value = T.get(name);
  if (!value || !/^#[0-9a-fA-F]{6}$/.test(value)) throw new Error(`${name} is not a 6-digit hex colour: ${value}`);
  return value;
}

// WCAG 2.x relative luminance and contrast ratio, written here, not imported from app code.
function luminance(h: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(h.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

describe('v3 palette (28d, 28e)', () => {
  it.each([
    ['--color-bg', '#FCF3D6'], // cream canvas
    ['--color-surface', '#FFFDF7'], // panels
    ['--color-brand', '#002D4B'], // navy
    ['--color-action', '#002D4B'], // primary buttons are navy
    ['--color-overdue', '#9A0000'], // maroon, overdue only
    ['--color-near', '#8F5300'], // amber text, near breach only
    ['--color-near-fill', '#BD7D12'], // amber ring and donut fill (the mockup's #E2A033 is 2.2:1)
    ['--color-within', '#5B7A95'], // within-deadline ring and segment
    ['--color-accent', '#009EC4'], // cyan accent
    ['--color-focus', '#00718D'], // cyan-ink focus ring on cream and panels
    ['--color-focus-on-brand', '#009EC4'], // plain cyan focus only on the navy bar
    ['--color-success', '#1F7A45'], // only «کپی شد»
  ])('%s is %s', (name, value) => {
    expect(T.get(name)?.toUpperCase()).toBe(value);
  });

  it('has no text colour for cyan (cyan is never a button fill: white on cyan is 3.14:1)', () => {
    expect(T.has('--color-on-accent')).toBe(false);
  });

  it('the focus ring uses --color-focus', () => {
    expect(T.get('--focus-ring')).toMatch(/var\(--color-focus\)/);
  });

  it.each([
    ['--radius-md', '14px'], // panels
    ['--radius-pill', '999px'], // buttons and chips
    ['--tap-target-min', '44px'], // 28k
  ])('%s is %s', (name, value) => {
    expect(T.get(name)).toBe(value);
  });
});

type Pair = [fg: string, bg: string];

// Text and the badges' text: 4.5:1.
const TEXT_PAIRS: Pair[] = [
  ['--color-text', '--color-bg'],
  ['--color-text', '--color-surface'],
  ['--color-text', '--color-surface-selected'],
  ['--color-text', '--color-mark'],
  ['--color-text-secondary', '--color-bg'],
  ['--color-text-secondary', '--color-surface'],
  ['--color-text-muted', '--color-bg'],
  ['--color-text-muted', '--color-surface'],
  ['--color-text-muted', '--color-surface-selected'],
  ['--color-brand', '--color-bg'],
  ['--color-brand', '--color-surface'],
  ['--color-on-brand', '--color-brand'],
  ['--color-on-brand-muted', '--color-brand'],
  ['--color-on-action', '--color-action'],
  ['--color-accent-ink', '--color-bg'],
  ['--color-accent-ink', '--color-surface'],
  ['--color-overdue', '--color-surface'],
  ['--color-overdue', '--color-surface-selected'],
  ['--color-overdue', '--color-overdue-tint'],
  ['--color-on-overdue', '--color-overdue'],
  ['--color-near', '--color-surface'],
  ['--color-near', '--color-surface-selected'],
  ['--color-near', '--color-near-tint'],
  ['--color-on-near', '--color-near'],
  ['--color-success', '--color-surface'],
  ['--color-badge-text', '--color-badge-bg'],
];

// Focus ring and graphics that carry state (rings, donut segments, the severity dot): 3:1.
const GRAPHIC_PAIRS: Pair[] = [
  ['--color-focus', '--color-bg'],
  ['--color-focus', '--color-surface'],
  ['--color-focus', '--color-surface-selected'],
  ['--color-focus-on-brand', '--color-brand'],
  ['--color-overdue', '--color-overdue-track'],
  ['--color-near-fill', '--color-bg'],
  ['--color-near-fill', '--color-surface'],
  ['--color-near-fill', '--color-surface-selected'],
  ['--color-near-fill', '--color-near-track'],
  ['--color-within', '--color-bg'],
  ['--color-within', '--color-surface'],
  ['--color-within', '--color-surface-selected'],
  ['--color-within', '--color-within-track'],
];

describe('contrast recomputed from the tokens (28g)', () => {
  it.each(TEXT_PAIRS)('text %s on %s >= 4.5', (fg, bg) => {
    expect(contrast(hex(fg), hex(bg))).toBeGreaterThanOrEqual(4.5);
  });

  it.each(GRAPHIC_PAIRS)('graphic %s on %s >= 3', (fg, bg) => {
    expect(contrast(hex(fg), hex(bg))).toBeGreaterThanOrEqual(3);
  });
});

describe('the contrast list in the tokens.css comment', () => {
  // One line per pair: "--fg on --bg: 5.75 (text)" or "... (graphic)".
  const listed = [...comments.matchAll(/(--[a-z0-9-]+) on (--[a-z0-9-]+): (\d+\.\d{2}) \((text|graphic)\)/g)].map(
    (m) => ({ fg: m[1], bg: m[2], ratio: Number(m[3]), kind: m[4] }),
  );

  it.each([...TEXT_PAIRS.map((p) => [...p, 'text']), ...GRAPHIC_PAIRS.map((p) => [...p, 'graphic'])])(
    'lists %s on %s as %s',
    (fg, bg, kind) => {
      expect(listed.some((l) => l.fg === fg && l.bg === bg && l.kind === kind)).toBe(true);
    },
  );

  it('every listed ratio is the one computed from the token values, and meets its threshold', () => {
    expect(listed.length).toBeGreaterThan(0);
    for (const l of listed) {
      const actual = contrast(hex(l.fg), hex(l.bg));
      expect(Math.abs(actual - l.ratio), `${l.fg} on ${l.bg}: listed ${l.ratio}, computed ${actual}`).toBeLessThan(0.006);
      expect(actual).toBeGreaterThanOrEqual(l.kind === 'text' ? 4.5 : 3);
    }
  });
});
