/** "10 minutes", "1 day", "3 weeks": how long until a card comes back. */
export function describeInterval(days: number): string {
  const unit = (n: number, name: string) => `${n} ${name}${n === 1 ? "" : "s"}`;
  if (days < 1 / 24) return unit(Math.max(1, Math.round(days * 1440)), "minute");
  if (days < 1) return unit(Math.round(days * 24), "hour");
  if (days < 14) return unit(Math.round(days), "day");
  if (days < 60) return unit(Math.round(days / 7), "week");
  return unit(Math.round(days / 30), "month");
}
