// Text helpers shared by the newsletter editor and the export jobs.
// Every function is pure: it takes strings (and options) and returns new values.

/**
 * Upper-case the first character of a string and leave the rest alone.
 * @param {string} text
 * @returns {string}
 */
function capitalize(text) {
  if (text.length === 0) {
    return text;
  }
  return text[0].toUpperCase() + text.slice(1);
}

/**
 * Split text into words: runs of letters or digits, apostrophes kept inside words.
 * @param {string} text
 * @returns {string[]}
 */
function words(text) {
  return text.match(/[\p{L}\p{N}]+(?:'[\p{L}\p{N}]+)*/gu) || [];
}

/**
 * "the quick fox" -> "The Quick Fox". Small joining words stay lower case
 * unless they are the first word.
 * @param {string} text
 * @returns {string}
 */
function titleCase(text) {
  const small = new Set(["a", "an", "and", "the", "of", "in", "on", "or", "to"]);
  return words(text.toLowerCase())
    .map((word, index) => (index > 0 && small.has(word) ? word : capitalize(word)))
    .join(" ");
}

/**
 * "Hello big World" -> "helloBigWorld".
 * @param {string} text
 * @returns {string}
 */
function camelCase(text) {
  return words(text.toLowerCase())
    .map((word, index) => (index === 0 ? word : capitalize(word)))
    .join("");
}

/**
 * "Hello big World" -> "hello-big-world".
 * @param {string} text
 * @returns {string}
 */
function kebabCase(text) {
  return words(text.toLowerCase()).join("-");
}

/**
 * "Hello big World" -> "hello_big_world".
 * @param {string} text
 * @returns {string}
 */
function snakeCase(text) {
  return words(text.toLowerCase()).join("_");
}

/**
 * Reverse by code point, so emoji and other astral characters stay intact.
 * @param {string} text
 * @returns {string}
 */
function reverse(text) {
  return Array.from(text).reverse().join("");
}

/**
 * True if the letters and digits read the same both ways (case-insensitive).
 * @param {string} text
 * @returns {boolean}
 */
function isPalindrome(text) {
  const letters = words(text.toLowerCase()).join("");
  return letters === reverse(letters);
}

/**
 * Count the vowels a, e, i, o and u (either case).
 * @param {string} text
 * @returns {number}
 */
function countVowels(text) {
  const matches = text.match(/[aeiou]/gi);
  return matches ? matches.length : 0;
}

/**
 * Number of words, using the same definition as words().
 * @param {string} text
 * @returns {number}
 */
function countWords(text) {
  return words(text).length;
}

/**
 * Map of lower-cased word -> how many times it appears.
 * @param {string} text
 * @returns {Map<string, number>}
 */
function wordFrequencies(text) {
  const counts = new Map();
  for (const word of words(text.toLowerCase())) {
    counts.set(word, (counts.get(word) || 0) + 1);
  }
  return counts;
}

/**
 * The n most frequent words, most frequent first; ties keep first-seen order.
 * @param {string} text
 * @param {number} n
 * @returns {string[]}
 */
function mostFrequentWords(text, n) {
  const entries = Array.from(wordFrequencies(text).entries());
  entries.sort((a, b) => b[1] - a[1]);
  return entries.slice(0, n).map(([word]) => word);
}

/**
 * Collapse every run of whitespace into one space and trim both ends.
 * @param {string} text
 * @returns {string}
 */
function squish(text) {
  return text.replace(/\s+/g, " ").trim();
}

/**
 * Remove HTML tags. Not a sanitizer: only for plain-text previews of trusted content.
 * @param {string} html
 * @returns {string}
 */
function stripTags(html) {
  return html.replace(/<[^>]*>/g, "");
}

const HTML_ESCAPES = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

/**
 * Escape the five HTML-significant characters.
 * @param {string} text
 * @returns {string}
 */
function escapeHtml(text) {
  return text.replace(/[&<>"']/g, (ch) => HTML_ESCAPES[ch]);
}

/**
 * Inverse of escapeHtml for the same five entities.
 * @param {string} text
 * @returns {string}
 */
function unescapeHtml(text) {
  return text
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&amp;/g, "&");
}

/**
 * Escape characters that have a meaning in regular expressions.
 * @param {string} text
 * @returns {string}
 */
function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Count non-overlapping occurrences of needle in haystack.
 * An empty needle has no occurrences.
 * @param {string} haystack
 * @param {string} needle
 * @returns {number}
 */
function countOccurrences(haystack, needle) {
  if (needle.length === 0) {
    return 0;
  }
  let count = 0;
  let from = 0;
  for (;;) {
    const index = haystack.indexOf(needle, from);
    if (index === -1) {
      return count;
    }
    count += 1;
    from = index + needle.length;
  }
}

/**
 * Replace {name} placeholders with values. Unknown names are left as they are.
 * @param {string} template
 * @param {Record<string, string | number>} values
 * @returns {string}
 */
function fillTemplate(template, values) {
  return template.replace(/\{(\w+)\}/g, (match, name) =>
    Object.prototype.hasOwnProperty.call(values, name) ? String(values[name]) : match,
  );
}

/**
 * "1 apple", "2 apples". Pass the plural for irregular words.
 * @param {number} count
 * @param {string} singular
 * @param {string} [plural]
 * @returns {string}
 */
function pluralize(count, singular, plural = singular + "s") {
  return `${count} ${count == 1 ? singular : plural}`;
}

/**
 * Join a list for display: "a", "a and b", "a, b and c".
 * @param {string[]} items
 * @param {string} [conjunction]
 * @returns {string}
 */
function joinList(items, conjunction = "and") {
  if (items.length <= 1) {
    return items.join("");
  }
  return `${items.slice(0, -1).join(", ")} ${conjunction} ${items[items.length - 1]}`;
}

/**
 * Initials from a name: "ada lovelace" -> "AL". At most `max` letters.
 * @param {string} name
 * @param {number} [max]
 * @returns {string}
 */
function initials(name, max = 2) {
  return words(name)
    .slice(0, max)
    .map((word) => word[0].toUpperCase())
    .join("");
}

/**
 * Mask all but the last `visible` characters, e.g. for card or phone numbers.
 * @param {string} text
 * @param {number} [visible]
 * @param {string} [mask]
 * @returns {string}
 */
function maskTail(text, visible = 4, mask = "*") {
  if (text.length <= visible) {
    return text;
  }
  return mask.repeat(text.length - visible) + text.slice(text.length - visible);
}

/**
 * Center text in a field of `width` characters, padding with `fill`.
 * Extra padding goes on the right.
 * @param {string} text
 * @param {number} width
 * @param {string} [fill]
 * @returns {string}
 */
function center(text, width, fill = " ") {
  const total = Math.max(0, width - text.length);
  const left = Math.floor(total / 2);
  return fill.repeat(left) + text + fill.repeat(total - left);
}

/**
 * Wrap text into lines of at most `width` characters, breaking at spaces.
 * A single word longer than `width` gets a line of its own.
 * @param {string} text
 * @param {number} width
 * @returns {string[]}
 */
function wrap(text, width) {
  const lines = [];
  let line = "";
  for (const word of squish(text).split(" ")) {
    if (word.length === 0) {
      continue;
    }
    if (line.length === 0) {
      line = word;
    } else if (line.length + 1 + word.length <= width) {
      line += " " + word;
    } else {
      lines.push(line);
      line = word;
    }
  }
  if (line.length > 0) {
    lines.push(line);
  }
  return lines;
}

/**
 * Indent every non-empty line by `spaces` spaces.
 * @param {string} text
 * @param {number} spaces
 * @returns {string}
 */
function indent(text, spaces) {
  const pad = " ".repeat(spaces);
  return text
    .split("\n")
    .map((line) => (line.length > 0 ? pad + line : line))
    .join("\n");
}

/**
 * Remove the common leading whitespace from every line (blank lines are ignored).
 * @param {string} text
 * @returns {string}
 */
function dedent(text) {
  const lines = text.split("\n");
  const widths = lines
    .filter((line) => line.trim().length > 0)
    .map((line) => line.length - line.trimStart().length);
  const common = widths.length > 0 ? Math.min(...widths) : 0;
  return lines.map((line) => line.slice(Math.min(common, line.length))).join("\n");
}

/**
 * Levenshtein edit distance between two strings.
 * @param {string} a
 * @param {string} b
 * @returns {number}
 */
function editDistance(a, b) {
  let previous = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const current = [i];
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      current[j] = Math.min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost);
    }
    previous = current;
  }
  return previous[b.length];
}

