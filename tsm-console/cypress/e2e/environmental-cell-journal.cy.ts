import { loadOrMigrateEnvironmentalSave, openEnvironmentalJournal, readCellJournalPage, readEnvironmentalSave } from '../../src/lib/h3-environmental-journal';

describe('local H3 environmental cell journal', () => {
  it('saves a user-reported visit and reloads it from IndexedDB', () => {
    const note = 'Cypress visit ' + Date.now() + ': river access inspected; no measurements recorded.';

    cy.visit('/river-watch');
    cy.get('[data-testid="environmental-cell-storage-status"]').should('contain', 'ready');
    cy.get('[data-testid="environmental-cell-latitude"]').clear().type('38.15');
    cy.get('[data-testid="environmental-cell-longitude"]').clear().type('-87.89');
    cy.get('[data-testid="environmental-cell-resolution"]').select('9');
    cy.get('[data-testid="environmental-cell-kind"]').select('visitation');
    cy.get('[data-testid="environmental-cell-note"]').type(note);
    cy.get('[data-testid="environmental-cell-save"]').click();

    cy.get('[data-testid="environmental-cell-status"]').should('contain', 'Saved locally');
    cy.get('[data-testid="environmental-cell-entry"]').should('contain', note);

    cy.reload();
    cy.get('[data-testid="environmental-cell-storage-status"]').should('contain', 'ready');
    cy.get('[data-testid="environmental-cell-latitude"]').clear().type('38.15');
    cy.get('[data-testid="environmental-cell-longitude"]').clear().type('-87.89');
    cy.get('[data-testid="environmental-cell-resolution"]').select('9');
    cy.get('[data-testid="environmental-cell-load"]').click();
    cy.get('[data-testid="environmental-cell-entry"]').should('contain', note);
  });
});


describe('IndexedDB legacy save migration', () => {
  it('persists a payload migration when the existing envelope already claims the current version', () => {
    const databaseName = 'tsm-save-envelope-mismatch-' + Date.now();

    cy.window().then(async (win) => {
      const db = await openEnvironmentalJournal(win.indexedDB, databaseName);
      try {
        const transaction = db.transaction('saves', 'readwrite');
        const complete = new Promise<void>((resolve, reject) => {
          transaction.oncomplete = () => resolve();
          transaction.onerror = () => reject(transaction.error ?? new Error('Envelope fixture write failed.'));
          transaction.onabort = () => reject(transaction.error ?? new Error('Envelope fixture write aborted.'));
        });
        transaction.objectStore('saves').add({
          saveId: 'mismatched-envelope',
          schemaVersion: 2,
          migratedAt: '2026-11-28T12:00:00.000Z',
          payload: {
            schemaVersion: 1,
            visited: true,
            cellHistory: 'opaque-legacy-history-v1',
          },
        });
        await complete;

        const migrated = await loadOrMigrateEnvironmentalSave(db, 'mismatched-envelope');
        expect(migrated?.schemaVersion).to.equal(2);
        expect(migrated?.migration).to.deep.equal({
          from: 1,
          to: 2,
          preservesLegacyPayload: true,
        });
        expect(await readEnvironmentalSave(db, 'mismatched-envelope')).to.deep.equal(migrated);
      } finally {
        db.close();
      }

      await new Promise<void>((resolve, reject) => {
        const deletion = win.indexedDB.deleteDatabase(databaseName);
        deletion.onsuccess = () => resolve();
        deletion.onerror = () => reject(deletion.error ?? new Error('Unable to remove mismatched-envelope database.'));
        deletion.onblocked = () => reject(new Error('Mismatched-envelope database deletion was blocked.'));
      });
    });
  });

  it('imports a legacy save once, preserves opaque history, and reloads the migrated v2 payload', () => {
    const databaseName = 'tsm-save-migration-' + Date.now();
    const legacySave = {
      visited: true,
      cellHistory: 'opaque-legacy-history-v1',
      unrelatedState: { selectedLayer: 'terrain' },
    };

    cy.window().then(async (win) => {
      const db = await openEnvironmentalJournal(win.indexedDB, databaseName);
      try {
        const first = await loadOrMigrateEnvironmentalSave(db, 'posey-local-save', legacySave);
        expect(first?.schemaVersion).to.equal(2);
        expect(first?.cellHistory).to.equal('opaque-legacy-history-v1');
        expect(first?.unrelatedState).to.deep.equal({ selectedLayer: 'terrain' });

        // A second import with different legacy bytes must not overwrite the
        // already persisted human save.
        const second = await loadOrMigrateEnvironmentalSave(db, 'posey-local-save', {
          visited: false,
          cellHistory: [],
        });
        expect(second).to.deep.equal(first);
        expect(await readEnvironmentalSave(db, 'posey-local-save')).to.deep.equal(first);
      } finally {
        db.close();
      }

      await new Promise<void>((resolve, reject) => {
        const deletion = win.indexedDB.deleteDatabase(databaseName);
        deletion.onsuccess = () => resolve();
        deletion.onerror = () => reject(deletion.error ?? new Error('Unable to remove Cypress migration database.'));
        deletion.onblocked = () => reject(new Error('Cypress migration database deletion was blocked.'));
      });
    });
  });
});


