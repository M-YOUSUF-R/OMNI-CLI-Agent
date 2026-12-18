import React, { useEffect, useRef, useState } from 'react';
import { Archive, Download, FileUp, Play, Trash2 } from 'lucide-react';
import Spinner from './Spinner';

const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])'
].join(',');

export default function SavedChatsModal({
  chats,
  onClose,
  onContinue,
  onExport,
  onDelete,
  onImportFile
}) {
  const panelRef = useRef(null);
  const importInputRef = useRef(null);
  const [busy, setBusy] = useState(null); // { id, action }
  const [isImporting, setIsImporting] = useState(false);

  const runItemAction = async (id, action, handler) => {
    if (busy) return;
    setBusy({ id, action });
    try {
      await handler?.();
    } finally {
      setBusy(null);
    }
  };

  // Focus trap, Escape-to-close, and focus restoration.
  useEffect(() => {
    const previouslyFocused = document.activeElement;
    const panel = panelRef.current;
    const initialFocus =
      panel?.querySelector('button:not([disabled])') || panel?.querySelector(FOCUSABLE_SELECTOR);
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

  // Lock background scrolling while open.
  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, []);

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
        aria-labelledby="saved-chats-title"
        className="w-full max-w-xl max-h-[85vh] overflow-y-auto bg-[#181c22] rounded-2xl border border-[#31353c] shadow-2xl flex flex-col"
      >
        <div className="px-5 py-4 bg-[#1c2026] border-b border-[#31353c] flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div aria-hidden="true" className="w-9 h-9 rounded-xl bg-[#38bdf8]/10 border border-[#38bdf8]/30 flex items-center justify-center text-[#38bdf8]">
              <Archive className="w-5 h-5" />
            </div>
            <div>
              <h2 id="saved-chats-title" className="font-semibold text-lg text-[#dfe2eb]">
                Saved Chat Memory
              </h2>
              <p className="text-xs text-[#87929a]">
                Continue a saved chat or export it to your device
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close saved chats"
            className="text-[#87929a] hover:text-[#dfe2eb] p-1.5 rounded-lg hover:bg-[#262a31] transition-colors"
          >
            <span aria-hidden="true">✕</span>
          </button>
        </div>

        <div className="p-5 space-y-3">
          <button
            type="button"
            onClick={() => importInputRef.current?.click()}
            disabled={isImporting}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-dashed border-[#31353c] bg-[#10141a] px-3 py-2.5 text-xs font-mono text-[#8ed5ff] hover:border-[#38bdf8]/50 hover:bg-[#1c2026] transition-colors disabled:opacity-50 disabled:pointer-events-none"
          >
            {isImporting ? <Spinner /> : <FileUp aria-hidden="true" className="w-4 h-4" />}
            {isImporting ? 'Importing chat memory…' : 'Import a chat memory file'}
          </button>
          <input
            ref={importInputRef}
            type="file"
            accept=".json,application/json"
            disabled={isImporting}
            className="hidden"
            onChange={async (event) => {
              const file = event.target.files?.[0];
              event.target.value = '';
              if (!file) return;
              setIsImporting(true);
              try {
                await onImportFile(file);
              } finally {
                setIsImporting(false);
              }
            }}
          />

          {chats.length === 0 ? (
            <div className="p-8 text-center text-[#87929a] bg-[#10141a] rounded-xl border border-[#31353c]">
              <Archive aria-hidden="true" className="w-9 h-9 text-[#38bdf8]/40 mx-auto mb-2" />
              <p className="font-semibold text-xs text-[#dfe2eb]">No saved chats yet</p>
              <p className="text-[11px] mt-1">
                Use “Save chat to browser” from the conversation menu, or import a file.
              </p>
            </div>
          ) : (
            <ul className="space-y-2">
              {chats.map((chat) => (
                <li
                  key={chat.id}
                  className="rounded-xl border border-[#31353c] bg-[#10141a] p-3"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm text-[#dfe2eb]">{chat.title}</p>
                      <p className="text-[11px] text-[#87929a]">
                        {new Date(chat.savedAt).toLocaleString()} · {chat.messages.length} messages
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-1">
                      <button
                        type="button"
                        onClick={() => runItemAction(chat.id, 'continue', () => onContinue(chat))}
                        disabled={Boolean(busy)}
                        aria-label={`Continue chat: ${chat.title}`}
                        title="Continue this chat"
                        className="rounded-lg p-1.5 text-[#38bdf8] hover:bg-[#262a31] transition-colors disabled:opacity-50 disabled:pointer-events-none"
                      >
                        {busy?.id === chat.id && busy.action === 'continue'
                          ? <Spinner />
                          : <Play aria-hidden="true" className="h-4 w-4" />}
                      </button>
                      <button
                        type="button"
                        onClick={() => runItemAction(chat.id, 'export', () => onExport(chat))}
                        disabled={Boolean(busy)}
                        aria-label={`Export chat: ${chat.title}`}
                        title="Export to device"
                        className="rounded-lg p-1.5 text-[#87929a] hover:bg-[#262a31] hover:text-[#dfe2eb] transition-colors disabled:opacity-50 disabled:pointer-events-none"
                      >
                        {busy?.id === chat.id && busy.action === 'export'
                          ? <Spinner />
                          : <Download aria-hidden="true" className="h-4 w-4" />}
                      </button>
                      <button
                        type="button"
                        onClick={() => runItemAction(chat.id, 'delete', () => onDelete(chat.id))}
                        disabled={Boolean(busy)}
                        aria-label={`Delete saved chat: ${chat.title}`}
                        title="Delete from browser"
                        className="rounded-lg p-1.5 text-[#87929a] hover:bg-[#262a31] hover:text-[#ffb4ab] transition-colors disabled:opacity-50 disabled:pointer-events-none"
                      >
                        {busy?.id === chat.id && busy.action === 'delete'
                          ? <Spinner />
                          : <Trash2 aria-hidden="true" className="h-4 w-4" />}
                      </button>
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}

          <p className="text-[11px] text-[#87929a]">
            Saved chats stay in this browser until you delete them. Export them to keep a copy on your device.
          </p>
        </div>
      </div>
    </div>
  );
}
