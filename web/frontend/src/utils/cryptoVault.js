/**
 * Cryptographic Security Vault using Browser Web Crypto API (SubtleCrypto)
 * - Algorithm: AES-GCM (256-bit)
 * - Key Derivation: PBKDF2 with SHA-256 (100,000 iterations)
 * - Ephemeral IV & Salt per encryption cycle
 * - Zero Plaintext in Storage: Protects OpenRouter & Gemini API keys from scraping
 */

const VAULT_STORAGE_KEY = 'omni_vault_v1_aes_gcm';

// Convert ArrayBuffer to Hex/Base64
function bufferToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let binary = '';
  for (let i = 0; i < bytes.byteLength; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return window.btoa(binary);
}

// Convert Base64 to ArrayBuffer
function base64ToBuffer(base64) {
  const binary = window.atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes.buffer;
}

// Generate device-bound entropy seed if no user passphrase is provided
function getDeviceEntropy() {
  const nav = window.navigator;
  const rawSeed = `${window.location.origin}-${nav.userAgent}-${nav.hardwareConcurrency || 4}-${nav.language}`;
  return rawSeed;
}

async function deriveKey(passphrase, saltBytes) {
  const enc = new TextEncoder();
  const keyMaterial = await window.crypto.subtle.importKey(
    'raw',
    enc.encode(passphrase || getDeviceEntropy()),
    { name: 'PBKDF2' },
    false,
    ['deriveBits', 'deriveKey']
  );

  return window.crypto.subtle.deriveKey(
    {
      name: 'PBKDF2',
      salt: saltBytes,
      iterations: 100000,
      hash: 'SHA-256'
    },
    keyMaterial,
    { name: 'AES-GCM', length: 256 },
    false,
    ['encrypt', 'decrypt']
  );
}

export const cryptoVault = {
  /**
   * Encrypt API keys securely into localStorage
   * @param {Object} keys - { openrouter: string, gemini: string }
   * @param {string} passphrase - Optional user custom vault master passcode
   */
  async saveKeys(keys, passphrase = '') {
    try {
      const salt = window.crypto.getRandomValues(new Uint8Array(16));
      const iv = window.crypto.getRandomValues(new Uint8Array(12));
      const key = await deriveKey(passphrase, salt);

      const plaintext = JSON.stringify({
        ...keys,
        savedAt: new Date().toISOString()
      });

      const enc = new TextEncoder();
      const ciphertext = await window.crypto.subtle.encrypt(
        { name: 'AES-GCM', iv },
        key,
        enc.encode(plaintext)
      );

      const record = {
        salt: bufferToBase64(salt),
        iv: bufferToBase64(iv),
        data: bufferToBase64(ciphertext),
        hasCustomPass: Boolean(passphrase)
      };

      localStorage.setItem(VAULT_STORAGE_KEY, JSON.stringify(record));
      return { success: true };
    } catch (err) {
      console.error('Vault encryption failed:', err);
      throw new Error('Failed to securely encrypt API keys in browser vault.');
    }
  },

  /**
   * Decrypt API keys from localStorage
   * @param {string} passphrase - Optional user vault passcode
   */
  async loadKeys(passphrase = '') {
    const raw = localStorage.getItem(VAULT_STORAGE_KEY);
    if (!raw) return null;

    try {
      const record = JSON.parse(raw);
      const salt = new Uint8Array(base64ToBuffer(record.salt));
      const iv = new Uint8Array(base64ToBuffer(record.iv));
      const ciphertext = base64ToBuffer(record.data);

      const key = await deriveKey(passphrase, salt);
      const decrypted = await window.crypto.subtle.decrypt(
        { name: 'AES-GCM', iv },
        key,
        ciphertext
      );

      const dec = new TextDecoder();
      return JSON.parse(dec.decode(decrypted));
    } catch (err) {
      console.warn('Vault decryption failed (invalid passcode or tampered data):', err);
      return null;
    }
  },

  /**
   * Check if encrypted vault exists
   */
  hasVault() {
    return Boolean(localStorage.getItem(VAULT_STORAGE_KEY));
  },

  /**
   * Checks if vault requires a custom passphrase
   */
  requiresPassphrase() {
    const raw = localStorage.getItem(VAULT_STORAGE_KEY);
    if (!raw) return false;
    try {
      return Boolean(JSON.parse(raw).hasCustomPass);
    } catch {
      return false;
    }
  },

  /**
   * Purge vault completely from browser
   */
  clearVault() {
    localStorage.removeItem(VAULT_STORAGE_KEY);
  },

  /**
   * Safe display mask (e.g. "sk-or-••••••••3b9a")
   */
  mask(key) {
    if (!key || key.length < 8) return '••••••••';
    const start = key.slice(0, 6);
    const end = key.slice(-4);
    return `${start}••••••••${end}`;
  }
};
