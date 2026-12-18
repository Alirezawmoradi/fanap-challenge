/// <reference types="vite/client" />
// Spec 07, decision 20 (audit 14): customer text is only ever rendered as React text. This fails if
// any source file under src/ uses dangerouslySetInnerHTML or innerHTML.
const sources = import.meta.glob('../../src/**/*.{ts,tsx}', { query: '?raw', import: 'default', eager: true }) as Record<
  string,
  string
>;

describe('no HTML injection in src/', () => {
  it('reads the source files', () => {
    expect(Object.keys(sources).length).toBeGreaterThan(10);
  });

  it.each(Object.entries(sources))('%s has no dangerouslySetInnerHTML or innerHTML', (_path, code) => {
    expect(code).not.toMatch(/dangerouslySetInnerHTML|innerHTML/);
  });
});
