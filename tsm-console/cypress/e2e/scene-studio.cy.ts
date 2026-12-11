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

describe('Scene Studio production browser acceptance', () => {
  it('loads the WGS84 3D Tiles preview and adjusts its GPU cache budget without remounting', () => {
    cy.viewport(1440, 1000);
    cy.visit('scene-studio/');
    cy.contains('h1', 'Scene Studio').should('be.visible');

    cy.get('[data-testid="babylon-scene-canvas"]', { timeout: 90000 })
      .scrollIntoView()
      .should('have.attr', 'data-webgl-version', '2');
    cy.get('[data-testid="babylon-tiles-status"]', { timeout: 90000 })
      .should('have.attr', 'data-region-loaded', 'true');
    cy.get('[data-testid="babylon-tiles-status"]', { timeout: 30000 }).should(($status) => {
      expect(Number($status.attr('data-cached-tiles') ?? '0')).to.be.greaterThan(0);
    });

    cy.get('[data-testid="babylon-scene-canvas"]').then(($canvas) => {
      const originalCanvas = $canvas[0];
      setRangeValue('#tsm-babylon-gpu-budget', 768);
      cy.get('#tsm-babylon-gpu-budget').should('have.value', '768');
      cy.get('[data-testid="babylon-tiles-status"]').should('have.attr', 'data-cache-limit-mib', '461');
      cy.get('[data-testid="babylon-scene-canvas"]').should(($current) => {
        expect($current[0]).to.equal(originalCanvas);
      });
      cy.get('[data-testid="babylon-tiles-status"]').should(($status) => {
        expect(Number($status.attr('data-cached-tiles') ?? '0')).to.be.greaterThan(0);
      });
    });
  });

  it('opens the Experiences hub and all three existing experience links', () => {
    cy.visit('experiences/');
    cy.contains('h1', 'Experiences').should('be.visible');
    cy.get('a[href$="/experience/living-river"]').should('be.visible');
    cy.get('a[href$="/experience/scenario-sandbox"]').should('be.visible');
    cy.get('a[href$="/experience/evidence-storyboard"]').should('be.visible');
  });
});
