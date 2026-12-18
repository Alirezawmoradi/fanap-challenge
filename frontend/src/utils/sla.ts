/** Share of the SLA used, 0-1, for a row's ring (spec 07, 28i): `sla` minutes left → 0, 0 or
 *  overdue → 1. `sla` is the backend's `sla_business_minutes`, never a frontend constant. */
export function slaUsedFraction(minutesLeft: number, sla: number): number {
  if (!(sla > 0)) return 1;
  return Math.min(1, Math.max(0, (sla - minutesLeft) / sla));
}
