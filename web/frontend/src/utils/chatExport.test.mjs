import test from 'node:test';
import assert from 'node:assert/strict';
import { formatChatMarkdown } from './chatExport.js';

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
