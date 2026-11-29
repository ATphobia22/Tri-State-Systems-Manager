import { isValidCell } from 'h3-js';
import {
  ENVIRONMENTAL_SCHEDULED_EVENT_STORE,
  environmentalInstantEpochMilliseconds,
} from './environmental-journal-contract';

export type EnvironmentalEventKind =
  | 'weather-refresh'
  | 'season-transition'
  | 'visitation-rollup'
  | 'environmental-snapshot';

export type EnvironmentalEventStatus =
  | 'scheduled'
  | 'leased'
  | 'completed'
  | 'dead-letter'
  | 'cancelled';

export type EnvironmentalEventScalar = string | number | boolean | null;

export interface NewEnvironmentalEvent {
  readonly eventId: string;
  readonly kind: EnvironmentalEventKind;
  readonly cellId?: string;
  readonly dueAt: string;
  readonly payload: Readonly<Record<string, EnvironmentalEventScalar>>;
  readonly maxAttempts?: number;
}

export interface ScheduledEnvironmentalEvent {
  readonly eventId: string;
  readonly kind: EnvironmentalEventKind;
  readonly cellId?: string;
  readonly dueAt: string;
  readonly payload: Readonly<Record<string, EnvironmentalEventScalar>>;
  readonly maxAttempts: number;
  readonly createdAt: string;
  readonly updatedAt: string;
  readonly status: EnvironmentalEventStatus;
  readonly attempts: number;
  readonly nextRunAtEpochMs?: number;
  readonly leaseOwner?: string;
  readonly leaseToken?: string;
  readonly leaseExpiresAtEpochMs?: number;
  readonly cancelRequested?: boolean;
  readonly lastError?: string;
  readonly completedAt?: string;
  readonly deadLetteredAt?: string;
  readonly cancelledAt?: string;
}

export interface ClaimDueInput {
  readonly now: string;
  readonly nowEpochMs: number;
  readonly workerId: string;
  readonly maxEvents: number;
  readonly leaseMs: number;
}

/**
 * The repository seam keeps scheduler policy testable while the production
 * adapter below supplies atomic IndexedDB read/modify/write transactions.
 */
export interface EnvironmentalEventRepository {
  add(event: ScheduledEnvironmentalEvent): Promise<void>;
  get(eventId: string): Promise<ScheduledEnvironmentalEvent | null>;
  update(
    eventId: string,
    change: (current: ScheduledEnvironmentalEvent) => ScheduledEnvironmentalEvent | null,
  ): Promise<ScheduledEnvironmentalEvent | null>;
  claimDue(input: ClaimDueInput): Promise<ScheduledEnvironmentalEvent[]>;
}

function transactionDone(transaction: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? new Error('IndexedDB transaction failed.'));
    transaction.onabort = () => reject(transaction.error ?? new Error('IndexedDB transaction aborted.'));
  });
}

function requestValue<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error('IndexedDB request failed.'));
  });
}

function withoutLease(event: ScheduledEnvironmentalEvent): ScheduledEnvironmentalEvent {
  const next = { ...event } as Record<string, unknown>;
  delete next.leaseOwner;
  delete next.leaseToken;
  delete next.leaseExpiresAtEpochMs;
  delete next.nextRunAtEpochMs;
  delete next.cancelRequested;
  return next as unknown as ScheduledEnvironmentalEvent;
}

/**
 * Create an unpredictable lease capability. Worker/event IDs and timestamps are
 * public scheduling metadata and must never be used as bearer tokens.
 */
export function createEnvironmentalLeaseToken(): string {
  const cryptoProvider = globalThis.crypto;
  if (!cryptoProvider || typeof cryptoProvider.getRandomValues !== 'function') {
    throw new Error('Secure randomness is required to claim environmental events.');
  }
  const bytes = cryptoProvider.getRandomValues(new Uint8Array(32));
  const token = Array.from(bytes, (value) => value.toString(16).padStart(2, '0')).join('');
  return 'v1:' + token;
}