/**
 * The candidate closest to `word` by edit distance, or null if none is within maxDistance.
 * @param {string} word
 * @param {string[]} candidates
 * @param {number} [maxDistance]
 * @returns {string | null}
 */
function closestMatch(word, candidates, maxDistance = 2) {
  let best = null;
  let bestDistance = maxDistance + 1;
  for (const candidate of candidates) {
    const distance = editDistance(word.toLowerCase(), candidate.toLowerCase());
    if (distance < bestDistance) {
      best = candidate;
      bestDistance = distance;
    }
  }
  return best;
}

/**
 * Compare version-like strings naturally: "item2" sorts before "item10".
 * @param {string} a
 * @param {string} b
 * @returns {number}
 */
function naturalCompare(a, b) {
  return a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" });
}

/**
 * Estimated reading time in whole minutes (at least 1), at `wordsPerMinute`.
 * @param {string} text
 * @param {number} [wordsPerMinute]
 * @returns {number}
 */
function readingTimeMinutes(text, wordsPerMinute = 220) {
  return Math.max(1, Math.ceil(countWords(text) / wordsPerMinute));
}

/**
 * First `count` sentences of the text (sentences end with . ! or ?).
 * @param {string} text
 * @param {number} count
 * @returns {string}
 */
function firstSentences(text, count) {
  const sentences = squish(text).match(/[^.!?]+[.!?]+(\s|$)/g) || [];
  return sentences.slice(0, count).join("").trim();
}

