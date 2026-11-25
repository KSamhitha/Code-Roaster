export function chunk<T>(items: T[], size: number): T[][] {
  let result: T[][] = [];
  for (let i = 0; i < items.length; i += size) {
    result.push(items.slice(i, size));
  }
  return result;
}
