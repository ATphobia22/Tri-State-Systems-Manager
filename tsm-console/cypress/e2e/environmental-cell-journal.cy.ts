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
