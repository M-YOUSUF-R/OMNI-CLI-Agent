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

const IMAGE_TYPES = {
  png: 'image/png',
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  webp: 'image/webp',
  gif: 'image/gif',
  svg: 'image/svg+xml',
};

const IMAGE_PICKER_TYPES = [
  {
    description: 'Image',
    accept: {
      'image/png': ['.png'],
      'image/jpeg': ['.jpg', '.jpeg'],
      'image/webp': ['.webp'],
      'image/gif': ['.gif'],
      'image/svg+xml': ['.svg'],
    },
  },
];

function canUseFilePicker() {
  return typeof window !== 'undefined' && typeof window.showSaveFilePicker === 'function';
}

/** Build a safe filename for an image, using its URL extension when available. */
export function imageFileName(src, alt = '') {
  let extension = 'png';
  try {
    const pathname = new URL(src, window.location.href).pathname;
    const match = /\.([a-z0-9]{2,5})$/i.exec(pathname);
    if (match && IMAGE_TYPES[match[1].toLowerCase()]) extension = match[1].toLowerCase();
  } catch {
    // Keep the png default for data: URLs or malformed sources.
  }

  const stem = (alt || 'image')
    .replace(/\.[a-z0-9]{2,5}$/i, '')
    .replace(/[^\w.-]+/g, '_')
    .replace(/^[.-]+/, '')
    .slice(0, 48) || 'image';

  return `${stem}.${extension}`;
}

async function fetchImageBlob(src) {
  let response;
  try {
    response = await fetch(src);
  } catch {
    throw new Error('The image host blocked the download (CORS). Open it in a new tab and save it from there.');
  }
  if (!response.ok) throw new Error(`Could not load the image (HTTP ${response.status}).`);
  const blob = await response.blob();
  if (!blob.type.startsWith('image/')) throw new Error('The URL did not return an image.');
  return blob;
}

/**
 * Save an image to disk. Asks for the destination first (so the picker still has
 * user activation), then fetches and writes it. Falls back to a download.
 * @returns {Promise<'saved'|'downloaded'|'cancelled'>}
 */
export async function saveImageFromUrl(src, suggestedName) {
  if (canUseFilePicker()) {
    let handle = null;
    try {
      handle = await window.showSaveFilePicker({
        suggestedName,
        types: IMAGE_PICKER_TYPES,
      });
    } catch (error) {
      if (error?.name === 'AbortError') return 'cancelled';
      // Picker unavailable for this context; fall back to a download.
    }

    if (handle) {
      const blob = await fetchImageBlob(src);
      const writable = await handle.createWritable();
      await writable.write(blob);
      await writable.close();
      return 'saved';
    }
  }

  const blob = await fetchImageBlob(src);
  const extension = Object.entries(IMAGE_TYPES)
    .find(([, mime]) => mime === blob.type)?.[0];
  const filename = extension
    ? `${suggestedName.replace(/\.[a-z0-9]+$/i, '')}.${extension}`
    : suggestedName;
  downloadBlobFile(blob, filename);
  return 'downloaded';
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
