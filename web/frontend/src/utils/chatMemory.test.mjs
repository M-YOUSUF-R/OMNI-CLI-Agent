import test from 'node:test';
import assert from 'node:assert/strict';

const storage = new Map();
globalThis.localStorage = {
  getItem: (key) => (storage.has(key) ? storage.get(key) : null),
  setItem: (key, value) => storage.set(key, String(value)),
  removeItem: (key) => storage.delete(key)
};

const {
  buildChatRecord,
  parseChatRecord,
  loadSavedChats,
  saveChatToBrowser,
  deleteSavedChat
} = await import('./chatMemory.js');

const conversation = [
  { id: '1', role: 'user', content: 'How do I deploy?', timestamp: '10:00' },
  { id: '2', role: 'assistant', content: 'Use the canary script.', timestamp: '10:01', resolvedModel: 'gemini-3.6-flash' },
  { id: '3', role: 'assistant', content: '   ' }
];

test.beforeEach(() => storage.clear());

test('builds a portable record and drops empty messages', () => {
  const record = buildChatRecord(conversation, 'session-1');
  assert.equal(record.format, 'omni-chat-memory');
  assert.equal(record.version, 1);
  assert.equal(record.sessionId, 'session-1');
  assert.equal(record.title, 'How do I deploy?');
  assert.equal(record.messages.length, 2);
  assert.equal(record.messages[1].resolvedModel, 'gemini-3.6-flash');
});

test('refuses to save an empty conversation', () => {
  assert.throws(() => buildChatRecord([], null), /nothing to save/i);
});

test('round-trips through parseChatRecord', () => {
  const record = buildChatRecord(conversation, 'session-1');
  const parsed = parseChatRecord(JSON.stringify(record));
  assert.equal(parsed.title, record.title);
  assert.deepEqual(parsed.messages, record.messages);
});

test('rejects invalid files', () => {
  assert.throws(() => parseChatRecord('not json'), /not valid JSON/i);
  assert.throws(() => parseChatRecord(JSON.stringify({ format: 'other' })), /not an OMNI/i);
  assert.throws(
    () => parseChatRecord(JSON.stringify({ format: 'omni-chat-memory', version: 1, messages: [] })),
    /no messages/i
  );
});

test('ignores corrupted browser-cache entries', () => {
  localStorage.setItem(
    'omni_saved_chats_v1',
    JSON.stringify([{ title: 'missing messages' }, { id: 'ok', title: 'Good', savedAt: 'x', messages: [] }])
  );
  const chats = loadSavedChats();
  assert.equal(chats.length, 1);
  assert.equal(chats[0].id, 'ok');
});

test('saves, lists and deletes browser-cached chats', () => {
  const first = buildChatRecord(conversation, 'a');
  const second = { ...buildChatRecord(conversation, 'b'), id: 'second' };

  saveChatToBrowser(first);
  const list = saveChatToBrowser(second);
  assert.equal(list.length, 2);
  assert.equal(loadSavedChats()[0].id, 'second');

  const remaining = deleteSavedChat('second');
  assert.equal(remaining.length, 1);
  assert.equal(loadSavedChats()[0].id, first.id);
});
