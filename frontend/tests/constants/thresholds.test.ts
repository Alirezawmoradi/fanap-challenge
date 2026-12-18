/// <reference types="vite/client" />
// Spec 07, decision 28d: the near-breach threshold is a CSS token and a code constant; they must agree.
// Decision 28f/28h: the reduced-motion rule is present in the global CSS.
// CSS is read with Vite's ?raw import (no node:fs: the project has no @types/node and no new packages).
import tokensCss from '../../src/styles/tokens.css?raw';
import globalCss from '../../src/styles/global.css?raw';
import { NEAR_BREACH_MINUTES } from '../../src/constants/thresholds';

describe('near-breach threshold', () => {
  it('is 30 business minutes', () => {
    expect(NEAR_BREACH_MINUTES).toBe(30);
  });

  it('matches --near-breach-minutes in tokens.css', () => {
    const match = tokensCss.match(/--near-breach-minutes:\s*(\d+)\s*;/);
    expect(match).not.toBeNull();
    expect(Number(match![1])).toBe(NEAR_BREACH_MINUTES);
  });
});

describe('reduced motion', () => {
  it('global.css has a prefers-reduced-motion: reduce rule', () => {
    expect(globalCss).toMatch(/@media\s*\(prefers-reduced-motion:\s*reduce\)/);
  });
});
