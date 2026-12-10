import {
  ENVIRONMENTAL_JOURNAL_DB_VERSION,
  openEnvironmentalJournal,
} from '../../src/lib/h3-environmental-journal';
import {
  cancelEnvironmentalEvent,
  claimDueEnvironmentalEvents,
  completeEnvironmentalEvent,
  createIndexedDbEnvironmentalEventRepository,
  enqueueEnvironmentalEvent,
} from '../../src/lib/h3-environmental-scheduler';

function transactionComplete(transaction: IDBTransaction): Promise<void> {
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

function openLegacyJournalV2(factory: IDBFactory, name: string): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = factory.open(name, 2);
    request.onupgradeneeded = () => {
      const db = request.result;
      const records = db.createObjectStore('records', { keyPath: 'recordId' });
      records.createIndex('cellId', 'cellId', { unique: false });
      records.createIndex('recordedAt', 'recordedAt', { unique: false });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error('Unable to open v2 fixture database.'));
  });
}

function deleteDatabase(factory: IDBFactory, name: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const request = factory.deleteDatabase(name);
    request.onsuccess = () => resolve();
    request.onerror = () => reject(request.error ?? new Error('Unable to delete IndexedDB fixture.'));
    request.onblocked = () => reject(new Error('IndexedDB fixture deletion is blocked by an open connection.'));
  });
}

describe('H3 environmental journal IndexedDB integration', () => {
  let databaseName: string;
  let connections: IDBDatabase[] = [];
  const now = '2026-11-28T12:00:00Z';

  beforeEach(() => {
    databaseName = `tsm-h3-indexeddb-${Date.now()}-${Math.random().toString(16).slice(2)}`;
    connections = [];
  });

  afterEach(async () => {
    for (const db of connections) db.close();
    connections = [];
    await deleteDatabase(indexedDB, databaseName);
  });

  it('upgrades a legacy v2 journal without losing records and creates the durable event store', async () => {
    const legacy = await openLegacyJournalV2(indexedDB, databaseName);
    const write = legacy.transaction('records', 'readwrite');
    const done = transactionComplete(write);
    write.objectStore('records').add({
      recordId: 'legacy-record-1',
      cellId: '8928308280fffff',
      recordedAt: now,
      kind: 'weather',
      evidenceClass: 'simulated',
      values: { fixtureOnly: true },
    });
    await done;
    legacy.close();

    const db = await openEnvironmentalJournal(indexedDB, databaseName);
    connections.push(db);
    expect(db.version).to.equal(ENVIRONMENTAL_JOURNAL_DB_VERSION);
    expect(db.version).to.equal(4);
    expect(db.objectStoreNames.contains('records')).to.equal(true);
    expect(db.objectStoreNames.contains('scheduledEvents')).to.equal(true);
    expect(db.objectStoreNames.contains('saves')).to.equal(true);

    const read = db.transaction('records', 'readonly');
    const record = await requestValue(read.objectStore('records').get('legacy-record-1'));
    await transactionComplete(read);
    expect(record.recordId).to.equal('legacy-record-1');
    expect(record.values.fixtureOnly).to.equal(true);
  });

  it('serializes cross-connection claims and persists cancellation across reopen', async () => {
    const dbA = await openEnvironmentalJournal(indexedDB, databaseName);
    const dbB = await openEnvironmentalJournal(indexedDB, databaseName);
    connections.push(dbA, dbB);
    const repoA = createIndexedDbEnvironmentalEventRepository(dbA);
    const repoB = createIndexedDbEnvironmentalEventRepository(dbB);

    await enqueueEnvironmentalEvent(repoA, {
      eventId: 'cross-tab-weather-refresh',
      kind: 'weather-refresh',
      cellId: '8928308280fffff',
      dueAt: now,
      payload: { stationId: 'USGS-03378500', evidenceClass: 'observed' },
      maxAttempts: 2,
    }, now);

    const [workerA, workerB] = await Promise.all([
      claimDueEnvironmentalEvents(repoA, { workerId: 'tab-a', now, leaseMs: 60_000 }),
      claimDueEnvironmentalEvents(repoB, { workerId: 'tab-b', now, leaseMs: 60_000 }),
    ]);
    expect(workerA.length + workerB.length).to.equal(1);
    const claim = [...workerA, ...workerB][0];
    expect(claim.attempts).to.equal(1);

    expect(await cancelEnvironmentalEvent(repoB, claim.eventId, now)).to.equal('requested');
    expect(await completeEnvironmentalEvent(repoA, claim.eventId, claim.leaseToken!, now)).to.equal('cancelled');

    dbA.close();
    dbB.close();
    const reopened = await openEnvironmentalJournal(indexedDB, databaseName);
    connections.push(reopened);
    const persisted = await createIndexedDbEnvironmentalEventRepository(reopened).get(claim.eventId);
    expect(persisted?.status).to.equal('cancelled');
  });
});
