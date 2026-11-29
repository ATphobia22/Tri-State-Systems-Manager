import { loadOrMigrateEnvironmentalSave, openEnvironmentalJournal, readEnvironmentalSave } from '../../src/lib/h3-environmental-journal';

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
