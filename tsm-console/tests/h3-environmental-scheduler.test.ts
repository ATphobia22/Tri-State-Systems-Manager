import { beforeEach, describe, expect, it } from 'vitest';
import {
  cancelEnvironmentalEvent,
  claimDueEnvironmentalEvents,
  createEnvironmentalLeaseToken,
  completeEnvironmentalEvent,
  enqueueEnvironmentalEvent,
  failEnvironmentalEvent,
  renewEnvironmentalEventLease,
  runEnvironmentalScheduler,
  type ClaimDueInput,
  type EnvironmentalEventRepository,
  type NewEnvironmentalEvent,
  type ScheduledEnvironmentalEvent,
} from '../src/lib/h3-environmental-scheduler';

class MemoryEnvironmentalEventRepository implements EnvironmentalEventRepository {
  private readonly events = new Map<string, ScheduledEnvironmentalEvent>();

  async add(event: ScheduledEnvironmentalEvent): Promise<void> {
    if (this.events.has(event.eventId)) throw new Error('Duplicate event ID.');
    this.events.set(event.eventId, structuredClone(event));
  }

  async get(eventId: string): Promise<ScheduledEnvironmentalEvent | null> {
    const event = this.events.get(eventId);
    return event ? structuredClone(event) : null;
  }

  async update(
    eventId: string,
    change: (current: ScheduledEnvironmentalEvent) => ScheduledEnvironmentalEvent | null,
  ): Promise<ScheduledEnvironmentalEvent | null> {
    const current = this.events.get(eventId);
    if (!current) return null;
    const next = change(structuredClone(current));
    if (!next) return null;
    this.events.set(eventId, structuredClone(next));
    return structuredClone(next);
  }

  async claimDue(input: ClaimDueInput): Promise<ScheduledEnvironmentalEvent[]> {
    const due = [...this.events.values()]
      .filter((event) => typeof event.nextRunAtEpochMs === 'number' && event.nextRunAtEpochMs <= input.nowEpochMs)
      .sort((a, b) => (a.nextRunAtEpochMs! - b.nextRunAtEpochMs!) || a.eventId.localeCompare(b.eventId));
    const claimed: ScheduledEnvironmentalEvent[] = [];
    for (const current of due) {
      if (claimed.length >= input.maxEvents) break;
      if (current.status !== 'scheduled' && !(current.status === 'leased' && (current.leaseExpiresAtEpochMs ?? Infinity) <= input.nowEpochMs)) continue;
      if (current.cancelRequested) {
        const { nextRunAtEpochMs: _nextRunAt, leaseOwner: _owner, leaseToken: _token, leaseExpiresAtEpochMs: _expires, ...rest } = current;
        this.events.set(current.eventId, { ...rest, status: 'cancelled', updatedAt: input.now, cancelledAt: input.now });
        continue;
      }
      if (current.attempts >= current.maxAttempts) {
        const { nextRunAtEpochMs: _nextRunAt, leaseOwner: _owner, leaseToken: _token, leaseExpiresAtEpochMs: _expires, ...rest } = current;
        this.events.set(current.eventId, { ...rest, status: 'dead-letter', updatedAt: input.now, deadLetteredAt: input.now });
        continue;
      }
      const attempts = current.attempts + 1;
      const leaseExpiresAtEpochMs = input.nowEpochMs + input.leaseMs;
      const next: ScheduledEnvironmentalEvent = {
        ...current,
        status: 'leased',
        attempts,
        leaseOwner: input.workerId,
        leaseToken: createEnvironmentalLeaseToken(),
        leaseExpiresAtEpochMs,
        nextRunAtEpochMs: leaseExpiresAtEpochMs,
        updatedAt: input.now,
      };
      this.events.set(current.eventId, structuredClone(next));
      claimed.push(structuredClone(next));
    }
    return claimed;
  }
}

