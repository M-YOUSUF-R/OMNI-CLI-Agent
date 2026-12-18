import test from 'node:test';
import assert from 'node:assert/strict';

// cryptoVault.js expects browser globals; provide the smallest working stand-ins.
const storage = new Map();
globalThis.window = {
  crypto: globalThis.crypto,
  btoa: globalThis.btoa,
  atob: globalThis.atob,
  location: { origin: 'http://localhost:3000' },
  navigator: { userAgent: 'node-test', hardwareConcurrency: 4, language: 'en' }
};
globalThis.localStorage = {
  getItem: (key) => (storage.has(key) ? storage.get(key) : null),
  setItem: (key, value) => storage.set(key, String(value)),
  removeItem: (key) => storage.delete(key)
};

const { cryptoVault } = await import('./cryptoVault.js');

test.beforeEach(() => storage.clear());

test('round-trips keys protected by a master passphrase', async () => {
  await cryptoVault.saveKeys(
    { openrouter: 'sk-or-test-1234567890', gemini: 'AIza-test-key' },
    'correct horse battery staple'
  );

  const keys = await cryptoVault.loadKeys('correct horse battery staple');
  assert.equal(keys.openrouter, 'sk-or-test-1234567890');
  assert.equal(keys.gemini, 'AIza-test-key');
  assert.equal(cryptoVault.hasVault(), true);
  assert.equal(cryptoVault.requiresPassphrase(), true);
});

test('returns null for the wrong passphrase', async () => {
  await cryptoVault.saveKeys({ openrouter: 'secret', gemini: '' }, 'right-pass');
  assert.equal(await cryptoVault.loadKeys('wrong-pass'), null);
});

test('never stores plaintext keys in localStorage', async () => {
  await cryptoVault.saveKeys({ openrouter: 'sk-or-plaintext-check', gemini: '' }, 'pass');
  const raw = [...storage.values()].join('');
  assert.equal(raw.includes('sk-or-plaintext-check'), false);
});

test('masks secrets for display', () => {
  assert.equal(cryptoVault.mask('sk-or-v1-abcdef123456'), 'sk-or-••••••••3456');
  assert.equal(cryptoVault.mask('short'), '••••••••');
});

test('purges the vault', async () => {
  await cryptoVault.saveKeys({ openrouter: 'x', gemini: '' }, 'pass');
  cryptoVault.clearVault();
  assert.equal(cryptoVault.hasVault(), false);
});
