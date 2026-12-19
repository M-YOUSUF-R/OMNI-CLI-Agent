import test from 'node:test';
import assert from 'node:assert/strict';
import { formatChatMarkdown, imageFileName } from './chatExport.js';

test('formats a conversation as Markdown with labels and model metadata', () => {
  const markdown = formatChatMarkdown([
    { role: 'user', content: 'Hello', timestamp: '12:00' },
    {
      role: 'assistant',
      content: '**Hi** there',
      timestamp: '12:01',
      resolvedModel: 'gemini-3.6-flash'
    }
  ]);

  assert.match(markdown, /^# OMNI Chat/m);
  assert.match(markdown, /## You · 12:00/);
  assert.match(markdown, /## OMNI · 12:01 · gemini-3\.6-flash/);
  assert.match(markdown, /\*\*Hi\*\* there/);
});

test('substitutes a placeholder for empty responses', () => {
  const markdown = formatChatMarkdown([{ role: 'assistant', content: '' }]);
  assert.match(markdown, /_No text response._/);
});

test('derives safe image filenames from alt text and URL extension', () => {
  const previousWindow = globalThis.window;
  globalThis.window = { location: { href: 'http://localhost:3000/' } };
  try {
    assert.equal(imageFileName('https://example.com/cat.png', 'A cat'), 'A_cat.png');
    assert.equal(imageFileName('https://example.com/no-extension', 'my diagram'), 'my_diagram.png');
    assert.equal(imageFileName('data:image/png;base64,abc', ''), 'image.png');
    assert.equal(imageFileName('https://example.com/pic.webp', '../evil name'), '_evil_name.webp');
  } finally {
    globalThis.window = previousWindow;
  }
});
