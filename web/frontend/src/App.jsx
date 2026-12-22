import React, { useCallback, useEffect, useRef, useState } from 'react';
import HarmonicHeader from './components/HarmonicHeader';
import AgentChat from './components/AgentChat';
import InspectorPanel from './components/InspectorPanel';
import SecurityVaultModal from './components/SecurityVaultModal';
import SavedChatsModal from './components/SavedChatsModal';
import { apiService } from './services/api';
import { cryptoVault } from './utils/cryptoVault';
import { saveBlobFile, saveTextFile, formatChatMarkdown } from './utils/chatExport';
import {
  buildChatRecord,
  deleteSavedChat,
  loadSavedChats,
  parseChatRecord,
  saveChatToBrowser
} from './utils/chatMemory';

// Cheap signature of the visible conversation: messages only append or update
// their last item while streaming, so length + last content size is enough.
function chatSignature(messages) {
  if (!messages.length) return '';
  const last = messages[messages.length - 1];
  return `${messages.length}:${last?.content?.length ?? 0}`;
}

export default function App() {
  const [activeModel, setActiveModel] = useState('openrouter/free');
  const [models, setModels] = useState([]);
  const [apiHealth, setApiHealth] = useState(null);
  const [hasVault, setHasVault] = useState(() => cryptoVault.hasVault());
  const [vaultKeys, setVaultKeys] = useState({ openrouter: '', gemini: '', freeai: '' });
  const [vaultModalOpen, setVaultModalOpen] = useState(false);
  const [chatMode, setChatMode] = useState('agent'); // 'basic' | 'agent'
  const [basicInfo, setBasicInfo] = useState(null);
  const [permissionMode, setPermissionMode] = useState('safe'); // 'strict' | 'safe' | 'auto'
  const [permissionsQueue, setPermissionsQueue] = useState([]);
  const [messages, setMessages] = useState([]);
  const [isGenerating, setIsGenerating] = useState(false);
  const [inspectorOpen, setInspectorOpen] = useState(false); // Closed by default
  const [activeInspectorTab, setActiveInspectorTab] = useState('permissions');
  const [permissionError, setPermissionError] = useState('');
  const [chatSessionId, setChatSessionId] = useState(() => crypto.randomUUID());
  const [savedChats, setSavedChats] = useState(() => loadSavedChats());
  const [savedChatsOpen, setSavedChatsOpen] = useState(false);
  const [memoryNotice, setMemoryNotice] = useState('');
  const [savedSignature, setSavedSignature] = useState('');

  const currentSignature = chatSignature(messages);
  const isChatUnsaved = currentSignature !== '' && currentSignature !== savedSignature;

  const abortControllerRef = useRef(null);
  const memoryNoticeTimerRef = useRef(null);

  const showMemoryNotice = useCallback((text) => {
    setMemoryNotice(text);
    if (memoryNoticeTimerRef.current) clearTimeout(memoryNoticeTimerRef.current);
    memoryNoticeTimerRef.current = setTimeout(() => setMemoryNotice(''), 3500);
  }, []);

  useEffect(() => () => {
    if (memoryNoticeTimerRef.current) clearTimeout(memoryNoticeTimerRef.current);
  }, []);

  const checkHealth = useCallback(async () => {
    const health = await apiService.getHealth();
    setApiHealth(health);
  }, []);

  const loadModels = useCallback(async () => {
    const [list, active] = await Promise.all([
      apiService.getModels(),
      apiService.getActiveModel()
    ]);
    setModels(Array.isArray(list) ? list : []);
    if (active?.active_model_id) setActiveModel(active.active_model_id);
  }, []);

  const loadVault = useCallback(async () => {
    if (cryptoVault.hasVault() && !cryptoVault.requiresPassphrase()) {
      const keys = await cryptoVault.loadKeys();
      if (keys) setVaultKeys({ openrouter: '', gemini: '', freeai: '', ...keys });
    }
  }, []);

  const loadBasicInfo = useCallback(async () => {
    const info = await apiService.getBasicInfo();
    if (info) setBasicInfo(info);
  }, []);

  // Initial loads: these async loaders update state only after their awaits resolve.
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    checkHealth();
    loadModels();
    loadVault();
    loadBasicInfo();
    const timer = setInterval(() => {
      if (!document.hidden) checkHealth();
    }, 8000);
    return () => clearInterval(timer);
  }, [checkHealth, loadModels, loadVault, loadBasicInfo]);

  // Ask before losing an unsaved conversation. Browsers show their own generic
  // wording; custom text is intentionally ignored by them.
  useEffect(() => {
    if (!isChatUnsaved) return undefined;
    const warnBeforeUnload = (event) => {
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', warnBeforeUnload);
    return () => window.removeEventListener('beforeunload', warnBeforeUnload);
  }, [isChatUnsaved]);

  // Cleanup runs on pagehide (after the user confirms leaving), so cancelling
  // the unload prompt does not wipe the chat state. Skip bfcache navigations.
  useEffect(() => {
    const clearSessionState = (event) => {
      if (event.persisted) return;
      const payload = new Blob(
        [JSON.stringify({ session_id: chatSessionId })],
        { type: 'application/json' }
      );
      navigator.sendBeacon(`${apiService.baseUrl}/api/chat/files/clear`, payload);
      navigator.sendBeacon(`${apiService.baseUrl}/api/chat/memory/clear`, payload);
    };
    window.addEventListener('pagehide', clearSessionState);
    return () => window.removeEventListener('pagehide', clearSessionState);
  }, [chatSessionId]);

  const handleChangeChatMode = useCallback((mode) => {
    setChatMode(mode);
    if (mode === 'basic') {
      setPermissionsQueue([]);
      setPermissionError('');
    }
  }, []);

  const handleSelectModel = useCallback(async (modelId) => {
    setActiveModel(modelId);
    try {
      await apiService.selectModel(modelId);
    } catch (error) {
      console.warn('Model switch failed:', error);
    }
  }, []);

  const handleVaultUpdated = useCallback((keys) => {
    setVaultKeys((current) => ({ ...current, ...keys }));
    setHasVault(cryptoVault.hasVault());
  }, []);

  const openVault = useCallback(() => setVaultModalOpen(true), []);
  const closeVault = useCallback(() => setVaultModalOpen(false), []);
  const toggleInspector = useCallback(() => setInspectorOpen((open) => !open), []);
  const closeInspector = useCallback(() => setInspectorOpen(false), []);
  const uploadFiles = useCallback(
    (files) => apiService.uploadTemporaryChatFiles(chatSessionId, files),
    [chatSessionId]
  );
  const removeUploadedFile = useCallback(
    (fileId) => apiService.removeTemporaryChatFile(chatSessionId, fileId),
    [chatSessionId]
  );

  const handleSaveChatToDevice = useCallback(async () => {
    try {
      const record = buildChatRecord(messages, chatSessionId);
      const date = new Date().toISOString().slice(0, 10);
      const result = await saveTextFile(
        `omni-chat-memory-${date}.json`,
        JSON.stringify(record, null, 2),
        'application/json;charset=utf-8',
        'json'
      );
      if (result !== 'cancelled') {
        setSavedSignature(chatSignature(messages));
        showMemoryNotice('Chat memory saved to your device.');
      }
    } catch (error) {
      showMemoryNotice(error.message);
    }
  }, [messages, chatSessionId, showMemoryNotice]);

  const handleSaveChatToBrowser = useCallback(() => {
    try {
      const record = buildChatRecord(messages, chatSessionId);
      setSavedChats(saveChatToBrowser(record));
      setSavedSignature(chatSignature(messages));
      showMemoryNotice('Chat saved in this browser.');
    } catch (error) {
      showMemoryNotice(error.message);
    }
  }, [messages, chatSessionId, showMemoryNotice]);

  const handleContinueSavedChat = useCallback(async (record) => {
    const newSessionId = crypto.randomUUID();
    try {
      await apiService.importChatMemory(newSessionId, record.messages);
    } catch (error) {
      showMemoryNotice(`Could not restore memory: ${error.message}`);
      return;
    }

    const restored = record.messages.map((message) => ({
      id: crypto.randomUUID(),
      role: message.role,
      content: message.content,
      timestamp: message.timestamp || new Date().toLocaleTimeString(),
      model: message.model || undefined,
      resolvedModel: message.resolvedModel || undefined
    }));
    setMessages(restored);
    setSavedSignature(chatSignature(restored));
    setPermissionsQueue([]);
    setPermissionError('');
    setChatSessionId(newSessionId);
    setSavedChatsOpen(false);
    showMemoryNotice('Chat restored. Continue where you left off.');
  }, [showMemoryNotice]);

  const handleImportChatFile = useCallback(async (file) => {
    try {
      const record = parseChatRecord(await file.text());
      await handleContinueSavedChat(record);
    } catch (error) {
      showMemoryNotice(error.message);
    }
  }, [handleContinueSavedChat, showMemoryNotice]);

  const handleExportSavedChat = useCallback(async (record) => {
    try {
      const date = record.savedAt?.slice(0, 10) || new Date().toISOString().slice(0, 10);
      await saveTextFile(
        `omni-chat-memory-${date}.json`,
        JSON.stringify(record, null, 2),
        'application/json;charset=utf-8',
        'json'
      );
    } catch (error) {
      showMemoryNotice(`Export failed: ${error.message}`);
    }
  }, [showMemoryNotice]);

  const handleDeleteSavedChat = useCallback((id) => {
    try {
      const target = savedChats.find((chat) => chat.id === id);
      setSavedChats(deleteSavedChat(id));
      // Deleting the copy that matched this chat makes it unsaved again.
      if (target?.sessionId === chatSessionId) setSavedSignature('');
    } catch (error) {
      showMemoryNotice(`Could not delete saved chat: ${error.message}`);
    }
  }, [savedChats, chatSessionId, showMemoryNotice]);

  const handleSendMessage = useCallback((query, attachments = []) => {
    const userMsg = {
      id: crypto.randomUUID(),
      role: 'user',
      content: query,
      attachments: attachments.map(({ id, name }) => ({ id, name })),
      timestamp: new Date().toLocaleTimeString()
    };

    const isBasic = chatMode === 'basic';
    const agentMsgId = crypto.randomUUID();
    const placeholderAgentMsg = {
      id: agentMsgId,
      role: 'assistant',
      content: '',
      model: isBasic ? 'predefined-kb' : activeModel,
      reasoning: isBasic ? null : 'Evaluating available tool protocol (Local ChromaDB -> DuckDuckGo -> Page Reader)...',
      tools: [],
      kbMatch: null,
      timestamp: new Date().toLocaleTimeString()
    };

    setMessages((prev) => [...prev, userMsg, placeholderAgentMsg]);
    setIsGenerating(true);

    // Batch streamed tokens into at most one state update per animation frame.
    let pendingTokens = '';
    let frameId = null;

    const flushTokens = () => {
      frameId = null;
      if (!pendingTokens) return;
      const chunk = pendingTokens;
      pendingTokens = '';
      setMessages((prev) => {
        const updated = [...prev];
        const lastIdx = updated.length - 1;
        if (lastIdx >= 0 && updated[lastIdx].role === 'assistant') {
          updated[lastIdx] = {
            ...updated[lastIdx],
            content: updated[lastIdx].content + chunk
          };
        }
        return updated;
      });
    };

    const settleTokens = () => {
      if (frameId !== null) {
        cancelAnimationFrame(frameId);
        frameId = null;
      }
      flushTokens();
    };

    const abortFn = apiService.streamChat({
      query,
      modelId: activeModel,
      keys: vaultKeys,
      mode: chatMode,
      permissionMode,
      sessionId: chatSessionId,
      fileIds: attachments.map((file) => file.id),
      onStart: () => {},
      onToken: (token) => {
        pendingTokens += token;
        if (frameId === null) frameId = requestAnimationFrame(flushTokens);
      },
      onToolCall: (toolData) => {
        const toolName = toolData.tool;
        const toolArgs = toolData.args;
        const risk = toolData.risk || 'medium';
        const status = toolData.permission_status || 'pending';
        if (status !== 'pending') return;

        const toolId = toolData.gate_id || `tool_${crypto.randomUUID()}`;

        setInspectorOpen(true);
        setActiveInspectorTab('permissions');

        const toolRecord = {
          id: toolId,
          gateId: toolData.gate_id,
          tool: toolName,
          args: toolArgs,
          risk,
          status,
          timestamp: new Date().toLocaleTimeString()
        };

        // Add to inspector queue
        setPermissionsQueue((prev) => [toolRecord, ...prev]);
      },
      onMeta: (resolvedModel) => {
        if (resolvedModel) {
          setMessages((prev) => {
            const updated = [...prev];
            const lastIdx = updated.length - 1;
            if (lastIdx >= 0 && updated[lastIdx].role === 'assistant') {
              updated[lastIdx] = {
                ...updated[lastIdx],
                resolvedModel: resolvedModel
              };
            }
            return updated;
          });
        }
      },
      onToolResult: () => {
        // Tool output is already reflected in the assistant message stream.
      },
      onKbMatch: (kbMatch) => {
        setMessages((prev) => {
          const updated = [...prev];
          const lastIdx = updated.length - 1;
          if (lastIdx >= 0 && updated[lastIdx].role === 'assistant') {
            updated[lastIdx] = { ...updated[lastIdx], kbMatch };
          }
          return updated;
        });
      },
      onDone: (doneData) => {
        if (doneData?.kb_match) {
          setMessages((prev) => {
            const updated = [...prev];
            const lastIdx = updated.length - 1;
            if (lastIdx >= 0 && updated[lastIdx].role === 'assistant') {
              updated[lastIdx] = { ...updated[lastIdx], kbMatch: doneData.kb_match };
            }
            return updated;
          });
        }
        settleTokens();
        setIsGenerating(false);
        if (doneData && doneData.resolved_model) {
          setMessages((prev) => {
            const updated = [...prev];
            const lastIdx = updated.length - 1;
            if (lastIdx >= 0 && updated[lastIdx].role === 'assistant') {
              updated[lastIdx] = {
                ...updated[lastIdx],
                resolvedModel: doneData.resolved_model
              };
            }
            return updated;
          });
        }
      },
      onError: (err) => {
        settleTokens();
        setIsGenerating(false);
        setPermissionsQueue((prev) => prev.filter((item) => item.status !== 'pending'));
        setMessages((prev) => {
          const updated = [...prev];
          const lastIdx = updated.length - 1;
          if (lastIdx >= 0 && updated[lastIdx].role === 'assistant') {
            updated[lastIdx] = {
              ...updated[lastIdx],
              content: updated[lastIdx].content + `\n\n**Error:** ${err}`
            };
          }
          return updated;
        });
      }
    });

    abortControllerRef.current = () => {
      abortFn();
      settleTokens();
    };
  }, [activeModel, chatMode, chatSessionId, permissionMode, vaultKeys]);

  const handleStopGeneration = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current();
      setIsGenerating(false);
      setPermissionsQueue((prev) => prev.filter((item) => item.status !== 'pending'));
    }
  };

  const handleToolDecision = async (toolId, decision) => {
    const tool = permissionsQueue.find((item) => item.id === toolId);
    if (!tool?.gateId) {
      setPermissionError('This permission request is no longer active. Try sending your request again.');
      return;
    }

    try {
      setPermissionError('');
      await apiService.submitToolDecision(tool.gateId, decision);
      const status = decision === 'approve' ? 'approved' : 'rejected';
      setPermissionsQueue((prev) =>
        prev.map((item) => (item.id === toolId ? { ...item, status } : item))
      );
    } catch (error) {
      setPermissionError(`Could not ${decision} ${tool.tool}: ${error.message}`);
    }
  };

  const handleApproveTool = (toolId) => handleToolDecision(toolId, 'approve');
  const handleRejectTool = (toolId) => handleToolDecision(toolId, 'reject');

  const handleApproveAllTools = async () => {
    await Promise.all(
      permissionsQueue
        .filter((tool) => tool.status === 'pending')
        .map((tool) => handleToolDecision(tool.id, 'approve'))
    );
  };

  const handleRejectAllTools = async () => {
    await Promise.all(
      permissionsQueue
        .filter((tool) => tool.status === 'pending')
        .map((tool) => handleToolDecision(tool.id, 'reject'))
    );
  };

  const handleClearResolvedTools = useCallback(() => {
    setPermissionsQueue((prev) => prev.filter((item) => item.status === 'pending'));
  }, []);

  const handleClearChat = async () => {
    abortControllerRef.current?.();
    abortControllerRef.current = null;
    setIsGenerating(false);
    setPermissionsQueue([]);
    setPermissionError('');
    setMessages([]);
    setSavedSignature('');
    const previousSessionId = chatSessionId;
    setChatSessionId(crypto.randomUUID());
    try {
      await Promise.all([
        apiService.clearTemporaryChatFiles(previousSessionId),
        apiService.clearChatMemory(previousSessionId)
      ]);
    } catch (error) {
      setPermissionError(`Could not clear chat state: ${error.message}`);
    }
  };

  const handleExportMessages = async (format, selectedMessages) => {
    const exportMessages = selectedMessages ?? messages;
    const date = new Date().toISOString().slice(0, 10);
    if (format === 'md') {
      return saveTextFile(
        `omni-chat-${date}.md`,
        formatChatMarkdown(exportMessages),
        'text/markdown;charset=utf-8',
        'md'
      );
    } else if (format === 'json') {
      return saveTextFile(
        `omni-chat-${date}.json`,
        JSON.stringify({ exportedAt: new Date().toISOString(), messages: exportMessages }, null, 2),
        'application/json;charset=utf-8',
        'json'
      );
    } else if (format === 'pdf') {
      const pdf = await apiService.exportChatPdf(formatChatMarkdown(exportMessages));
      return saveBlobFile(pdf, `omni-chat-${date}.pdf`, 'pdf');
    }
    return 'cancelled';
  };

  return (
    <div className="flex flex-col h-screen w-screen overflow-hidden bg-[#10141a] text-[#dfe2eb]">
      {/* Top Header */}
      <HarmonicHeader
        activeModel={activeModel}
        onSelectModel={handleSelectModel}
        models={models}
        hasVault={hasVault}
        onOpenVault={openVault}
        apiHealth={apiHealth}
        chatMode={chatMode}
        onChangeChatMode={handleChangeChatMode}
        basicInfo={basicInfo}
        permissionMode={permissionMode}
        onChangePermissionMode={setPermissionMode}
        inspectorOpen={inspectorOpen}
        onToggleInspector={toggleInspector}
      />

      {/* Main Studio Area */}
      <div className="flex flex-1 overflow-hidden relative">
        <AgentChat
          key={chatSessionId}
          messages={messages}
          onSendMessage={handleSendMessage}
          onStopGeneration={handleStopGeneration}
          isGenerating={isGenerating}
          activeModel={activeModel}
          chatMode={chatMode}
          basicInfo={basicInfo}
          onClearChat={handleClearChat}
          onExportMessages={handleExportMessages}
          onUploadFiles={uploadFiles}
          onRemoveUploadedFile={removeUploadedFile}
          onOpenVault={openVault}
          isChatUnsaved={isChatUnsaved}
          onSaveChatToDevice={handleSaveChatToDevice}
          onSaveChatToBrowser={handleSaveChatToBrowser}
          onOpenSavedChats={() => setSavedChatsOpen(true)}
          onImportChatFile={handleImportChatFile}
        />

        {/* Collapsible Inspector Sidebar */}
        <InspectorPanel
          permissionsQueue={permissionsQueue}
          onApproveTool={handleApproveTool}
          onRejectTool={handleRejectTool}
          onApproveAll={handleApproveAllTools}
          onRejectAll={handleRejectAllTools}
          onClearResolved={handleClearResolvedTools}
          permissionError={permissionError}
          activeTab={activeInspectorTab}
          onTabChange={setActiveInspectorTab}
          hasVault={hasVault}
          onOpenVault={openVault}
          isOpen={inspectorOpen}
          onToggle={closeInspector}
        />
      </div>

      {/* Security Vault Modal (Web Crypto AES-GCM) */}
      {vaultModalOpen && (
        <SecurityVaultModal
          onClose={closeVault}
          onVaultUpdated={handleVaultUpdated}
          currentKeys={vaultKeys}
        />
      )}

      {/* Saved chat memory (browser cache / import / export) */}
      {savedChatsOpen && (
        <SavedChatsModal
          chats={savedChats}
          onClose={() => setSavedChatsOpen(false)}
          onContinue={handleContinueSavedChat}
          onExport={handleExportSavedChat}
          onDelete={handleDeleteSavedChat}
          onImportFile={handleImportChatFile}
        />
      )}

      {memoryNotice && (
        <div
          role="status"
          className="fixed bottom-4 right-4 z-50 max-w-sm rounded-lg border border-[#38bdf8]/30 bg-[#181c22]/95 px-3 py-2 text-xs font-mono text-[#8ed5ff] shadow-xl"
        >
          {memoryNotice}
        </div>
      )}
    </div>
  );
}
