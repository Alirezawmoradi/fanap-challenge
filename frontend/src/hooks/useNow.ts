import { useEffect, useState } from 'react';

/** The browser's Date.now(), refreshed every `intervalMs` (the workday strip, spec 07, 28l).
 *  QA freezes the browser clock, so this follows it. */
export function useNow(intervalMs = 60_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(timer);
  }, [intervalMs]);
  return now;
}
