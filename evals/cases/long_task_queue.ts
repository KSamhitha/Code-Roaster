// In-process task queue for the background worker: priorities, delays, retries with
// backoff, and a small amount of bookkeeping for the status page.

export type TaskId = string;

export type TaskState = "queued" | "running" | "succeeded" | "failed" | "cancelled";

export interface TaskOptions {
  /** Lower numbers run first. Defaults to 10. */
  priority?: number;
  /** Earliest time the task may start, in ms since the epoch. Defaults to now. */
  runAt?: number;
  /** Total attempts including the first one. Defaults to 3. */
  maxAttempts?: number;
  /** Free-form labels shown on the status page. */
  tags?: string[];
}

export interface Task<T = unknown> {
  id: TaskId;
  name: string;
  priority: number;
  runAt: number;
  attempts: number;
  maxAttempts: number;
  state: TaskState;
  tags: string[];
  payload: T;
  lastError?: string;
  createdAt: number;
  finishedAt?: number;
}

export type Handler<T> = (payload: T, task: Task<T>) => Promise<void>;

export interface Clock {
  now(): number;
}

export const systemClock: Clock = {
  now: () => Date.now(),
};

const DEFAULT_PRIORITY = 10;
const DEFAULT_MAX_ATTEMPTS = 3;
const BASE_BACKOFF_MS = 1_000;
const MAX_BACKOFF_MS = 5 * 60_000;

/**
 * Delay before retry number `attempt` (1-based): 1s, 2s, 4s, ... capped at 5 minutes.
 */
export function backoffMs(attempt: number): number {
  if (attempt < 1) {
    return 0;
  }
  return Math.min(MAX_BACKOFF_MS, BASE_BACKOFF_MS * 2 ** (attempt - 1));
}

/**
 * Order tasks by priority first (lower runs first), then by runAt, then by creation time,
 * so equal tasks keep first-in, first-out order.
 */
export function compareTasks(a: Task, b: Task): number {
  if (a.priority !== b.priority) {
    return a.priority - b.priority;
  }
  if (a.runAt !== b.runAt) {
    return a.runAt - b.runAt;
  }
  return a.createdAt - b.createdAt;
}

const INTERVAL_UNITS: Record<string, number> = {
  ms: 1,
  s: 1_000,
  m: 60_000,
  h: 3_600_000,
  d: 86_400_000,
};

/**
 * Parse an interval like "250ms", "30s", "5m", "2h" or "1d" into milliseconds.
 * Throws on anything else, including zero.
 */
export function parseInterval(text: string): number {
  const match = /^(\d+)(ms|s|m|h|d)$/.exec(text.trim());
  if (!match) {
    throw new Error(`invalid interval: "${text}"`);
  }
  const value = Number(match[1]) * INTERVAL_UNITS[match[2]];
  if (value === 0) {
    throw new RangeError("interval must be greater than zero");
  }
  return value;
}

/**
 * Spread retries out: a deterministic jitter of up to ±`ratio` of `ms`, derived from the
 * task id, so the same task always gets the same delay and tests stay reproducible.
 */
export function jitter(ms: number, taskId: TaskId, ratio = 0.1): number {
  let hash = 0;
  for (let i = 0; i < taskId.length; i++) {
    hash = (hash * 31 + taskId.charCodeAt(i)) >>> 0;
  }
  const unit = (hash % 2_001) / 1_000 - 1; // from -1 to 1
  return Math.round(ms * (1 + unit * ratio));
}

/**
 * When a recurring job should next run: the first time after `now` that is `anchor` plus
 * a whole number of `everyMs` periods. Missed runs are skipped, not replayed.
 */
export function nextRecurrence(anchor: number, everyMs: number, now: number): number {
  if (everyMs <= 0) {
    throw new RangeError("everyMs must be positive");
  }
  if (now < anchor) {
    return anchor;
  }
  const periods = Math.floor((now - anchor) / everyMs) + 1;
  return anchor + periods * everyMs;
}

