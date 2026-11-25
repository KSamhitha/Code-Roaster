const UNITS = { s: 1, m: 60, h: 3600 };

function parseDuration(text) {
  const match = /^(\d+)([smh])$/.exec(text);
  if (match == null) return null;
  return Number(match[1]) * UNITS[match[1]];
}
