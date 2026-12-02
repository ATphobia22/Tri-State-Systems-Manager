function setRangeValue(selector: string, value: number): void {
  cy.get(selector).then(($input) => {
    const input = $input[0] as HTMLInputElement;
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set;
    if (!setter) throw new Error('Native input value setter is unavailable');
    setter.call(input, String(value));
    input.dispatchEvent(new Event('input', { bubbles: true }));
    input.dispatchEvent(new Event('change', { bubbles: true }));
  });
}

describe('Production Cesium WebGL2 time and regional travel', () => {
  it('requires WebGL2 and applies date and scene-time controls to the live scene clock', () => {
    cy.viewport(1440, 1000);
    cy.visit('/cesium/');
    cy.get('[data-testid="cesium-webgl2-status"]', { timeout: 60000 })
      .should('have.attr', 'data-state', 'ready')
      .and('contain.text', 'WebGL2 ready');

    cy.get('[data-testid="cesium-tools-toggle"]').click();
    cy.contains('summary', 'Lighting').click();
    setRangeValue('#cesium-light', 8);
    cy.get('[data-testid="cesium-time-sync"]', { timeout: 15000 }).should(($status) => {
      expect($status.attr('data-synced')).to.equal('true');
      expect($status.attr('data-time')).to.match(/T08:00$/);
    });

    cy.contains('summary', 'April 2025 river replay').click();
    cy.get('[data-testid="cesium-time-sync"]').invoke('attr', 'data-time').then((before) => {
      setRangeValue('#cesium-day', 1);
      cy.get('[data-testid="cesium-time-sync"]').should(($status) => {
        expect($status.attr('data-time')).not.to.equal(before);
        expect($status.attr('data-time')).to.match(/T08:00$/);
      });
    });
    cy.screenshot('cesium-webgl2-time-control');
  });

  it('travels between regional locations on the deployed cinematic experience', () => {
    cy.viewport(1440, 1000);
    cy.visit('/cinematic-engineering/');
    cy.get('[data-testid="engineering-renderer-toggle"]').click();
    cy.get('[data-testid="cesium-webgl2-status"]', { timeout: 60000 })
      .should('have.attr', 'data-state', 'ready')
      .and('contain.text', 'WebGL2 ready');
    cy.get('[data-testid="cesium-tools-toggle"]').click();
    cy.get('[data-testid="cesium-region-travel"]').select('1');
    cy.get('[data-testid="cesium-travel-status"]', { timeout: 30000 })
      .should('have.attr', 'data-state', 'arrived');
    cy.get('[data-testid="cesium-region-travel"]').should('have.value', '1');
    cy.get('[data-testid="cesium-current-place"]').should('not.be.empty');
    cy.screenshot('cinematic-experience-cesium-region-travel');
  });
});