/**
 * Hash a string to a 32-bit unsigned integer (FNV-1a). Stable across runs; not cryptographic.
 * @param {string} text
 * @returns {number}
 */
function hashString(text) {
  let hash = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return hash >>> 0;
}

/**
 * Pick a color class for a user name, stable for the same name.
 * @param {string} name
 * @param {string[]} palette
 * @returns {string}
 */
function colorForName(name, palette) {
  return palette[hashString(name.toLowerCase()) % palette.length];
}

/**
 * Parse "key=value; other=thing" pairs into an object. Whitespace around keys and
 * values is trimmed; pairs without "=" are skipped.
 * @param {string} text
 * @returns {Record<string, string>}
 */
function parsePairs(text) {
  const result = {};
  for (const part of text.split(";")) {
    const eq = part.indexOf("=");
    if (eq === -1) {
      continue;
    }
    const key = part.slice(0, eq).trim();
    if (key.length > 0) {
      result[key] = part.slice(eq + 1).trim();
    }
  }
  return result;
}

/**
 * Inverse of parsePairs.
 * @param {Record<string, string>} pairs
 * @returns {string}
 */
function formatPairs(pairs) {
  return Object.entries(pairs)
    .map(([key, value]) => `${key}=${value}`)
    .join("; ");
}

/**
 * Highlight every case-insensitive match of `term` by wrapping it in <mark>.
 * The text is HTML-escaped first, so the result is safe to insert as HTML.
 * @param {string} text
 * @param {string} term
 * @returns {string}
 */
function highlight(text, term) {
  const safe = escapeHtml(text);
  if (term.length === 0) {
    return safe;
  }
  const pattern = new RegExp(escapeRegExp(escapeHtml(term)), "gi");
  return safe.replace(pattern, (match) => `<mark>${match}</mark>`);
}