/** Create the production IndexedDB repository over the journal database. */
export function createIndexedDbEnvironmentalEventRepository(db: IDBDatabase): EnvironmentalEventRepository {
  return {
    async add(event) {
      const transaction = db.transaction(ENVIRONMENTAL_SCHEDULED_EVENT_STORE, 'readwrite');
      const done = transactionDone(transaction);
      transaction.objectStore(ENVIRONMENTAL_SCHEDULED_EVENT_STORE).add(structuredClone(event));
      await done;
    },

    async get(eventId) {
      const transaction = db.transaction(ENVIRONMENTAL_SCHEDULED_EVENT_STORE, 'readonly');
      const done = transactionDone(transaction);
      const [record] = await Promise.all([
        requestValue(transaction.objectStore(ENVIRONMENTAL_SCHEDULED_EVENT_STORE).get(eventId)),
        done,
      ]);
      return record ? structuredClone(record as ScheduledEnvironmentalEvent) : null;
    },

    async update(eventId, change) {
      const transaction = db.transaction(ENVIRONMENTAL_SCHEDULED_EVENT_STORE, 'readwrite');
      const done = transactionDone(transaction);
      const store = transaction.objectStore(ENVIRONMENTAL_SCHEDULED_EVENT_STORE);
      let updated: ScheduledEnvironmentalEvent | null = null;
      let updateError: unknown;
      const request = store.get(eventId);
      request.onsuccess = () => {
        try {
          const current = request.result as ScheduledEnvironmentalEvent | undefined;
          if (!current) return;
          const next = change(structuredClone(current));
          if (next) {
            updated = structuredClone(next);
            store.put(updated);
          }
        } catch (error) {
          updateError = error;
          transaction.abort();
        }
      };
      try {
        await done;
      } catch (error) {
        if (updateError) throw updateError;
        throw error;
      }
      return updated;
    },

    async claimDue(input) {
      const transaction = db.transaction(ENVIRONMENTAL_SCHEDULED_EVENT_STORE, 'readwrite');
      const done = transactionDone(transaction);
      const store = transaction.objectStore(ENVIRONMENTAL_SCHEDULED_EVENT_STORE);
      const range = IDBKeyRange.upperBound(input.nowEpochMs);
      const request = store.index('nextRunAtEpochMs').openCursor(range);
      const claimed: ScheduledEnvironmentalEvent[] = [];
      request.onerror = () => transaction.abort();
      request.onsuccess = () => {
        const cursor = request.result;
        if (!cursor || claimed.length >= input.maxEvents) return;
        const current = cursor.value as ScheduledEnvironmentalEvent;
        const scheduled = current.status === 'scheduled';
        const expiredLease = current.status === 'leased' &&
          typeof current.leaseExpiresAtEpochMs === 'number' &&
          current.leaseExpiresAtEpochMs <= input.nowEpochMs;

        if (scheduled || expiredLease) {
          if (current.cancelRequested) {
            const cancelled = withoutLease({
              ...current,
              status: 'cancelled',
              updatedAt: input.now,
              cancelledAt: input.now,
            });
            cursor.update(cancelled);
          } else if (current.attempts >= current.maxAttempts) {
            const deadLetter = withoutLease({
              ...current,
              status: 'dead-letter',
              updatedAt: input.now,
              deadLetteredAt: input.now,
              lastError: current.lastError ?? 'Lease expired after the final allowed attempt.',
            });
            cursor.update(deadLetter);
          } else {
            const attempts = current.attempts + 1;
            const leaseExpiresAtEpochMs = input.nowEpochMs + input.leaseMs;
            const leaseToken = createEnvironmentalLeaseToken();
            const next: ScheduledEnvironmentalEvent = {
              ...current,
              status: 'leased',
              attempts,
              leaseOwner: input.workerId,
              leaseToken,
              leaseExpiresAtEpochMs,
              nextRunAtEpochMs: leaseExpiresAtEpochMs,
              updatedAt: input.now,
            };
            cursor.update(next);
            claimed.push(structuredClone(next));
          }
        }
        cursor.continue();
      };
      await done;
      return claimed;
    },
  };
}

function requireText(value: unknown, label: string, maxLength: number): asserts value is string {
  if (typeof value !== 'string' || !value.trim() || value.length > maxLength) {
    throw new TypeError(`${label} must be a non-empty string of at most ${maxLength} characters.`);
  }
}

function requireInteger(value: number, label: string, min: number, max: number): void {
  if (!Number.isInteger(value) || value < min || value > max) {
    throw new RangeError(`${label} must be an integer between ${min} and ${max}.`);
  }
}

function validatePayload(payload: unknown): asserts payload is Readonly<Record<string, EnvironmentalEventScalar>> {
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    throw new TypeError('Environmental event payload must be a scalar object.');
  }
  for (const [key, value] of Object.entries(payload)) {
    if (!key || key.length > 128 ||
        (typeof value === 'number' && !Number.isFinite(value)) ||
        (value !== null && !['string', 'number', 'boolean'].includes(typeof value))) {
      throw new TypeError('Environmental event payload contains an invalid key or value.');
    }
  }
}

