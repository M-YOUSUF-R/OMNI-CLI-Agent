function messageLabel(message) {
  const model = message.resolvedModel || message.model;
  return [
    message.role === 'user' ? 'You' : 'OMNI',
    message.timestamp,
    model,
  ].filter(Boolean).join(' · ');
}

export function formatChatMarkdown(messages) {
  return [
    '# OMNI Chat',
    '',
    ...messages.flatMap((message) => [
      `## ${messageLabel(message)}`,
      '',
      message.content || '_No text response._',
      '',
    ]),
  ].join('\n');
}

export function downloadTextFile(filename, content, mimeType) {
  const url = URL.createObjectURL(new Blob([content], { type: mimeType }));
  downloadBlobFile(url, filename);
}

export function downloadBlobFile(blobOrUrl, filename) {
  const url = typeof blobOrUrl === 'string'
    ? blobOrUrl
    : URL.createObjectURL(blobOrUrl);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const FILE_PICKER_TYPES = {
  md: [{ description: 'Markdown', accept: { 'text/markdown': ['.md'] } }],
  json: [{ description: 'JSON', accept: { 'application/json': ['.json'] } }],
  pdf: [{ description: 'PDF', accept: { 'application/pdf': ['.pdf'] } }],
};

function canUseFilePicker() {
  return typeof window !== 'undefined' && typeof window.showSaveFilePicker === 'function';
}

/**
 * Save a blob to disk. Uses the native "Save as" dialog when the browser
 * supports the File System Access API, otherwise falls back to a download.
 * @returns {Promise<'saved'|'downloaded'|'cancelled'>}
 */
export async function saveBlobFile(blob, filename, kind) {
  if (canUseFilePicker()) {
    try {
      const handle = await window.showSaveFilePicker({
        suggestedName: filename,
        types: FILE_PICKER_TYPES[kind] || [],
      });
      const writable = await handle.createWritable();
      await writable.write(blob);
      await writable.close();
      return 'saved';
    } catch (error) {
      if (error?.name === 'AbortError') return 'cancelled';
      // Any other picker failure (permissions, lost user activation) falls back.
    }
  }

  downloadBlobFile(blob, filename);
  return 'downloaded';
}

export async function saveTextFile(filename, content, mimeType, kind) {
  return saveBlobFile(new Blob([content], { type: mimeType }), filename, kind);
}