/**
 * Shorten text to at most maxLength characters, ending with the ellipsis when cut.
 * @param {string} text
 * @param {number} maxLength
 * @param {string} [ellipsis]
 * @returns {string}
 */
function truncate(text, maxLength, ellipsis = "…") {
  if (text.length <= maxLength) {
    return text;
  }
  return text.slice(0, maxLength - ellipsis.length + 1) + ellipsis;
}

/**
 * Shorten text at a word boundary when possible, never beyond maxLength characters.
 * @param {string} text
 * @param {number} maxLength
 * @returns {string}
 */
function truncateWords(text, maxLength) {
  if (text.length <= maxLength) {
    return text;
  }
  const cut = text.slice(0, maxLength);
  const lastSpace = cut.lastIndexOf(" ");
  return lastSpace > 0 ? cut.slice(0, lastSpace) : cut;
}

/**
 * Format a list of rows as a fixed-width text table with a header line.
 * @param {string[]} headers
 * @param {string[][]} rows
 * @returns {string}
 */
function textTable(headers, rows) {
  const widths = headers.map((header, col) =>
    Math.max(header.length, ...rows.map((row) => (row[col] || "").length)),
  );
  const line = (cells) => cells.map((cell, col) => (cell || "").padEnd(widths[col])).join("  ").trimEnd();
  const rule = widths.map((width) => "-".repeat(width)).join("  ");
  return [line(headers), rule, ...rows.map(line)].join("\n");
}

/**
 * Turn a plain-text paragraph list (separated by blank lines) into <p> elements.
 * @param {string} text
 * @returns {string}
 */
function paragraphsToHtml(text) {
  return text
    .split(/\n\s*\n/)
    .map((paragraph) => squish(paragraph))
    .filter((paragraph) => paragraph.length > 0)
    .map((paragraph) => `<p>${escapeHtml(paragraph)}</p>`)
    .join("\n");
}

/**
 * Extract #hashtags (letters, digits and underscores), lower-cased and without duplicates.
 * @param {string} text
 * @returns {string[]}
 */