export async function enqueueEnvironmentalEvent(
  repository: EnvironmentalEventRepository,
  input: NewEnvironmentalEvent,
  now: string,
): Promise<ScheduledEnvironmentalEvent> {
  if (!input || typeof input !== 'object') throw new TypeError('Environmental event must be an object.');
  requireText(input.eventId, 'eventId', 160);
  if (input.cellId !== undefined && (typeof input.cellId !== 'string' || !isValidCell(input.cellId))) {
    throw new TypeError('cellId must be a valid persistent H3 index when supplied.');
  }
  if (!['weather-refresh', 'season-transition', 'visitation-rollup', 'environmental-snapshot'].includes(input.kind)) {
    throw new TypeError('Unsupported environmental event kind.');
  }
  validatePayload(input.payload);
  const dueAtEpochMs = environmentalInstantEpochMilliseconds(input.dueAt);
  environmentalInstantEpochMilliseconds(now);
  const maxAttempts = input.maxAttempts ?? 5;
  requireInteger(maxAttempts, 'maxAttempts', 1, 20);
  const event: ScheduledEnvironmentalEvent = {
    eventId: input.eventId,
    kind: input.kind,
    ...(input.cellId ? { cellId: input.cellId } : {}),
    dueAt: input.dueAt,
    payload: structuredClone(input.payload),
    maxAttempts,
    createdAt: now,
    updatedAt: now,
    status: 'scheduled',
    attempts: 0,
    nextRunAtEpochMs: dueAtEpochMs,
  };
  await repository.add(event);
  return structuredClone(event);
}

export interface ClaimOptions {
  readonly workerId: string;
  readonly now: string;
  readonly maxEvents?: number;
  readonly leaseMs?: number;
}

export async function claimDueEnvironmentalEvents(
  repository: EnvironmentalEventRepository,
  options: ClaimOptions,
): Promise<ScheduledEnvironmentalEvent[]> {
  requireText(options.workerId, 'workerId', 128);
  const nowEpochMs = environmentalInstantEpochMilliseconds(options.now);
  const maxEvents = options.maxEvents ?? 100;
  const leaseMs = options.leaseMs ?? 60_000;
  requireInteger(maxEvents, 'maxEvents', 1, 1000);
  requireInteger(leaseMs, 'leaseMs', 1, 86_400_000);
  if (!Number.isSafeInteger(nowEpochMs + leaseMs)) throw new RangeError('Lease expiry is outside the safe timestamp range.');
  return repository.claimDue({ now: options.now, nowEpochMs, workerId: options.workerId, maxEvents, leaseMs });
}

export type CompletionResult = 'completed' | 'cancelled' | 'lease-lost';

export async function completeEnvironmentalEvent(
  repository: EnvironmentalEventRepository,
  eventId: string,
  leaseToken: string,
  now: string,
): Promise<CompletionResult> {
  const nowEpochMs = environmentalInstantEpochMilliseconds(now);
  const updated = await repository.update(eventId, (current) => {
    if (current.status !== 'leased' || current.leaseToken !== leaseToken ||
        typeof current.leaseExpiresAtEpochMs !== 'number' || current.leaseExpiresAtEpochMs <= nowEpochMs) return null;
    if (current.cancelRequested) {
      return { ...withoutLease(current), status: 'cancelled', updatedAt: now, cancelledAt: now };
    }
    return { ...withoutLease(current), status: 'completed', updatedAt: now, completedAt: now };
  });
  if (!updated) return 'lease-lost';
  return updated.status === 'cancelled' ? 'cancelled' : 'completed';
}

export type FailureResult = 'scheduled' | 'dead-letter' | 'cancelled' | 'lease-lost';

const SENSITIVE_ERROR_QUERY_KEYS = new Set([
  'accesstoken', 'apikey', 'auth', 'authorization', 'bearer', 'clientsecret',
  'credential', 'jwt', 'key', 'password', 'passwd', 'secret', 'sessionid',
  'signature', 'sig', 'token', 'xamzcredential', 'xamzsecuritytoken',
  'xamzsignature', 'xgoogcredential', 'xgoogsignature',
]);
const SENSITIVE_ERROR_QUERY_SUFFIXES = [
  'accesstoken', 'apitoken', 'authtoken', 'bearertoken', 'idtoken',
  'refreshtoken', 'sessiontoken', 'oauthtoken', 'apikey', 'clientsecret',
  'secretaccesskey', 'privatekey', 'accesskeyid', 'accesskey', 'credential',
  'password', 'passwd', 'signature', 'securitytoken', 'token', 'secret',
  'sessionid', 'jwt',
];