export interface RecurringJob {
  name: string;
  everyMs: number;
  anchor: number;
  priority?: number;
  tags?: string[];
}

/**
 * Validate recurring job definitions from the config file. Returns readable problems
 * (empty when everything is fine) instead of throwing on the first one.
 */
export function validateJobs(jobs: RecurringJob[]): string[] {
  const problems: string[] = [];
  const seen = new Set<string>();
  jobs.forEach((job, index) => {
    const where = `jobs[${index}] (${job.name || "unnamed"})`;
    if (!job.name) {
      problems.push(`${where}: name is required`);
    } else if (seen.has(job.name)) {
      problems.push(`${where}: duplicate name`);
    } else {
      seen.add(job.name);
    }
    if (!Number.isFinite(job.everyMs) || job.everyMs <= 0) {
      problems.push(`${where}: everyMs must be a positive number`);
    }
    if (!Number.isFinite(job.anchor)) {
      problems.push(`${where}: anchor must be a timestamp in ms`);
    }
    if (job.priority !== undefined && !Number.isInteger(job.priority)) {
      problems.push(`${where}: priority must be an integer`);
    }
  });
  return problems;
}

/**
 * Deadline helper for handlers: resolves with the work's result, or rejects if it takes
 * longer than `ms`. The timer is always cleared, so it never keeps the process alive.
 */
