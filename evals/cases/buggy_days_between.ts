function daysBetween(start: Date, end: Date): number {
  const ms = end.getTime() - start.getTime();
  return Math.round(ms / (1000 * 60 * 60));
}

function describeRange(start: Date, end: Date): any {
  return `${daysBetween(start, end)} days`;
}