function isSensitiveErrorQueryKey(rawKey: string): boolean {
  // Encoded names are ambiguous across URL parsers; fail closed rather than
  // persist a value whose parameter name cannot be classified consistently.
  if (rawKey.includes('%')) return true;
  const normalized = rawKey.toLowerCase().replace(/[^a-z0-9]/g, '');
  return SENSITIVE_ERROR_QUERY_KEYS.has(normalized) ||
    SENSITIVE_ERROR_QUERY_SUFFIXES.some((suffix) => normalized.endsWith(suffix));
}

function redactSensitiveErrorQueryParameters(value: string): string {
  return value.replace(/([?&;])([^=?&#;\\s]+)=([^&#;\\s]*)/g,
    (match, separator: string, rawKey: string) =>
      isSensitiveErrorQueryKey(rawKey) ? separator + rawKey + '=[redacted]' : match);
}

function safeErrorSummary(error: unknown): string {
  const raw = error instanceof Error ? `${error.name}: ${error.message}` :
    typeof error === 'string' ? error : 'Unknown environmental event processing failure.';
  return redactSensitiveErrorQueryParameters(raw)
    .replace(/\\b(authorization|x-api-key|api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|secret[_-]?access[_-]?key|password|passwd|token|credential)\\s*[:=]\\s*(?:bearer\\s+)?[^\\s,;]+/gi, '$1=[redacted]')
    .replace(/\\bbearer\\s+[^\\s,;]+/gi, 'Bearer [redacted]')
    .replace(/[\\r\\n\\t]+/g, ' ')
    .slice(0, 300);
}

export interface RetryOptions {
  readonly baseDelayMs?: number;
  readonly maxDelayMs?: number;
}

export async function failEnvironmentalEvent(
  repository: EnvironmentalEventRepository,
  eventId: string,
  leaseToken: string,
  error: unknown,
  now: string,
  retry: RetryOptions = {},
): Promise<FailureResult> {
  const nowEpochMs = environmentalInstantEpochMilliseconds(now);
  const baseDelayMs = retry.baseDelayMs ?? 1000;
  const maxDelayMs = retry.maxDelayMs ?? 300_000;
  requireInteger(baseDelayMs, 'baseDelayMs', 1, 86_400_000);
  requireInteger(maxDelayMs, 'maxDelayMs', baseDelayMs, 86_400_000);
  const summary = safeErrorSummary(error);
  const updated = await repository.update(eventId, (current) => {
    if (current.status !== 'leased' || current.leaseToken !== leaseToken ||
        typeof current.leaseExpiresAtEpochMs !== 'number' || current.leaseExpiresAtEpochMs <= nowEpochMs) return null;
    if (current.cancelRequested) {
      return { ...withoutLease(current), status: 'cancelled', updatedAt: now, cancelledAt: now, lastError: summary };
    }
    if (current.attempts >= current.maxAttempts) {
      return { ...withoutLease(current), status: 'dead-letter', updatedAt: now, deadLetteredAt: now, lastError: summary };
    }
    const multiplier = 2 ** Math.min(Math.max(current.attempts - 1, 0), 20);
    const delay = Math.min(baseDelayMs * multiplier, maxDelayMs);
    const nextRunAtEpochMs = nowEpochMs + delay;
    if (!Number.isSafeInteger(nextRunAtEpochMs)) throw new RangeError('Retry timestamp is outside the safe range.');
    return {
      ...withoutLease(current),
      status: 'scheduled',
      updatedAt: now,
      nextRunAtEpochMs,
      lastError: summary,
    };
  });
  if (!updated) return 'lease-lost';
  return updated.status as FailureResult;
}

export type CancellationResult = 'cancelled' | 'requested' | 'already-terminal' | 'not-found';

export async function cancelEnvironmentalEvent(
  repository: EnvironmentalEventRepository,
  eventId: string,
  now: string,
): Promise<CancellationResult> {
  environmentalInstantEpochMilliseconds(now);
  let result: CancellationResult = 'not-found';
  await repository.update(eventId, (current) => {
    if (current.status === 'scheduled') {
      result = 'cancelled';
      return { ...withoutLease(current), status: 'cancelled', updatedAt: now, cancelledAt: now };
    }
    if (current.status === 'leased') {
      result = 'requested';
      return { ...current, cancelRequested: true, updatedAt: now };
    }
    result = 'already-terminal';
    return null;
  });
  return result;
}

export async function renewEnvironmentalEventLease(
  repository: EnvironmentalEventRepository,
  eventId: string,
  leaseToken: string,
  now: string,
  leaseMs = 60_000,
): Promise<boolean> {
  const nowEpochMs = environmentalInstantEpochMilliseconds(now);
  requireInteger(leaseMs, 'leaseMs', 1, 86_400_000);
  if (!Number.isSafeInteger(nowEpochMs + leaseMs)) throw new RangeError('Lease expiry is outside the safe timestamp range.');
  const updated = await repository.update(eventId, (current) => {
    if (current.status !== 'leased' || current.leaseToken !== leaseToken || current.cancelRequested ||
        typeof current.leaseExpiresAtEpochMs !== 'number' || current.leaseExpiresAtEpochMs <= nowEpochMs) return null;
    const leaseExpiresAtEpochMs = nowEpochMs + leaseMs;
    return { ...current, leaseExpiresAtEpochMs, nextRunAtEpochMs: leaseExpiresAtEpochMs, updatedAt: now };
  });
  return updated !== null;
}

export interface EnvironmentalEventHandlerContext {
  /** Handlers should check this before expensive or externally visible side effects. */
  isCancellationRequested(): Promise<boolean>;
}

export type EnvironmentalEventHandler = (
  event: ScheduledEnvironmentalEvent,
  context: EnvironmentalEventHandlerContext,
) => Promise<void> | void;

export interface SchedulerRunOptions extends ClaimOptions {
  readonly retry?: RetryOptions;
  /** Injectable clock for deterministic tests; defaults to the current wall clock. */
  readonly nowProvider?: () => string;
}

export interface SchedulerRunSummary {
  readonly claimed: number;
  readonly completed: number;
  readonly retried: number;
  readonly deadLettered: number;
  readonly cancelled: number;
  readonly leaseLost: number;
}

/**
 * Run a bounded, sequential scheduler pass. Delivery is at-least-once: handlers
 * must be idempotent by eventId because a worker can crash after a side effect
 * but before the completion transaction commits.
 */
export async function runEnvironmentalScheduler(
  repository: EnvironmentalEventRepository,
  handler: EnvironmentalEventHandler,
  options: SchedulerRunOptions,
): Promise<SchedulerRunSummary> {
  const claimed = await claimDueEnvironmentalEvents(repository, options);
  const currentTime = (): string => {
    const value = options.nowProvider?.() ?? new Date().toISOString();
    environmentalInstantEpochMilliseconds(value);
    return value;
  };
  const summary = { claimed: claimed.length, completed: 0, retried: 0, deadLettered: 0, cancelled: 0, leaseLost: 0 };

  for (const event of claimed) {
    const leaseToken = event.leaseToken!;
    const context: EnvironmentalEventHandlerContext = {
      async isCancellationRequested() {
        const current = await repository.get(event.eventId);
        if (!current || current.status !== 'leased' || current.leaseToken !== leaseToken || current.cancelRequested === true) {
          return true;
        }
        return typeof current.leaseExpiresAtEpochMs !== 'number' ||
          current.leaseExpiresAtEpochMs <= environmentalInstantEpochMilliseconds(currentTime());
      },
    };
    try {
      if (await context.isCancellationRequested()) {
        const outcome = await completeEnvironmentalEvent(repository, event.eventId, leaseToken, currentTime());
        if (outcome === 'cancelled') summary.cancelled++;
        else if (outcome === 'lease-lost') summary.leaseLost++;
        else summary.completed++;
        continue;
      }
      await handler(event, context);
      const outcome = await completeEnvironmentalEvent(repository, event.eventId, leaseToken, currentTime());
      if (outcome === 'cancelled') summary.cancelled++;
      else if (outcome === 'lease-lost') summary.leaseLost++;
      else summary.completed++;
    } catch (error) {
      const outcome = await failEnvironmentalEvent(repository, event.eventId, leaseToken, error, currentTime(), options.retry);
      if (outcome === 'scheduled') summary.retried++;
      else if (outcome === 'dead-letter') summary.deadLettered++;
      else if (outcome === 'cancelled') summary.cancelled++;
      else summary.leaseLost++;
    }
  }
  return summary;
}
