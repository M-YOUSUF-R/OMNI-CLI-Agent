import React, { useEffect, useId, useRef, useState } from 'react';
import { cryptoVault } from '../utils/cryptoVault';
import { Shield, Key, Lock, CheckCircle2, Trash2, Eye, EyeOff, Unlock } from 'lucide-react';

const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])'
].join(',');

export default function SecurityVaultModal({ onClose, onVaultUpdated, currentKeys }) {
  const [openRouterKey, setOpenRouterKey] = useState(() => currentKeys?.openrouter || '');
  const [geminiKey, setGeminiKey] = useState(() => currentKeys?.gemini || '');
  const [freeaiKey, setFreeaiKey] = useState(() => currentKeys?.freeai || '');
  const [passphrase, setPassphrase] = useState('');
  const [unlockPassphrase, setUnlockPassphrase] = useState('');
  const [isUnlocking, setIsUnlocking] = useState(false);
  const [showKeys, setShowKeys] = useState(false);
  const [isSaved, setIsSaved] = useState(false);
  const [hasExistingVault, setHasExistingVault] = useState(() => cryptoVault.hasVault());
  const [requiresPassphrase, setRequiresPassphrase] = useState(() => cryptoVault.requiresPassphrase());
  const [confirmPurge, setConfirmPurge] = useState(false);
  const [error, setError] = useState('');

  const panelRef = useRef(null);
  const savedTimerRef = useRef(null);

  const titleId = useId();
  const openRouterKeyId = useId();
  const geminiKeyId = useId();
  const freeaiKeyId = useId();
  const passphraseId = useId();
  const unlockPassphraseId = useId();

  // Focus trap, Escape-to-close, initial focus, and focus restoration.
  useEffect(() => {
    const previouslyFocused = document.activeElement;
    const panel = panelRef.current;
    const initialFocus =
      panel?.querySelector('input:not([disabled])') ||
      panel?.querySelector(FOCUSABLE_SELECTOR);
    initialFocus?.focus();

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== 'Tab' || !panel) return;

      const nodes = Array.from(panel.querySelectorAll(FOCUSABLE_SELECTOR))
        .filter((node) => node.offsetParent !== null);
      if (nodes.length === 0) return;

      const first = nodes[0];
      const last = nodes[nodes.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('keydown', handleKeyDown);
      previouslyFocused?.focus?.();
    };
  }, [onClose]);

  // Prevent background scrolling while the dialog is open.
  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, []);

  // Clear the "saved" timer if the dialog closes early.
  useEffect(() => () => {
    if (savedTimerRef.current) clearTimeout(savedTimerRef.current);
  }, []);

  const vaultLocked = hasExistingVault && requiresPassphrase;

  const handleSave = async (event) => {
    event.preventDefault();
    if (vaultLocked) {
      setError('Unlock the vault before saving changes, so existing keys are not overwritten.');
      return;
    }
    setError('');
    try {
      const keys = {
        openrouter: openRouterKey.trim(),
        gemini: geminiKey.trim(),
        freeai: freeaiKey.trim()
      };
      await cryptoVault.saveKeys(keys, passphrase);

      setIsSaved(true);
      setHasExistingVault(true);
      setRequiresPassphrase(Boolean(passphrase));
      if (onVaultUpdated) onVaultUpdated(keys);

      savedTimerRef.current = setTimeout(() => {
        setIsSaved(false);
        onClose();
      }, 1200);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleUnlock = async (event) => {
    event.preventDefault();
    setIsUnlocking(true);
    setError('');
    const keys = await cryptoVault.loadKeys(unlockPassphrase);
    setIsUnlocking(false);

    if (!keys) {
      setError('Could not unlock the vault. Check the master passcode and try again.');
      return;
    }

    setOpenRouterKey(keys.openrouter || '');
    setGeminiKey(keys.gemini || '');
    setFreeaiKey(keys.freeai || '');
    setPassphrase(unlockPassphrase);
    setUnlockPassphrase('');
    setRequiresPassphrase(false);
    if (onVaultUpdated) {
      onVaultUpdated({
        openrouter: keys.openrouter || '',
        gemini: keys.gemini || '',
        freeai: keys.freeai || ''
      });
    }
  };

  const handleClear = () => {
    if (!confirmPurge) {
      setConfirmPurge(true);
      return;
    }
    cryptoVault.clearVault();
    setOpenRouterKey('');
    setGeminiKey('');
    setFreeaiKey('');
    setPassphrase('');
    setHasExistingVault(false);
    setRequiresPassphrase(false);
    setConfirmPurge(false);
    setError('');
    if (onVaultUpdated) onVaultUpdated({ openrouter: '', gemini: '', freeai: '' });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-md overlay-enter"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="w-full max-w-lg max-h-[90vh] overflow-y-auto bg-[#181c22] rounded-2xl border border-[#31353c] shadow-2xl flex flex-col"
      >
        {/* Header */}
        <div className="px-6 py-4 bg-[#1c2026] border-b border-[#31353c] flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div aria-hidden="true" className="w-9 h-9 rounded-xl bg-[#38bdf8]/10 border border-[#38bdf8]/30 flex items-center justify-center text-[#38bdf8]">
              <Shield className="w-5 h-5" />
            </div>
            <div>
              <h2 id={titleId} className="font-semibold text-lg text-[#dfe2eb] flex items-center gap-2">
                Client Security Vault
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#38bdf8]/20 text-[#38bdf8] font-mono border border-[#38bdf8]/30">AES-GCM 256</span>
              </h2>
              <p className="text-xs text-[#87929a]">Keys are encrypted locally and never saved in plaintext</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close security vault"
            className="text-[#87929a] hover:text-[#dfe2eb] p-1.5 rounded-lg hover:bg-[#262a31] transition-colors"
          >
            <span aria-hidden="true">✕</span>
          </button>
        </div>

        {/* Security Notice */}
        <div className="px-6 pt-4 pb-2">
          <div className="p-3 rounded-xl bg-[#10141a] border border-[#31353c] flex items-start gap-3 text-xs text-[#87929a] leading-relaxed">
            <Lock aria-hidden="true" className="w-4 h-4 text-[#38bdf8] shrink-0 mt-0.5" />
            <span>
              Your keys are encrypted using <strong className="text-[#dfe2eb]">PBKDF2 (100k rounds) + AES-GCM</strong> directly in your browser. They are passed strictly in ephemeral request headers and are inaccessible to outside domains.
            </span>
          </div>
        </div>

        {error && (
          <p role="alert" className="mx-6 mt-2 rounded-lg border border-red-500/30 bg-red-950/30 px-3 py-2 text-xs text-red-300">
            {error}
          </p>
        )}

        {/* Unlock an existing passphrase-protected vault */}
        {hasExistingVault && requiresPassphrase && (
          <form onSubmit={handleUnlock} className="px-6 pt-4 space-y-2">
            <label htmlFor={unlockPassphraseId} className="text-xs font-mono uppercase text-[#87929a] flex items-center gap-1.5">
              <Unlock aria-hidden="true" className="w-3.5 h-3.5 text-[#c0c1ff]" />
              Vault is locked — enter master passcode
            </label>
            <div className="flex gap-2">
              <input
                id={unlockPassphraseId}
                type="password"
                value={unlockPassphrase}
                onChange={(event) => setUnlockPassphrase(event.target.value)}
                autoComplete="current-password"
                placeholder="Master passcode"
                className="flex-1 px-3.5 py-2 rounded-xl bg-[#10141a] border border-[#31353c] text-sm text-[#dfe2eb] placeholder-[#87929a]/50 focus:outline-none focus-visible:border-[#38bdf8] transition-colors"
              />
              <button
                type="submit"
                disabled={isUnlocking || !unlockPassphrase}
                className="px-3.5 py-2 rounded-xl text-sm font-bold bg-[#c0c1ff] text-[#1000a9] hover:bg-[#c0c1ff]/90 disabled:opacity-40 transition-colors"
              >
                {isUnlocking ? 'Unlocking…' : 'Unlock'}
              </button>
            </div>
          </form>
        )}

        {/* Form */}
        <form onSubmit={handleSave} className="p-6 space-y-4">
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label htmlFor={openRouterKeyId} className="text-xs font-mono uppercase text-[#87929a] flex items-center gap-1.5">
                <Key aria-hidden="true" className="w-3.5 h-3.5 text-[#38bdf8]" />
                OpenRouter API Key
              </label>
              {openRouterKey && (
                <span className="text-[11px] font-mono text-[#8ed5ff]">
                  {cryptoVault.mask(openRouterKey)}
                </span>
              )}
            </div>
            <input
              id={openRouterKeyId}
              type={showKeys ? 'text' : 'password'}
              value={openRouterKey}
              onChange={(event) => setOpenRouterKey(event.target.value)}
              placeholder="sk-or-v1-..."
              autoComplete="off"
              spellCheck={false}
              className="w-full px-3.5 py-2.5 rounded-xl bg-[#10141a] border border-[#31353c] text-sm text-[#dfe2eb] placeholder-[#87929a]/50 font-mono focus:outline-none focus-visible:border-[#38bdf8] transition-colors"
            />
          </div>

          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label htmlFor={geminiKeyId} className="text-xs font-mono uppercase text-[#87929a] flex items-center gap-1.5">
                <Key aria-hidden="true" className="w-3.5 h-3.5 text-[#ffc174]" />
                Google Gemini API Key
              </label>
              {geminiKey && (
                <span className="text-[11px] font-mono text-[#ffc174]">
                  {cryptoVault.mask(geminiKey)}
                </span>
              )}
            </div>
            <input
              id={geminiKeyId}
              type={showKeys ? 'text' : 'password'}
              value={geminiKey}
              onChange={(event) => setGeminiKey(event.target.value)}
              placeholder="AIzaSy... / AQ.Ab8..."
              autoComplete="off"
              spellCheck={false}
              className="w-full px-3.5 py-2.5 rounded-xl bg-[#10141a] border border-[#31353c] text-sm text-[#dfe2eb] placeholder-[#87929a]/50 font-mono focus:outline-none focus-visible:border-[#ffc174] transition-colors"
            />
          </div>

          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label htmlFor={freeaiKeyId} className="text-xs font-mono uppercase text-[#87929a] flex items-center gap-1.5">
                <Key aria-hidden="true" className="w-3.5 h-3.5 text-[#c0c1ff]" />
                FreeAI API Key
              </label>
              {freeaiKey && (
                <span className="text-[11px] font-mono text-[#c0c1ff]">
                  {cryptoVault.mask(freeaiKey)}
                </span>
              )}
            </div>
            <input
              id={freeaiKeyId}
              type={showKeys ? 'text' : 'password'}
              value={freeaiKey}
              onChange={(event) => setFreeaiKey(event.target.value)}
              placeholder="FreeAI API key..."
              autoComplete="off"
              spellCheck={false}
              className="w-full px-3.5 py-2.5 rounded-xl bg-[#10141a] border border-[#31353c] text-sm text-[#dfe2eb] placeholder-[#87929a]/50 font-mono focus:outline-none focus-visible:border-[#c0c1ff] transition-colors"
            />
          </div>

          <div>
            <label htmlFor={passphraseId} className="mb-1.5 text-xs font-mono uppercase text-[#87929a] flex items-center gap-1.5">
              <Lock aria-hidden="true" className="w-3.5 h-3.5 text-[#c0c1ff]" />
              Optional Master Passcode (Extra Salt)
            </label>
            <input
              id={passphraseId}
              type="password"
              value={passphrase}
              onChange={(event) => setPassphrase(event.target.value)}
              autoComplete="new-password"
              placeholder="Leave empty to use device-bound hardware entropy"
              className="w-full px-3.5 py-2.5 rounded-xl bg-[#10141a] border border-[#31353c] text-sm text-[#dfe2eb] placeholder-[#87929a]/50 focus:outline-none focus-visible:border-[#c0c1ff] transition-colors"
            />
          </div>

          <div className="flex items-center justify-between pt-1 text-xs">
            <button
              type="button"
              onClick={() => setShowKeys(!showKeys)}
              aria-pressed={showKeys}
              className="flex items-center gap-1.5 text-[#87929a] hover:text-[#dfe2eb] transition-colors"
            >
              {showKeys
                ? <EyeOff aria-hidden="true" className="w-3.5 h-3.5" />
                : <Eye aria-hidden="true" className="w-3.5 h-3.5" />}
              <span>{showKeys ? 'Hide raw values' : 'Peek values'}</span>
            </button>

            {hasExistingVault && (
              <button
                type="button"
                onClick={handleClear}
                className={`flex items-center gap-1.5 transition-colors ${confirmPurge ? 'text-red-400 font-bold' : 'text-[#ffb4ab] hover:text-red-400'}`}
              >
                <Trash2 aria-hidden="true" className="w-3.5 h-3.5" />
                <span>{confirmPurge ? 'Confirm purge?' : 'Purge Vault'}</span>
              </button>
            )}
          </div>

          <div className="pt-3 flex items-center justify-end gap-3 border-t border-[#31353c]">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-sm font-medium text-[#87929a] hover:text-[#dfe2eb] hover:bg-[#262a31] transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={vaultLocked}
              className="px-5 py-2 rounded-xl text-sm font-bold bg-[#38bdf8] text-[#00354a] hover:bg-[#38bdf8]/90 disabled:opacity-40 disabled:cursor-not-allowed transition-colors flex items-center gap-2 shadow-lg shadow-[#38bdf8]/20"
            >
              {isSaved
                ? <CheckCircle2 aria-hidden="true" className="w-4 h-4" />
                : <Lock aria-hidden="true" className="w-4 h-4" />}
              <span aria-live="polite">{isSaved ? 'Encrypted & Saved!' : 'Encrypt & Save Vault'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
