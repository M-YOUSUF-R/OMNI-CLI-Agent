/**
 * API Service connecting React to FastAPI backend
 */
const API_BASE = import.meta.env.DEV ? '' : window.location.origin;

async function readJson(response) {
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body.detail || `HTTP ${response.status}`);
  }
  return body;
}

export const apiService = {
  baseUrl: API_BASE,

  async getHealth() {
    try {
      const res = await fetch(`${API_BASE}/api/health`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return await res.json();
    } catch (err) {
      return { status: 'offline', error: err.message };
    }
  },

  async getModels() {
    try {
      const res = await fetch(`${API_BASE}/api/models`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      return Array.isArray(data) ? data : [];
    } catch {
      return [];
    }
  },

  async getActiveModel() {
    try {
      const res = await fetch(`${API_BASE}/api/models/active`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return await res.json();
    } catch {
      return null;
    }
  },

  async selectModel(modelId) {
    const res = await fetch(`${API_BASE}/api/models/select`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model_id: modelId })
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  },

  /**
   * Stream agent conversation with SSE
   */
  streamChat({
    query,
    modelId,
    keys = {},
    mode = 'agent',
    permissionMode = 'safe',
    sessionId,
    fileIds,
    onStart,
    onToken,
    onMeta,
    onToolCall,
    onToolResult,
    onKbMatch,
    onDone,
    onError
  }) {
    const controller = new AbortController();

    const headers = {
      'Content-Type': 'application/json'
    };

    // Inject secure user keys in ephemeral headers
    if (keys.openrouter) headers['X-OpenRouter-Key'] = keys.openrouter;
    if (keys.gemini) headers['X-Gemini-Key'] = keys.gemini;
    if (keys.freeai) headers['X-FreeAI-Key'] = keys.freeai;

    const customKey = modelId.includes('gemini')
      ? keys.gemini
      : (modelId.includes('freeai') || modelId.includes('coding:free'))
        ? keys.freeai
        : keys.openrouter;

    fetch(`${API_BASE}/api/chat/stream`, {
      method: 'POST',
      headers,
      body: JSON.stringify({
        query,
        model_id: modelId,
        custom_api_key: customKey,
        mode,
        permission_mode: permissionMode,
        session_id: sessionId,
        file_ids: fileIds
      }),
      signal: controller.signal
    }).then(async (response) => {
      if (!response.ok) {
        const body = await response.text().catch(() => '');
        let detail = `Server returned HTTP ${response.status}`;
        try {
          detail = JSON.parse(body).detail || detail;
        } catch {
          if (body) detail = body;
        }
        throw new Error(detail);
      }
      if (onStart) onStart();

      const reader = response.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';
      let finished = false;

      const emitEvent = (eventName, data) => {
        if (eventName === 'token') {
          if (typeof data.token === 'string' && onToken) onToken(data.token);
        } else if (eventName === 'meta') {
          if (onMeta) onMeta(data.resolved_model);
        } else if (eventName === 'tool_call') {
          if (onToolCall) onToolCall(data);
        } else if (eventName === 'tool_result') {
          if (onToolResult) onToolResult(data);
        } else if (eventName === 'kb_match') {
          if (onKbMatch) onKbMatch(data);
        } else if (eventName === 'done') {
          finished = true;
          if (onDone) onDone(data);
        } else if (eventName === 'error') {
          finished = true;
          if (onError) onError(data.error);
        }
      };

      const processEvent = (rawEvent) => {
        const lines = rawEvent.split('\n');
        let eventName = 'token';
        let dataStr = '';

        for (const line of lines) {
          if (line.startsWith('event: ')) eventName = line.slice(7).trim();
          else if (line.startsWith('data: ')) dataStr += (dataStr ? '\n' : '') + line.slice(6);
        }

        if (!dataStr.trim()) return;
        try {
          emitEvent(eventName, JSON.parse(dataStr));
        } catch (e) {
          console.warn('SSE parse error:', e, dataStr);
        }
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split('\n\n');
        buffer = parts.pop();
        for (const part of parts) processEvent(part);
      }

      buffer += decoder.decode();
      if (buffer.trim()) processEvent(buffer);
      if (!finished && onDone) onDone({});
    }).catch((err) => {
      if (err.name !== 'AbortError' && onError) {
        onError(err.message);
      }
    });

    return () => controller.abort();
  },

  async submitToolDecision(gateId, decision) {
    const response = await fetch(
      `${API_BASE}/api/chat/tool-gates/${encodeURIComponent(gateId)}/decision`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision })
      }
    );
    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.detail || `HTTP ${response.status}`);
    }
    return result;
  },

  async exportChatPdf(markdown) {
    const response = await fetch(`${API_BASE}/api/chat/export/pdf`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ markdown })
    });
    if (!response.ok) {
      const body = await response.text();
      let detail = `HTTP ${response.status}`;
      try {
        detail = JSON.parse(body).detail || detail;
      } catch {
        detail = body || detail;
      }
      if (response.status === 404) {
        throw new Error(
          `PDF export route not found. Restart the backend with "uv run uvicorn web.backend.main:app --host 127.0.0.1 --port 8000 --reload".`
        );
      }
      throw new Error(detail);
    }
    return response.blob();
  },

  async uploadTemporaryChatFiles(sessionId, files) {
    const formData = new FormData();
    formData.append('session_id', sessionId);
    files.forEach((file) => formData.append('files', file));
    const response = await fetch(`${API_BASE}/api/chat/files`, {
      method: 'POST',
      body: formData
    });
    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.detail || `HTTP ${response.status}`);
    }
    return result;
  },

  async clearTemporaryChatFiles(sessionId) {
    const response = await fetch(`${API_BASE}/api/chat/files/clear`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId })
    });
    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.detail || `HTTP ${response.status}`);
    }
    return result;
  },

  async removeTemporaryChatFile(sessionId, fileId) {
    const response = await fetch(`${API_BASE}/api/chat/files/remove`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId, file_id: fileId })
    });
    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.detail || `HTTP ${response.status}`);
    }
    return result;
  },

  async importChatMemory(sessionId, messages) {
    const response = await fetch(`${API_BASE}/api/chat/memory/import`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId, messages })
    });
    return readJson(response);
  },

  async clearChatMemory(sessionId) {
    const response = await fetch(
      `${API_BASE}/api/chat/memory/${encodeURIComponent(sessionId)}`,
      { method: 'DELETE' }
    );
    return readJson(response);
  },

  async getBasicInfo() {
    try {
      const res = await fetch(`${API_BASE}/api/basic/info`);
      if (!res.ok) return null;
      return await res.json();
    } catch {
      return null;
    }
  },

  async searchBasicQna(query, limit = 5) {
    const res = await fetch(`${API_BASE}/api/basic/search`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, limit })
    });
    return readJson(res);
  },

  async getCollections() {
    try {
      const res = await fetch(`${API_BASE}/api/knowledge/collections`);
      return await res.json();
    } catch {
      return [];
    }
  },

  async searchKnowledge(query, collectionName) {
    const res = await fetch(`${API_BASE}/api/knowledge/search`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, collection_name: collectionName })
    });
    return readJson(res);
  },

  async uploadKnowledge(file, collectionName) {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('collection_name', collectionName);

    const res = await fetch(`${API_BASE}/api/knowledge/upload`, {
      method: 'POST',
      body: formData
    });
    return readJson(res);
  },

  async deleteCollection(collectionName) {
    const res = await fetch(`${API_BASE}/api/knowledge/collections/${encodeURIComponent(collectionName)}`, {
      method: 'DELETE'
    });
    return readJson(res);
  },

  async getPlanner() {
    try {
      const res = await fetch(`${API_BASE}/api/planner/plan`);
      return await readJson(res);
    } catch {
      return null;
    }
  },

  async steerPlanner(instruction, autoSteer = null) {
    const res = await fetch(`${API_BASE}/api/planner/steer`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ instruction, auto_steer: autoSteer })
    });
    return readJson(res);
  },

  async getGates() {
    try {
      const res = await fetch(`${API_BASE}/api/gates/pending`);
      return await readJson(res);
    } catch {
      return [];
    }
  },

  async submitGateDecision(gateId, decision, flags = [], customPatch = null) {
    const res = await fetch(`${API_BASE}/api/gates/${gateId}/decision`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        decision,
        injected_flags: flags,
        custom_patch: customPatch
      })
    });
    return readJson(res);
  },

  async getSystemStats() {
    try {
      const res = await fetch(`${API_BASE}/api/system/stats`);
      return await readJson(res);
    } catch {
      return null;
    }
  }
};
