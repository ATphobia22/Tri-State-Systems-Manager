describe('Production Cesium WebGL2 time and region travel', () => {
  it('requires WebGL2, applies scene time controls and completes a regional camera flight', () => {
    cy.viewport(1440, 1000);
    cy.visit('/cesium/');
    cy.get('[data-testid="cesium-webgl2-status"]', { timeout: 60000 })
      .should('have.attr', 'data-state', 'ready')
      .and('contain.text', 'WebGL2 ready');

    cy.get('[data-testid="cesium-tools-toggle"]').click();
    cy.contains('summary', 'Lighting').click();
    cy.get('#cesium-light').invoke('val', '8').trigger('input').trigger('change');
    cy.get('[data-testid="cesium-time-sync"]', { timeout: 15000 }).should(($status) => {
      expect($status.attr('data-synced')).to.equal('true');
      expect($status.attr('data-time')).to.match(/T08:00$/);
    });

    cy.contains('summary', 'April 2025 river replay').click();
    cy.get('[data-testid="cesium-time-sync"]').invoke('attr', 'data-time').then((before) => {
      cy.get('#cesium-day').invoke('val', '1').trigger('input').trigger('change');
      cy.get('[data-testid="cesium-time-sync"]').should(($status) => {
        expect($status.attr('data-time')).not.to.equal(before);
        expect($status.attr('data-time')).to.match(/T08:00$/);
      });
    });

    cy.get('[data-testid="cesium-region-travel"]').select('1');
    cy.get('[data-testid="cesium-travel-status"]', { timeout: 30000 })
      .should('have.attr', 'data-state', 'arrived');
    cy.get('[data-testid="cesium-region-travel"]').should('have.value', '1');
    cy.get('[data-testid="cesium-current-place"]').should('not.be.empty');
    cy.screenshot('cesium-webgl2-time-control-and-region-travel');
  });
});