describe('bounded H3 environmental journal pagination', () => {
  it('returns newest-first pages by absolute instant and stable record ID without gaps or duplicates', () => {
    const databaseName = 'tsm-journal-pagination-' + Date.now();

    cy.window().then(async (win) => {
      const db = await openEnvironmentalJournal(win.indexedDB, databaseName);
      const cellId = '8928308280fffff';
      try {
        const transaction = db.transaction('records', 'readwrite');
        const complete = new Promise<void>((resolve, reject) => {
          transaction.oncomplete = () => resolve();
          transaction.onerror = () => reject(transaction.error ?? new Error('Pagination fixture write failed.'));
          transaction.onabort = () => reject(transaction.error ?? new Error('Pagination fixture write aborted.'));
        });
        const store = transaction.objectStore('records');
        for (let index = 0; index < 205; index += 1) {
          store.add({
            recordId: 'bounded-' + String(index).padStart(3, '0'),
            cellId,
            recordedAt: index % 2 === 0
              ? '2026-01-01T00:00:00Z'
              : '2025-12-31T18:00:00-06:00',
            kind: 'environment',
            evidenceClass: 'simulated',
            values: { fixtureSequence: index },
          });
        }
        await complete;

        const expectedIds = (start: number, end: number) =>
          Array.from({ length: end - start + 1 }, (_, offset) =>
            'bounded-' + String(start + offset).padStart(3, '0'));

        const first = await readCellJournalPage(db, cellId, 100);
        expect(first.items.map((record) => record.recordId)).to.deep.equal(expectedIds(105, 204).reverse());
        expect(first.nextCursor?.recordId).to.equal('bounded-105');
        expect(first.hasMore).to.equal(true);
        expect(first.nextCursor).not.to.equal(null);

        const second = await readCellJournalPage(db, cellId, 100, first.nextCursor!);
        expect(second.items.map((record) => record.recordId)).to.deep.equal(expectedIds(5, 104).reverse());
        expect(second.nextCursor?.recordId).to.equal('bounded-005');
        expect(second.hasMore).to.equal(true);
        expect(second.nextCursor).not.to.equal(null);

        const third = await readCellJournalPage(db, cellId, 100, second.nextCursor!);
        expect(third.items.map((record) => record.recordId)).to.deep.equal(expectedIds(0, 4).reverse());
        expect(third.hasMore).to.equal(false);
        expect(third.nextCursor).to.equal(null);

        const allIds = [...first.items, ...second.items, ...third.items]
          .map((record) => record.recordId)
          .sort();
        expect(allIds).to.deep.equal(expectedIds(0, 204));
      } finally {
        db.close();
        await new Promise<void>((resolve, reject) => {
          const deletion = win.indexedDB.deleteDatabase(databaseName);
          deletion.onsuccess = () => resolve();
          deletion.onerror = () => reject(deletion.error ?? new Error('Unable to remove pagination fixture database.'));
          deletion.onblocked = () => reject(new Error('Pagination fixture database deletion was blocked.'));
        });
      }
    });
  });
});