describe('persistent H3 environmental scheduler policy', () => {
  let repository: MemoryEnvironmentalEventRepository;
  const now = '2026-11-28T12:00:00Z';
  const dueEvent = (eventId: string, maxAttempts = 3): NewEnvironmentalEvent => ({
    eventId,
    kind: 'weather-refresh',
    dueAt: now,
    payload: { stationId: 'USGS-03378500', sourceClass: 'observed' },
    maxAttempts,
  });

  beforeEach(() => {
    repository = new MemoryEnvironmentalEventRepository();
  });

  it('persists an append-only event and rejects duplicate IDs', async () => {
    const created = await enqueueEnvironmentalEvent(repository, dueEvent('weather-1'), now);
    expect(created.status).toBe('scheduled');
    expect(created.attempts).toBe(0);
    await expect(enqueueEnvironmentalEvent(repository, dueEvent('weather-1'), now)).rejects.toThrow(/Duplicate/);
  });

  it('claims an event only once across concurrent workers', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('weather-2'), now);
    const [workerA, workerB] = await Promise.all([
      claimDueEnvironmentalEvents(repository, { workerId: 'tab-a', now, leaseMs: 60_000 }),
      claimDueEnvironmentalEvents(repository, { workerId: 'tab-b', now, leaseMs: 60_000 }),
    ]);
    expect(workerA.length + workerB.length).toBe(1);
    expect([...workerA, ...workerB][0].attempts).toBe(1);
  });

  it('uses unpredictable lease capabilities when worker and event IDs contain delimiters', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('y'), now);
    const first = (await claimDueEnvironmentalEvents(repository, {
      workerId: 'w:x', now, maxEvents: 1,
    }))[0];

    // The old concatenated token collided for (worker='w:x', event='y') and
    // (worker='w', event='x:y') when attempts and clock values matched.
    await enqueueEnvironmentalEvent(repository, dueEvent('x:y'), now);
    const second = (await claimDueEnvironmentalEvents(repository, {
      workerId: 'w', now, maxEvents: 1,
    }))[0];

    expect(first.leaseToken).toMatch(/^v1:[a-f0-9]{64}$/);
    expect(second.leaseToken).toMatch(/^v1:[a-f0-9]{64}$/);
    expect(first.leaseToken).not.toBe(second.leaseToken);
  });

  it('reclaims an expired lease with a new token and rejects the stale worker', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('weather-3', 3), now);
    const first = await claimDueEnvironmentalEvents(repository, { workerId: 'tab-a', now, leaseMs: 1000 });
    const secondNow = '2026-11-28T12:00:02Z';
    const second = await claimDueEnvironmentalEvents(repository, { workerId: 'tab-b', now: secondNow, leaseMs: 1000 });
    expect(first[0].leaseToken).not.toBe(second[0].leaseToken);
    expect(second[0].attempts).toBe(2);
    expect(await completeEnvironmentalEvent(repository, first[0].eventId, first[0].leaseToken!, secondNow)).toBe('lease-lost');
  });

  it('renews a live lease and prevents another worker from reclaiming it early', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('weather-lease'), now);
    const claimed = (await claimDueEnvironmentalEvents(repository, { workerId: 'worker-a', now, leaseMs: 1000 }))[0];
    expect(await renewEnvironmentalEventLease(repository, claimed.eventId, claimed.leaseToken!, '2026-11-28T12:00:00.500Z', 5000)).toBe(true);
    expect(await claimDueEnvironmentalEvents(repository, { workerId: 'worker-b', now: '2026-11-28T12:00:02Z' })).toHaveLength(0);
    expect(await completeEnvironmentalEvent(repository, claimed.eventId, claimed.leaseToken!, '2026-11-28T12:00:02Z')).toBe('completed');
  });

  it('backs off retries and dead-letters after the configured final attempt', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('weather-4', 2), now);
    const first = (await claimDueEnvironmentalEvents(repository, { workerId: 'worker', now }))[0];
    expect(await failEnvironmentalEvent(repository, first.eventId, first.leaseToken!, new Error('source timeout'), now, { baseDelayMs: 1000, maxDelayMs: 5000 })).toBe('scheduled');
    const retryAt = '2026-11-28T12:00:01Z';
    const second = (await claimDueEnvironmentalEvents(repository, { workerId: 'worker', now: retryAt }))[0];
    expect(second.attempts).toBe(2);
    expect(await failEnvironmentalEvent(repository, second.eventId, second.leaseToken!, 'source still unavailable', retryAt)).toBe('dead-letter');
    expect((await repository.get('weather-4'))?.status).toBe('dead-letter');
  });

  it('cancels queued work and cooperatively cancels an in-flight lease', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('queued'), now);
    expect(await cancelEnvironmentalEvent(repository, 'queued', now)).toBe('cancelled');
    expect(await claimDueEnvironmentalEvents(repository, { workerId: 'worker', now })).toHaveLength(0);

    await enqueueEnvironmentalEvent(repository, dueEvent('in-flight'), now);
    const claimed = (await claimDueEnvironmentalEvents(repository, { workerId: 'worker', now }))[0];
    expect(await cancelEnvironmentalEvent(repository, claimed.eventId, now)).toBe('requested');
    expect(await completeEnvironmentalEvent(repository, claimed.eventId, claimed.leaseToken!, now)).toBe('cancelled');
    expect((await repository.get('in-flight'))?.status).toBe('cancelled');
  });

  it('runs a bounded pass and records success and terminal failure separately', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('a-success'), now);
    await enqueueEnvironmentalEvent(repository, dueEvent('b-failure', 1), now);
    const summary = await runEnvironmentalScheduler(repository, async (event) => {
      if (event.eventId === 'b-failure') throw new Error('upstream unavailable');
    }, { workerId: 'worker', now, maxEvents: 2, nowProvider: () => now });
    expect(summary).toEqual({ claimed: 2, completed: 1, retried: 0, deadLettered: 1, cancelled: 0, leaseLost: 0 });
  });

  it('lets handlers observe cancellation before continuing expensive work', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('cancel-aware'), now);
    const summary = await runEnvironmentalScheduler(repository, async (event, context) => {
      await cancelEnvironmentalEvent(repository, event.eventId, now);
      expect(await context.isCancellationRequested()).toBe(true);
    }, { workerId: 'worker', now, nowProvider: () => now });
    expect(summary.cancelled).toBe(1);
    expect((await repository.get('cancel-aware'))?.status).toBe('cancelled');
  });

  it('rejects invalid completion timestamps without changing the active lease', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('invalid-completion-time'), now);
    const [claim] = await claimDueEnvironmentalEvents(repository, { workerId: 'worker', now });
    await expect(
      completeEnvironmentalEvent(repository, claim.eventId, claim.leaseToken!, '2026-11-28T12:00:02'),
    ).rejects.toThrow(/timezone-qualified ISO-8601/);
    expect((await repository.get(claim.eventId))?.status).toBe('leased');
  });

  it('rejects completion and failure after lease expiry before another worker reclaims the event', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('expired-lease'), now);
    const [claim] = await claimDueEnvironmentalEvents(repository, { workerId: 'worker-a', now, leaseMs: 1000 });
    const expiredNow = '2026-11-28T12:00:02Z';
    expect(await completeEnvironmentalEvent(repository, claim.eventId, claim.leaseToken!, expiredNow)).toBe('lease-lost');
    expect(await failEnvironmentalEvent(repository, claim.eventId, claim.leaseToken!, new Error('late failure'), expiredNow)).toBe('lease-lost');
    const [reclaimed] = await claimDueEnvironmentalEvents(repository, { workerId: 'worker-b', now: expiredNow, leaseMs: 1000 });
    expect(reclaimed.leaseToken).not.toBe(claim.leaseToken);
    expect(reclaimed.attempts).toBe(2);
  });

  it('uses the current clock after handler work and refuses an expired lease', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('long-running-handler'), now);
    const clockValues = [now, '2026-11-28T12:00:02Z'];
    const summary = await runEnvironmentalScheduler(repository, async () => undefined, {
      workerId: 'worker',
      now,
      leaseMs: 1000,
      nowProvider: () => clockValues.shift() ?? '2026-11-28T12:00:02Z',
    });
    expect(summary).toEqual({ claimed: 1, completed: 0, retried: 0, deadLettered: 0, cancelled: 0, leaseLost: 1 });
    expect((await repository.get('long-running-handler'))?.status).toBe('leased');
  });

  it('does not retry a handler failure after its lease expires', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('expired-handler-failure'), now);
    const clockValues = [now, '2026-11-28T12:00:02Z'];
    const summary = await runEnvironmentalScheduler(repository, async () => {
      throw new Error('late handler failure');
    }, {
      workerId: 'worker',
      now,
      leaseMs: 1000,
      nowProvider: () => clockValues.shift() ?? '2026-11-28T12:00:02Z',
    });
    expect(summary).toEqual({ claimed: 1, completed: 0, retried: 0, deadLettered: 0, cancelled: 0, leaseLost: 1 });
    expect((await repository.get('expired-handler-failure'))?.status).toBe('leased');
  });

  it('rejects invalid timestamps, payload values, H3 identities and scheduler limits', async () => {
    await expect(enqueueEnvironmentalEvent(repository, { ...dueEvent('bad-time'), dueAt: '2026-11-28T12:00:00' }, now)).rejects.toThrow(/ISO-8601/);
    await expect(enqueueEnvironmentalEvent(repository, { ...dueEvent('bad-payload'), payload: { temperature: Number.NaN } }, now)).rejects.toThrow(/payload/);
    await expect(enqueueEnvironmentalEvent(repository, { ...dueEvent('bad-cell'), cellId: 'not-h3' }, now)).rejects.toThrow(/H3/);
    await expect(claimDueEnvironmentalEvents(repository, { workerId: 'worker', now, maxEvents: 0 })).rejects.toThrow(/maxEvents/);
  });
  it('redacts credential-bearing URL parameters and bearer values before persisting scheduler errors', async () => {
    await enqueueEnvironmentalEvent(repository, dueEvent('redact-secrets'), now);
    const [claim] = await claimDueEnvironmentalEvents(repository, { workerId: 'worker', now });
    const message = [
      'request failed https://example.invalid/feed?access_token=secret-access',
      '&api_key=secret-api&client-secret=secret-client&X-Amz-Signature=secret-aws',
      '&aws_secret_access_key=secret-aws-key&session_id=secret-session&jwt=secret-jwt',
      '&key=secret-key&api%5Fkey=secret-encoded&station=USGS-03378500',
      ' Authorization: Bearer secret-bearer X-API-Key: secret-header',
    ].join('');
    await failEnvironmentalEvent(repository, claim.eventId, claim.leaseToken!, new Error(message), now);
    const stored = (await repository.get(claim.eventId))?.lastError ?? '';
    for (const secret of [
      'secret-access', 'secret-api', 'secret-client', 'secret-aws', 'secret-aws-key',
      'secret-session', 'secret-jwt', 'secret-key', 'secret-encoded', 'secret-bearer', 'secret-header',
    ]) {
      expect(stored).not.toContain(secret);
    }
    expect(stored).toContain('station=USGS-03378500');
  });

});
