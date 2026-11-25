type Result<T, E> = { ok: true; value: T } | { ok: false; error: E };

const MAX_AGE = 150;

function parseAge(input: string): Result<number, string> {
  const trimmed = input.trim();
  if (!/^[0-9]+$/.test(trimmed)) {
    return { ok: false, error: "age must be a whole number" };
  }
  const age = Number.parseInt(trimmed, 10);
  if (age > MAX_AGE) {
    return { ok: false, error: `age must be at most ${MAX_AGE}` };
  }
  return { ok: true, value: age };
}
