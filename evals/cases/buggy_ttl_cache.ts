export class TtlCache<V> {
  private entries = new Map<string, { value: V; expires: number }>();

  constructor(private ttlMs: number) {}

  set(key: string, value: V): void {
    this.entries.set(key, { value, expires: Date.now() + this.ttlMs });
  }

  get(key: string): V | undefined {
    const entry = this.entries.get(key);
    if (!entry) return undefined;
    if (entry.expires > Date.now()) {
      this.entries.delete(key);
      return undefined;
    }
    return entry.value;
  }
}