export async function withTimeout<T>(work: Promise<T>, ms: number, label: string): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error(`${label} timed out after ${ms} ms`)), ms);
  });
  try {
    return await Promise.race([work, timeout]);
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Split an array into batches of at most `size` items, for handlers that process
 * payloads in groups.
 */
export function batches<T>(items: T[], size: number): T[][] {
  if (!Number.isInteger(size) || size < 1) {
    throw new RangeError("size must be a positive integer");
  }
  const result: T[][] = [];
  for (let i = 0; i < items.length; i += size) {
    result.push(items.slice(i, i + size));
  }
  return result;
}

/**
 * Keeps the last `capacity` log lines per task for the status page.
 */
export class TaskLog {
  private readonly lines = new Map<TaskId, string[]>();

  constructor(private readonly capacity = 100) {
    if (!Number.isInteger(capacity) || capacity < 1) {
      throw new RangeError("capacity must be a positive integer");
    }
  }

  append(id: TaskId, line: string): void {
    const list = this.lines.get(id) ?? [];
    list.push(line);
    if (list.length > this.capacity) {
      list.splice(0, list.length - this.capacity);
    }
    this.lines.set(id, list);
  }

  read(id: TaskId): string[] {
    return [...(this.lines.get(id) ?? [])];
  }

  clear(id: TaskId): void {
    this.lines.delete(id);
  }
}

/**
 * Binary min-heap. `compare(a, b) < 0` means a comes out first.
 */
export class MinHeap<T> {
  private readonly heap: T[] = [];

  constructor(private readonly compare: (a: T, b: T) => number) {}

  get size(): number {
    return this.heap.length;
  }

  peek(): T | undefined {
    return this.heap[0];
  }

  push(value: T): void {
    this.heap.push(value);
    this.siftUp(this.heap.length - 1);
  }

  pop(): T | undefined {
    if (this.heap.length === 0) {
      return undefined;
    }
    const top = this.heap[0];
    const last = this.heap.pop() as T;
    if (this.heap.length > 0) {
      this.heap[0] = last;
      this.siftDown(0);
    }
    return top;
  }

  /** Remove every value matching `predicate`; returns how many were removed. */
  removeWhere(predicate: (value: T) => boolean): number {
    const kept = this.heap.filter((value) => !predicate(value));
    const removed = this.heap.length - kept.length;
    if (removed > 0) {
      this.heap.length = 0;
      for (const value of kept) {
        this.push(value);
      }
    }
    return removed;
  }

  toArray(): T[] {
    return [...this.heap].sort(this.compare);
  }

  private less(i: number, j: number): boolean {
    return this.compare(this.heap[i], this.heap[j]) < 0;
  }

  private swap(i: number, j: number): void {
    const tmp = this.heap[i];
    this.heap[i] = this.heap[j];
    this.heap[j] = tmp;
  }

  private siftUp(index: number): void {
    let child = index;
    while (child > 0) {
      const parent = Math.floor((child - 1) / 2);
      if (!this.less(child, parent)) {
        return;
      }
      this.swap(child, parent);
      child = parent;
    }
  }

  private siftDown(index: number): void {
    const length = this.heap.length;
    let parent = index;
    for (;;) {
      const left = 2 * parent + 1;
      const right = left + 1;
      let smallest = parent;
      if (left < length && this.less(left, smallest)) {
        smallest = left;
      }
      if (right < length && this.less(right, parent)) {
        smallest = right;
      }
      if (smallest === parent) {
        return;
      }
      this.swap(parent, smallest);
      parent = smallest;
    }
  }
}

export interface QueueStats {
  queued: number;
  running: number;
  succeeded: number;
  failed: number;
  cancelled: number;
}

export interface StatusRow {
  id: TaskId;
  name: string;
  state: TaskState;
  attempts: string;
  tags: string;
  error: string;
}

/**
 * Tasks wait in a heap until they are due. `runDue()` starts every due task, up to
 * `concurrency` at once, and is meant to be called by a timer in the worker.
 */
export class TaskQueue {
  private readonly pending = new MinHeap<Task>(compareTasks);
  private readonly tasks = new Map<TaskId, Task>();
  private readonly handlers = new Map<string, Handler<unknown>>();
  private running = 0;
  private nextId = 1;

  constructor(
    private readonly concurrency = 4,
    private readonly clock: Clock = systemClock,
    private readonly metadata: Record<string, any> = {},
  ) {
    if (!Number.isInteger(concurrency) || concurrency < 1) {
      throw new RangeError("concurrency must be a positive integer");
    }
  }

  /** Register the function that runs tasks with this name. */
  register<T>(name: string, handler: Handler<T>): void {
    if (this.handlers.has(name)) {
      throw new Error(`a handler for "${name}" is already registered`);
    }
    this.handlers.set(name, handler as Handler<unknown>);
  }

  /** Queue a task and return its id. The handler must already be registered. */
  enqueue<T>(name: string, payload: T, options: TaskOptions = {}): TaskId {
    if (!this.handlers.has(name)) {
      throw new Error(`no handler registered for "${name}"`);
    }
    const now = this.clock.now();
    const maxAttempts = options.maxAttempts ?? DEFAULT_MAX_ATTEMPTS;
    if (!Number.isInteger(maxAttempts) || maxAttempts < 1) {
      throw new RangeError("maxAttempts must be a positive integer");
    }
    const task: Task<T> = {
      id: `task-${this.nextId++}`,
      name,
      priority: options.priority ?? DEFAULT_PRIORITY,
      runAt: options.runAt ?? now,
      attempts: 0,
      maxAttempts,
      state: "queued",
      tags: [...(options.tags ?? [])],
      payload,
      createdAt: now,
    };
    this.tasks.set(task.id, task);
    this.pending.push(task);
    return task.id;
  }

  /** Cancel a queued task. Running or finished tasks can't be cancelled. */
  cancel(id: TaskId): boolean {
    const task = this.tasks.get(id);
    if (!task || task.state !== "queued") {
      return false;
    }
    this.pending.removeWhere((t) => t.id === id);
    task.state = "cancelled";
    task.finishedAt = this.clock.now();
    return true;
  }

  get(id: TaskId): Task | undefined {
    return this.tasks.get(id);
  }

  /** Time until the next queued task is due (0 if one is due now), or null if none is queued. */
  msUntilNext(): number | null {
    const next = this.pending.peek();
    if (!next) {
      return null;
    }
    return Math.max(0, next.runAt - this.clock.now());
  }

  /**
   * Start every task that is due, respecting the concurrency limit. Resolves when the
   * tasks started by this call have finished (successfully or not).
   */
  async runDue(): Promise<number> {
    const started: Promise<void>[] = [];
    const now = this.clock.now();
    while (this.running < this.concurrency) {
      const next = this.pending.peek();
      if (!next || next.runAt > now) {
        break;
      }
      this.pending.pop();
      started.push(this.execute(next));
    }
    await Promise.all(started);
    return started.length;
  }

  private async execute(task: Task): Promise<void> {
    const handler = this.handlers.get(task.name);
    if (!handler) {
      this.finish(task, "failed", `no handler registered for "${task.name}"`);
      return;
    }
    this.running += 1;
    task.state = "running";
    task.attempts += 1;
    try {
      await handler(task.payload, task);
      this.finish(task, "succeeded");
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      if (task.attempts < task.maxAttempts) {
        task.state = "queued";
        task.lastError = message;
        task.runAt = this.clock.now() + backoffMs(task.attempts);
        this.pending.push(task);
      } else {
        this.finish(task, "failed", message);
      }
    } finally {
      this.running -= 1;
    }
  }

  private finish(task: Task, state: "succeeded" | "failed", error?: string): void {
    task.state = state;
    task.finishedAt = this.clock.now();
    if (error !== undefined) {
      task.lastError = error;
    }
  }

  /** Counts by state, for the status page header. */
  stats(): QueueStats {
    const stats: QueueStats = { queued: 0, running: 0, succeeded: 0, failed: 0, cancelled: 0 };
    for (const task of this.tasks.values()) {
      stats[task.state] += 1;
    }
    return stats;
  }

  /** Queued tasks in the order they will run. */
  upcoming(limit = 20): Task[] {
    return this.pending.toArray().slice(0, limit);
  }

  /** Tasks carrying the given tag, newest first. */
  byTag(tag: string): Task[] {
    return [...this.tasks.values()]
      .filter((task) => task.tags.includes(tag))
      .sort((a, b) => b.createdAt - a.createdAt);
  }

  /**
   * Forget finished tasks that ended more than `olderThanMs` ago, so the map doesn't grow
   * forever. Queued and running tasks are always kept. Returns how many were removed.
   */
  prune(olderThanMs: number): number {
    const cutoff = this.clock.now() - olderThanMs;
    let removed = 0;
    for (const [id, task] of this.tasks) {
      if (task.finishedAt !== undefined && task.finishedAt < cutoff) {
        this.tasks.delete(id);
        removed += 1;
      }
    }
    return removed;
  }

  /** Rows for the status page table, most recent first. */
  statusRows(limit = 50): StatusRow[] {
    return [...this.tasks.values()]
      .sort((a, b) => b.createdAt - a.createdAt)
      .slice(0, limit)
      .map((task) => ({
        id: task.id,
        name: task.name,
        state: task.state,
        attempts: `${task.attempts}/${task.maxAttempts}`,
        tags: task.tags.join(", "),
        error: task.lastError ?? "",
      }));
  }

  /** A label for the worker, from metadata, for log lines. */
  label(): string {
    const name = typeof this.metadata.name === "string" ? this.metadata.name : "worker";
    return `${name} (${this.running}/${this.concurrency} running)`;
  }
}

/**
 * A fake clock for tests and dry runs: time moves only when advance() is called.
 */
export class ManualClock implements Clock {
  constructor(private current = 0) {}

  now(): number {
    return this.current;
  }

  advance(ms: number): void {
    if (ms < 0) {
      throw new RangeError("time can't go backwards");
    }
    this.current += ms;
  }
}

/**
 * Format a duration in ms for the status page: "850 ms", "12.5 s", "3 min 20 s", "2 h 5 min".
 */
export function formatDuration(ms: number): string {
  if (ms < 1_000) {
    return `${Math.round(ms)} ms`;
  }
  const seconds = ms / 1_000;
  if (seconds < 60) {
    return `${seconds.toFixed(1)} s`;
  }
  const totalSeconds = Math.round(seconds);
  const minutes = Math.floor(totalSeconds / 60);
  if (minutes < 60) {
    return `${minutes} min ${totalSeconds % 60} s`;
  }
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/**
 * Parse a "tag1, tag2" string from the admin form into a clean, de-duplicated list.
 */
export function parseTags(input: string): string[] {
  const tags = input
    .split(",")
    .map((tag) => tag.trim().toLowerCase())
    .filter((tag) => tag.length > 0);
  return [...new Set(tags)];
}

/**
 * Group tasks by name and count how many are in each state, for the dashboard.
 */
export function summarizeByName(tasks: Task[]): Map<string, QueueStats> {
  const summary = new Map<string, QueueStats>();
  for (const task of tasks) {
    let stats = summary.get(task.name);
    if (!stats) {
      stats = { queued: 0, running: 0, succeeded: 0, failed: 0, cancelled: 0 };
      summary.set(task.name, stats);
    }
    stats[task.state] += 1;
  }
  return summary;
}

/**
 * Success rate of finished tasks as a percentage with one decimal, or null when none
 * have finished yet. Cancelled tasks don't count either way.
 */
export function successRate(stats: QueueStats): number | null {
  const finished = stats.succeeded + stats.failed;
  if (finished === 0) {
    return null;
  }
  return Math.round((stats.succeeded / finished) * 1_000) / 10;
}

/**
 * Wait until `queue` has nothing queued or running, calling runDue() as tasks become
 * due. With a ManualClock, time is advanced to the next due task instead of sleeping.
 * Gives up after `maxRounds` rounds so a task that keeps re-queuing can't hang a test.
 */
export async function drain(queue: TaskQueue, clock: ManualClock, maxRounds = 1_000): Promise<number> {
  let rounds = 0;
  let ran = 0;
  while (rounds < maxRounds) {
    rounds += 1;
    const wait = queue.msUntilNext();
    if (wait === null) {
      return ran;
    }
    if (wait > 0) {
      clock.advance(wait);
    }
    ran += await queue.runDue();
  }
  throw new Error(`queue did not drain within ${maxRounds} rounds`);
}

/**
 * One line describing a task for the worker log, e.g.
 * "task-7 send-email [queued, attempt 2/3, retry in 4.0 s] last error: SMTP timeout".
 */
export function describeTask(task: Task, now: number): string {
  const parts = [task.state, `attempt ${task.attempts}/${task.maxAttempts}`];
  if (task.state === "queued" && task.runAt > now) {
    parts.push(`retry in ${formatDuration(task.runAt - now)}`);
  }
  const error = task.lastError ? ` last error: ${task.lastError}` : "";
  return `${task.id} ${task.name} [${parts.join(", ")}]${error}`;
}

/**
 * Tasks that failed for good, grouped by their last error message, most common first.
 * Useful for spotting one broken dependency behind many failures.
 */
export function failuresByError(tasks: Task[]): Array<{ error: string; count: number; ids: TaskId[] }> {
  const groups = new Map<string, TaskId[]>();
  for (const task of tasks) {
    if (task.state !== "failed") {
      continue;
    }
    const key = task.lastError ?? "(no message)";
    const ids = groups.get(key) ?? [];
    ids.push(task.id);
    groups.set(key, ids);
  }
  return [...groups.entries()]
    .map(([error, ids]) => ({ error, count: ids.length, ids }))
    .sort((a, b) => b.count - a.count);
}

/**
 * Whether a task is overdue: queued, due, and waiting longer than `graceMs`. The status
 * page shows overdue tasks in red, because it usually means the worker is saturated.
 */
export function isOverdue(task: Task, now: number, graceMs = 30_000): boolean {
  return task.state === "queued" && now - task.runAt > graceMs;
}
