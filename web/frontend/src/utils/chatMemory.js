const STORAGE_KEY = 'omni_saved_chats_v1';
const FORMAT = 'omni-chat-memory';
const VERSION = 1;
const MAX_SAVED_CHATS = 20;

function normalizeMessages(messages) {
  return (messages || [])
    .filter((message) => message && typeof message.content === 'string' && message.content.trim())
    .map((message) => ({
      role: message.role === 'user' ? 'user' : 'assistant',
      content: message.content,
      timestamp: message.timestamp || null,
      model: message.model || null,
      resolvedModel: message.resolvedModel || null
    }));
}

function deriveTitle(messages) {
  const firstUser = messages.find((message) => message.role === 'user');
  const text = (firstUser?.content || messages[0]?.content || 'Untitled chat')
    .replace(/\s+/g, ' ')
    .trim();
  return text.length > 60 ? `${text.slice(0, 57)}...` : text;
}

export function buildChatRecord(messages, sessionId) {
  const normalized = normalizeMessages(messages);
  if (!normalized.length) throw new Error('There is nothing to save in this chat yet.');

  return {
    format: FORMAT,
    version: VERSION,
    id: crypto.randomUUID(),
    savedAt: new Date().toISOString(),
    sessionId: sessionId || null,
    title: deriveTitle(normalized),
    messages: normalized
  };
}

export function parseChatRecord(text) {
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error('The selected file is not valid JSON.');
  }

  if (!data || data.format !== FORMAT || data.version !== VERSION || !Array.isArray(data.messages)) {
    throw new Error('This is not an OMNI chat memory file.');
  }

  const messages = normalizeMessages(data.messages);
  if (!messages.length) throw new Error('The saved chat has no messages to restore.');

  return {
    ...data,
    id: data.id || crypto.randomUUID(),
    savedAt: typeof data.savedAt === 'string' ? data.savedAt : new Date().toISOString(),
    title: data.title || deriveTitle(messages),
    messages
  };
}

export function loadSavedChats() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(parsed)) return [];
    // Ignore corrupted entries instead of letting them crash the UI.
    return parsed.filter(
      (item) =>
        item &&
        typeof item === 'object' &&
        typeof item.title === 'string' &&
        Array.isArray(item.messages)
    );
  } catch {
    return [];
  }
}

export function saveChatToBrowser(record) {
  const existing = loadSavedChats();
  const next = [
    record,
    ...existing.filter(
      (item) =>
        item.id !== record.id &&
        (!record.sessionId || item.sessionId !== record.sessionId)
    )
  ].slice(0, MAX_SAVED_CHATS);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  return next;
}

export function deleteSavedChat(id) {
  const next = loadSavedChats().filter((item) => item.id !== id);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  return next;
}