function hashtags(text) {
  const found = text.match(/#[\p{L}\p{N}_]+/gu) || [];
  return Array.from(new Set(found.map((tag) => tag.slice(1).toLowerCase())));
}

/**
 * Extract @mentions, without the "@" and without duplicates, in first-seen order.
 * @param {string} text
 * @returns {string[]}
 */
function mentions(text) {
  const found = text.match(/(^|\s)@([A-Za-z0-9_]{1,30})/g) || [];
  return Array.from(new Set(found.map((m) => m.trim().slice(1))));
}

/**
 * Convert Windows (\r\n) and old Mac (\r) line endings to \n.
 * @param {string} text
 * @returns {string}
 */
function normalizeNewlines(text) {
  return text.replace(/\r\n?/g, "\n");
}

/**
 * Number of lines; an empty string has zero lines, and a trailing newline doesn't start a new one.
 * @param {string} text
 * @returns {number}
 */
function countLines(text) {
  if (text.length === 0) {
    return 0;
  }
  const normalized = normalizeNewlines(text);
  const breaks = countOccurrences(normalized, "\n");
  return normalized.endsWith("\n") ? breaks : breaks + 1;
}

/**
 * True if the text is empty or only whitespace.
 * @param {string} text
 * @returns {boolean}
 */
function isBlank(text) {
  return text.trim().length === 0;
}

/**
 * Add `prefix` unless the text already starts with it.
 * @param {string} text
 * @param {string} prefix
 * @returns {string}
 */
function ensurePrefix(text, prefix) {
  return text.startsWith(prefix) ? text : prefix + text;
}

/**
 * Add `suffix` unless the text already ends with it.
 * @param {string} text
 * @param {string} suffix
 * @returns {string}
 */
function ensureSuffix(text, suffix) {
  return text.endsWith(suffix) ? text : text + suffix;
}

/**
 * Remove `prefix` once from the start, if present.
 * @param {string} text
 * @param {string} prefix
 * @returns {string}
 */
function removePrefix(text, prefix) {
  return prefix.length > 0 && text.startsWith(prefix) ? text.slice(prefix.length) : text;
}

/**
 * Remove `suffix` once from the end, if present.
 * @param {string} text
 * @param {string} suffix
 * @returns {string}
 */
function removeSuffix(text, suffix) {
  return suffix.length > 0 && text.endsWith(suffix) ? text.slice(0, text.length - suffix.length) : text;
}

/**
 * Longest prefix shared by every string in the list ("" for an empty list).
 * @param {string[]} items
 * @returns {string}
 */
function commonPrefix(items) {
  if (items.length === 0) {
    return "";
  }
  let prefix = items[0];
  for (const item of items.slice(1)) {
    while (!item.startsWith(prefix)) {
      prefix = prefix.slice(0, -1);
    }
  }
  return prefix;
}

/**
 * English ordinal for a non-negative integer: 1st, 2nd, 3rd, 4th, 11th, 12th, 13th, 21st.
 * @param {number} n
 * @returns {string}
 */
function ordinal(n) {
  const lastTwo = n % 100;
  if (lastTwo >= 11 && lastTwo <= 13) {
    return `${n}th`;
  }
  const suffixes = { 1: "st", 2: "nd", 3: "rd" };
  return `${n}${suffixes[n % 10] || "th"}`;
}

/**
 * Remove accents and other combining marks: "Crème brûlée" -> "Creme brulee".
 * @param {string} text
 * @returns {string}
 */
function removeDiacritics(text) {
  return text.normalize("NFKD").replace(/\p{M}/gu, "");
}

/**
 * Compare two strings ignoring case and accents.
 * @param {string} a
 * @param {string} b
 * @returns {boolean}
 */
function looselyEqual(a, b) {
  return removeDiacritics(a).toLowerCase() === removeDiacritics(b).toLowerCase();
}

/**
 * Split text on a separator, trim each part, and drop the empty ones.
 * Handy for "a, b,, c" style user input.
 * @param {string} text
 * @param {string} [separator]
 * @returns {string[]}
 */
function splitClean(text, separator = ",") {
  return text
    .split(separator)
    .map((part) => part.trim())
    .filter((part) => part.length > 0);
}

/**
 * Swap upper and lower case: "Hello World" -> "hELLO wORLD".
 * Characters without case are kept as they are.
 * @param {string} text
 * @returns {string}
 */
function swapCase(text) {
  return Array.from(text)
    .map((ch) => (ch === ch.toUpperCase() ? ch.toLowerCase() : ch.toUpperCase()))
    .join("");
}

/**
 * Rot13, for hiding spoilers in plain text. Only ASCII letters change.
 * @param {string} text
 * @returns {string}
 */
function rot13(text) {
  return text.replace(/[a-z]/gi, (ch) => {
    const base = ch <= "Z" ? 65 : 97;
    return String.fromCharCode(((ch.charCodeAt(0) - base + 13) % 26) + base);
  });
}

module.exports = {
  camelCase,
  commonPrefix,
  countLines,
  ensurePrefix,
  ensureSuffix,
  isBlank,
  looselyEqual,
  normalizeNewlines,
  ordinal,
  removeDiacritics,
  removePrefix,
  removeSuffix,
  rot13,
  splitClean,
  swapCase,
  capitalize,
  center,
  closestMatch,
  colorForName,
  countOccurrences,
  countVowels,
  countWords,
  dedent,
  editDistance,
  escapeHtml,
  escapeRegExp,
  fillTemplate,
  firstSentences,
  formatPairs,
  hashString,
  hashtags,
  highlight,
  indent,
  initials,
  isPalindrome,
  joinList,
  kebabCase,
  maskTail,
  mentions,
  mostFrequentWords,
  naturalCompare,
  paragraphsToHtml,
  parsePairs,
  pluralize,
  readingTimeMinutes,
  reverse,
  snakeCase,
  squish,
  stripTags,
  textTable,
  titleCase,
  truncate,
  truncateWords,
  unescapeHtml,
  words,
  wordFrequencies,
  wrap,
};
