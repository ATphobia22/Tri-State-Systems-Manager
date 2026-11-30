import test from 'node:test';
import assert from 'node:assert/strict';
import { isAllowedOidcEndpoint } from '../server/auth/oidc-bff.mjs';

test('OIDC discovery accepts HTTPS endpoints', () => {
  assert.equal(isAllowedOidcEndpoint('https://id.example.com/oauth2/jwks'), true);
});

test('OIDC discovery accepts exact IPv4 loopback HTTP endpoints', () => {
  assert.equal(isAllowedOidcEndpoint('http://localhost:8080/oauth2/jwks'), true);
  assert.equal(isAllowedOidcEndpoint('http://127.0.0.1:8080/oauth2/jwks'), true);
});

test('OIDC configuration and discovery reject hostnames that merely begin with a loopback name', () => {
  assert.equal(isAllowedOidcEndpoint('http://localhost.attacker.example/oauth2/jwks'), false);
  assert.equal(isAllowedOidcEndpoint('http://127.0.0.1.attacker.example/oauth2/jwks'), false);
  assert.equal(isAllowedOidcEndpoint('http://localhost.evil.test:8080/oauth2/jwks'), false);
  assert.equal(isAllowedOidcEndpoint('http://localhost.:8080/oauth2/jwks'), false);
  assert.equal(isAllowedOidcEndpoint('http://localhost@attacker.example/oauth2/jwks'), false);
  assert.equal(isAllowedOidcEndpoint('http://127.0.0.1@attacker.example/oauth2/jwks'), false);
});

test('OIDC discovery rejects credentials and non-HTTP(S) schemes', () => {
  assert.equal(isAllowedOidcEndpoint('https://user:secret@id.example.com/oauth2/jwks'), false);
  assert.equal(isAllowedOidcEndpoint('ftp://localhost/oauth2/jwks'), false);
  assert.equal(isAllowedOidcEndpoint('not a URL'), false);
});
