import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash, createSign, generateKeyPairSync } from 'node:crypto';
import http from 'node:http';
import { authenticateRequest, requireAuthenticatedSubject, requireRoles, resetJwksCacheForTests, verifyIdToken } from './oidc-auth.mjs';
import { setSessionCookie } from './session-cookie.mjs';
import { bootstrapOidc } from './oidc-bootstrap.mjs';

function b64(value) { return Buffer.from(typeof value === 'string' ? value : JSON.stringify(value)).toString('base64url'); }

test('OIDC verifier validates signature, issuer, audience, expiry and roles', async () => {
  const { publicKey, privateKey } = generateKeyPairSync('rsa', { modulusLength: 2048 });
  const jwk = publicKey.export({ format: 'jwk' });
  const kid = createHash('sha256').update(JSON.stringify(jwk)).digest('hex').slice(0, 16);
  const now = Math.floor(Date.now() / 1000);
  const issuer = 'http://127.0.0.1:19877/realms/tsm';
  const audience = 'tsm-console';
  const server = http.createServer((req, res) => {
    if (req.url !== '/jwks') return res.writeHead(404).end();
    res.setHeader('content-type', 'application/json');
    res.end(JSON.stringify({ keys: [{ ...jwk, kid, alg: 'RS256', use: 'sig' }] }));
  });
  await new Promise((resolve) => server.listen(19877, '127.0.0.1', resolve));
  try {
    process.env.OIDC_ISSUER = issuer;
    process.env.OIDC_AUDIENCE = audience;
    process.env.OIDC_JWKS_URL = 'http://127.0.0.1:19877/jwks';
    process.env.TSM_AUTH_MODE = 'required';
    resetJwksCacheForTests();

    const header = { alg: 'RS256', typ: 'JWT', kid };
    const payload = { iss: issuer, aud: audience, sub: 'reviewer-123', exp: now + 300, iat: now, realm_access: { roles: ['tsm-reviewer'] } };
    const signingInput = b64(header) + '.' + b64(payload);
    const signer = createSign('RSA-SHA256');
    signer.update(signingInput);
    signer.end();
    const token = signingInput + '.' + signer.sign(privateKey).toString('base64url');

    const nonce = 'test-nonce-1234567890';
    const idHeader = { alg: 'RS256', typ: 'JWT', kid };
    const idPayload = { iss: issuer, aud: 'tsm-console-bff', azp: 'tsm-console-bff', sub: 'reviewer-123', exp: now + 300, iat: now, nonce };
    const idInput = b64(idHeader) + '.' + b64(idPayload);
    const idSigner = createSign('RSA-SHA256'); idSigner.update(idInput); idSigner.end();
    const idToken = idInput + '.' + idSigner.sign(privateKey).toString('base64url');
    const idClaims = await verifyIdToken(idToken, { issuer, clientId: 'tsm-console-bff', audience, jwksUrl: 'http://127.0.0.1:19877/jwks' }, nonce);
    assert.equal(idClaims.nonce, nonce);
    await assert.rejects(() => verifyIdToken(idToken, { issuer, clientId: 'tsm-console-bff', audience, jwksUrl: 'http://127.0.0.1:19877/jwks' }, 'wrong-nonce'), /nonce mismatch/);

    const auth = await authenticateRequest({ headers: { authorization: 'Bearer ' + token } });
    assert.equal(auth.subject, 'reviewer-123');
    assert.deepEqual(auth.roles, ['tsm-reviewer']);
    requireRoles(auth, 'tsm-reviewer');
    requireAuthenticatedSubject(auth, 'reviewer-123');

    const cognitoPayload = { iss: issuer, aud: audience, sub: 'cognito-operator-456', exp: now + 300, iat: now, 'cognito:groups': ['tsm-operator'] };
    const cognitoInput = b64(header) + '.' + b64(cognitoPayload);
    const cognitoSigner = createSign('RSA-SHA256'); cognitoSigner.update(cognitoInput); cognitoSigner.end();
    const cognitoToken = cognitoInput + '.' + cognitoSigner.sign(privateKey).toString('base64url');
    const cognitoAuth = await authenticateRequest({ headers: { authorization: 'Bearer ' + cognitoToken } });
    assert.equal(cognitoAuth.subject, 'cognito-operator-456');
    assert.deepEqual(cognitoAuth.roles, ['tsm-operator']);
    requireRoles(cognitoAuth, 'tsm-operator');
    assert.throws(() => requireAuthenticatedSubject(auth, 'another-user'), /does not match/);

    process.env.TSM_SESSION_SECRET = 'test-session-secret-with-at-least-32-characters';
    const cookieResponse = { setHeader(name, value) { this[name] = value; }, getHeader(name) { return this[name]; } };
    setSessionCookie(cookieResponse, { accessToken: token, subject: auth.subject, roles: auth.roles, expiresAt: Date.now() + 300000 }, 300);
    const cookieHeader = Array.isArray(cookieResponse['Set-Cookie']) ? cookieResponse['Set-Cookie'][0] : cookieResponse['Set-Cookie'];
    const cookie = cookieHeader.split(';', 1)[0];
    const cookieAuth = await authenticateRequest({ headers: { cookie } });
    assert.equal(cookieAuth.browserSession, true);
    assert.equal(cookieAuth.subject, 'reviewer-123');

    const badParts = token.split('.'); badParts[2] = (badParts[2][0] === 'A' ? 'B' : 'A') + badParts[2].slice(1); const badToken = badParts.join('.');
    await assert.rejects(() => authenticateRequest({ headers: { authorization: 'Bearer ' + badToken } }), /signature is invalid/);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    delete process.env.OIDC_ISSUER;
    delete process.env.OIDC_AUDIENCE;
    delete process.env.OIDC_JWKS_URL;
    delete process.env.TSM_AUTH_MODE;
    delete process.env.TSM_SESSION_SECRET;
    resetJwksCacheForTests();
  }
});

test('OIDC verifier fails closed when required configuration is missing', async () => {
  delete process.env.OIDC_ISSUER;
  delete process.env.OIDC_AUDIENCE;
  delete process.env.OIDC_JWKS_URL;
  process.env.TSM_AUTH_MODE = 'required';
  await assert.rejects(() => authenticateRequest({ headers: {} }), /not configured/);
  delete process.env.TSM_AUTH_MODE;
});


test('external OIDC mode skips Keycloak administrative bootstrap', async () => {
  process.env.TSM_AUTH_MODE = 'required';
  process.env.TSM_OIDC_BOOTSTRAP_MODE = 'external';
  process.env.OIDC_ISSUER = 'https://cognito-idp.us-east-2.amazonaws.com/us-east-2_example';
  await assert.doesNotReject(() => bootstrapOidc());
  delete process.env.TSM_AUTH_MODE;
  delete process.env.TSM_OIDC_BOOTSTRAP_MODE;
  delete process.env.OIDC_ISSUER;
});
