describe('Production browser audio playback', () => {
  it('serves, plays, advances and pauses the original playlist after a user gesture', () => {
    cy.request({ url: 'audio/monster-down.mp3', encoding: 'binary' }).then((response) => {
      expect(response.status).to.equal(200);
      expect(response.headers['content-type']).to.match(/audio\/mpeg/i);
      expect(response.body.length).to.be.greaterThan(128);
    });

    cy.visit('cesium/');
    cy.get('[aria-label="Background music"]').should('be.visible');
    cy.get('button[aria-label="Expand music controls"]').click();
    cy.get('button[aria-label="Play background music"]').click();

    cy.get('[data-testid="background-music-status"]', { timeout: 15000 })
      .should('have.attr', 'data-state', 'playing');
    cy.get('[data-testid="background-music-audio"]', { timeout: 15000 }).should(($audio) => {
      const audio = $audio[0] as HTMLAudioElement;
      expect(audio.paused).to.equal(false);
      expect(audio.currentTime).to.be.greaterThan(0);
      expect(audio.muted).to.equal(false);
      expect(audio.volume).to.be.greaterThan(0);
      expect(audio.currentSrc).to.include('monster-down.mp3');
    });

    cy.get('button[aria-label="Next track"]').click();
    cy.get('[data-testid="background-music-track"]', { timeout: 15000 }).should('contain.text', 'Get It Out The Mud');
    cy.get('[data-testid="background-music-audio"]', { timeout: 15000 }).should(($audio) => {
      const audio = $audio[0] as HTMLAudioElement;
      expect(audio.paused).to.equal(false);
      expect(audio.currentSrc).to.include('get-it-out-the-mud.mp3');
    });
    cy.get('[data-testid="background-music-status"]', { timeout: 15000 }).should('have.attr', 'data-state', 'playing');

    cy.get('button[aria-label="Pause background music"]').click();
    cy.get('[data-testid="background-music-status"]').should('have.attr', 'data-state', 'paused');
    cy.get('[data-testid="background-music-audio"]').should(($audio) => {
      expect(($audio[0] as HTMLAudioElement).paused).to.equal(true);
    });
  });
});
