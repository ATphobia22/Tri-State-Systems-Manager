describe('Public 4D workstation production boot', () => {
  beforeEach(() => {
    cy.viewport(1280, 900);
  });

  it('starts the complete workstation from the public Pages root without sign-in', () => {
    cy.visit('./');
    cy.location('pathname').should('include', '/workstation');
    cy.get('[data-testid="tsm-workstation-root"]', { timeout: 30000 }).should('be.visible');
    cy.contains('h1', 'Tri-State 4D Workstation').should('be.visible');
    cy.get('[data-testid="tsm-workstation-map"] canvas.maplibregl-canvas', { timeout: 30000 }).should('be.visible');
    cy.get('[data-testid="tsm-workstation-map-status"]', { timeout: 30000 }).should(($status) => {
      expect($status.text()).to.match(/Map style initialized|Neutral map fallback loaded/);
      expect($status.text()).not.to.match(/Worker failed|Map initialization warning/);
    });
    cy.contains('TSM Console Sign-In').should('not.exist');
    cy.contains('Eight-county engineering scope').should('be.visible');
    cy.get('[data-testid="tsm-workstation-mesh-toggle"]').should('not.be.checked');
    cy.get('#tsm-workstation-scene-hour').should('have.value', '17').then(($input) => {
      const input = $input[0] as HTMLInputElement;
      const valueSetter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set;
      valueSetter?.call(input, '21');
      input.dispatchEvent(new Event('input', { bubbles: true }));
      input.dispatchEvent(new Event('change', { bubbles: true }));
    });
    cy.contains('label', 'Scene lighting time').should('contain.text', '21:00');
    cy.contains('a', 'Official monitoring location and fallback', { timeout: 15000 })
      .should('have.attr', 'href')
      .and('match', /^https:\/\/waterdata\.usgs\.gov\/monitoring-location\/USGS-[0-9]{8}\/$/);
    cy.contains('Release evidence').should('be.visible');
    cy.get('.tsm-release-count', { timeout: 30000 }).should('be.visible');
    cy.contains('SHA-256 sidecar matched', { timeout: 30000 }).should('be.visible');
    cy.contains('Published tileset bytes match the SHA-256 in the build receipt.', { timeout: 30000 }).should('be.visible');
  });

  it('resizes the MapLibre canvas when the viewport changes', () => {
    cy.visit('workstation/');
    cy.get('[data-testid="tsm-workstation-map"] canvas.maplibregl-canvas', { timeout: 30000 }).should('be.visible');
    cy.get('[data-testid="tsm-workstation-map-status"]', { timeout: 30000 }).should(($status) => {
      expect($status.text()).to.match(/Map style initialized|Neutral map fallback loaded/);
    });
    cy.get('[data-testid="tsm-workstation-map"] canvas.maplibregl-canvas').should(($canvas) => {
      expect(($canvas[0] as HTMLCanvasElement).width).to.be.greaterThan(0);
    });
    cy.get('[data-testid="tsm-workstation-map"] canvas.maplibregl-canvas').then(($canvas) => {
      const before = ($canvas[0] as HTMLCanvasElement).width;
      cy.viewport(760, 900);
      cy.get('[data-testid="tsm-workstation-map"] canvas.maplibregl-canvas').should(($resized) => {
        expect(($resized[0] as HTMLCanvasElement).width).not.to.equal(before);
      });
    });
  });

  it('calculates a user-entered SCS event without hidden defaults', () => {
    cy.visit('workstation/');
    cy.get('[data-testid="runoff-curve-number"]').type('80');
    cy.get('[data-testid="runoff-area"]').type('1');
    cy.get('[data-testid="runoff-rainfall"]').type('3');
    cy.get('[data-testid="runoff-duration"]').type('3');
    cy.get('[data-testid="runoff-calculate"]').click();
    cy.get('[data-testid="runoff-result"]').should('contain.text', '1.250 in');
    cy.get('[data-testid="runoff-result"]').should('contain.text', 'MODELED · DERIVED');
  });

  it('renders the eight-county boundary layer deterministically from browser fixtures', () => {
    const geoids = ['18129', '18163', '18051', '18173', '17193', '17059', '21101', '21225'];
    const received = new Set<string>();
    cy.intercept({ method: 'GET', url: '**/TIGERweb/tigerWMS_ACS2026/MapServer/82/query*' }, (request) => {
      const params = new URL(request.url).searchParams;
      const match = params.get('where')?.match(/GEOID='([0-9]{5})'/);
      expect(params.get('outSR')).to.equal('4326');
      expect(params.get('f')).to.equal('geojson');
      expect(params.get('returnGeometry')).to.equal('true');
      expect(params.get('outFields')).to.equal('*');
      expect(match?.[1]).to.be.oneOf(geoids);
      const geoid = match![1];
      received.add(geoid);
      request.reply({
        statusCode: 200,
        body: {
          type: 'FeatureCollection',
          features: [{
            type: 'Feature',
            id: geoid,
            properties: { GEOID: geoid, NAME: 'Deterministic county fixture ' + geoid },
            geometry: {
              type: 'Polygon',
              coordinates: [[
                [-88.2, 37.5], [-87.8, 37.5], [-87.8, 38.0],
                [-88.2, 38.0], [-88.2, 37.5],
              ]],
            },
          }],
        },
      });
    }).as('countyBoundaryFixture');

    cy.visit('workstation/');
    cy.get('@countyBoundaryFixture.all').should('have.length', 0);
    cy.contains('button', 'Load exact eight-county boundaries').click();

    for (let i = 0; i < geoids.length; i += 1) {
      cy.wait('@countyBoundaryFixture', { requestTimeout: 15000 }).then((interception) => {
        expect(interception.response?.statusCode).to.equal(200);
        expect(interception.response?.body?.type).to.equal('FeatureCollection');
        expect(interception.response?.body?.features).to.have.length(1);
        expect(interception.response?.body?.features[0]?.geometry?.type).to.equal('Polygon');
      });
    }
    cy.then(() => {
      expect([...received].sort(), 'eight distinct requested county GEOIDs').to.deep.equal([...geoids].sort());
    });
    cy.get('[data-testid="tsm-workstation-boundary-status"]', { timeout: 30000 })
      .should('contain.text', '8/8 exact county polygons');
    cy.get('[data-testid="tsm-workstation-map"] canvas.maplibregl-canvas')
      .should('be.visible')
      .and(($canvas) => expect(($canvas[0] as HTMLCanvasElement).width).to.be.greaterThan(0));
  });});
