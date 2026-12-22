import React, { memo, useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Send, Square, Sparkles, Terminal, MoreHorizontal, RotateCw,
  Bot, User, Shield, Database, FileText, Globe, CheckCircle2,
  RotateCcw, Copy, Check, Circle, Plus, X, ExternalLink,
  Image as ImageIcon, Cpu, FileUp, Archive, Download, BookOpen
} from 'lucide-react';
import Spinner from './Spinner';
import { imageFileName, saveImageFromUrl } from '../utils/chatExport';

// Enhanced Code Block Component with Copy Action
function CodeBlock({ inline, className, children, node: _node, ...props }) {
  const [copied, setCopied] = useState(false);
  const copiedTimerRef = useRef(null);
  const rawContent = String(children);
  const textContent = rawContent.replace(/\n$/, '');
  const match = /language-(\w+)/.exec(className || '');
  const language = match ? match[1] : '';
  // react-markdown v10 no longer guarantees the `inline` prop; fall back to a heuristic.
  const isInline = inline ?? (!className && !rawContent.includes('\n'));

  useEffect(() => () => {
    if (copiedTimerRef.current) clearTimeout(copiedTimerRef.current);
  }, []);

  if (isInline) {
    return (
      <code className="px-1.5 py-0.5 rounded bg-[#262a31] text-[#8ed5ff] font-mono text-xs border border-white/5" {...props}>
        {children}
      </code>
    );
  }

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(textContent);
      setCopied(true);
      copiedTimerRef.current = setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard access can be denied; the code stays selectable.
    }
  };

  return (
    <div className="relative my-3 rounded-xl overflow-hidden border border-[#31353c] bg-[#0a0e14]">
      {/* Code Header */}
      <div className="flex items-center justify-between px-3.5 py-1.5 bg-[#1c2026] border-b border-[#31353c] text-xs font-mono text-[#87929a]">
        <span className="text-[#38bdf8] font-bold">{language || 'code'}</span>
        <button
          onClick={handleCopy}
          className="flex items-center gap-1 hover:text-[#dfe2eb] transition-colors p-1 rounded"
          title="Copy code"
        >
          {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
          <span className="text-[11px]">{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className="p-3.5 overflow-x-auto font-mono text-xs text-[#dfe2eb] leading-relaxed">
        <code className={className} {...props}>
          {children}
        </code>
      </pre>
    </div>
  );
}

// Enhanced Image Component with Caption & Save-to-device action
function MarkdownImage({ src, alt }) {
  const [hasError, setHasError] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [saveNotice, setSaveNotice] = useState('');

  const handleSave = async () => {
    if (isSaving) return;
    setIsSaving(true);
    setSaveNotice('');
    try {
      const result = await saveImageFromUrl(src, imageFileName(src, alt));
      if (result === 'downloaded') setSaveNotice('Image downloaded (save dialog unavailable).');
    } catch (error) {
      setSaveNotice(`Could not save image: ${error.message}`);
    } finally {
      setIsSaving(false);
    }
  };

  if (hasError) {
    return (
      <div className="my-3 p-3 rounded-xl bg-[#181c22] border border-[#ffb4ab]/30 flex items-center gap-2 text-xs text-[#ffb4ab] font-mono">
        <ImageIcon aria-hidden="true" className="w-4 h-4 shrink-0" />
        <span>Failed to load image: {alt || src}</span>
      </div>
    );
  }

  return (
    <div className="my-3 rounded-xl overflow-hidden border border-[#31353c] bg-[#0a0e14] max-w-xl shadow-lg">
      <div className="relative group">
        <img
          src={src}
          alt={alt || 'Agent output visual'}
          loading="lazy"
          onError={() => setHasError(true)}
          className="w-full object-cover max-h-96 hover:opacity-95 transition-opacity"
        />
        <button
          type="button"
          onClick={handleSave}
          disabled={isSaving}
          aria-label="Save image to device"
          title="Save image to device"
          className="absolute right-2 top-2 flex items-center gap-1.5 rounded-lg border border-white/10 bg-[#181c22]/90 px-2 py-1.5 text-[11px] font-mono text-[#8ed5ff] backdrop-blur transition-opacity opacity-0 group-hover:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100 disabled:opacity-60 disabled:pointer-events-none"
        >
          {isSaving
            ? <Spinner className="h-3 w-3" />
            : <Download aria-hidden="true" className="h-3 w-3" />}
          <span>{isSaving ? 'Saving…' : 'Save'}</span>
        </button>
      </div>
      {alt && (
        <div className="px-3 py-1.5 bg-[#1c2026] text-xs font-mono text-[#87929a] border-t border-[#31353c]">
          {alt}
        </div>
      )}
      {saveNotice && (
        <div role="status" className="px-3 py-1.5 bg-[#1c2026] text-[11px] font-mono text-[#ffc174] border-t border-[#31353c]">
          {saveNotice}
        </div>
      )}
    </div>
  );
}

const REMARK_PLUGINS = [remarkGfm];

// Hoisted so ReactMarkdown does not receive fresh plugin/component objects on every render.
const MARKDOWN_COMPONENTS = {
  code: CodeBlock,
  img: MarkdownImage,
  // Table Components
  table: ({ children }) => (
    <div className="my-4 overflow-x-auto rounded-xl border border-[#31353c] shadow-md">
      <table className="w-full text-left text-xs text-[#dfe2eb] border-collapse">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }) => (
    <thead className="bg-[#1c2026] text-[#8ed5ff] font-mono border-b border-[#31353c]">
      {children}
    </thead>
  ),
  tbody: ({ children }) => (
    <tbody className="divide-y divide-[#31353c]/40 font-sans">
      {children}
    </tbody>
  ),
  tr: ({ children }) => (
    <tr className="hover:bg-[#262a31]/40 transition-colors">
      {children}
    </tr>
  ),
  th: ({ children }) => (
    <th className="p-3 font-bold tracking-wider uppercase text-[11px] text-[#38bdf8]">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="p-3 text-xs leading-normal">
      {children}
    </td>
  ),
  // Links with security target="_blank" and rel
  a: ({ href, children }) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="text-[#38bdf8] hover:text-[#8ed5ff] underline underline-offset-2 break-all font-mono text-xs inline-flex items-center gap-1"
    >
      <span>{children}</span>
      <ExternalLink aria-hidden="true" className="w-3 h-3 inline-block opacity-70" />
    </a>
  ),
  // Headings
  h1: ({ children }) => (
    <h1 className="text-xl font-bold text-[#38bdf8] font-mono mt-4 mb-2 pb-1 border-b border-[#31353c]">
      {children}
    </h1>
  ),
  h2: ({ children }) => (
    <h2 className="text-lg font-bold text-[#8ed5ff] font-mono mt-3.5 mb-2">
      {children}
    </h2>
  ),
  h3: ({ children }) => (
    <h3 className="text-base font-semibold text-[#8ed5ff] font-mono mt-3 mb-1.5">
      {children}
    </h3>
  ),
  h4: ({ children }) => (
    <h4 className="text-sm font-semibold text-[#dfe2eb] mt-2 mb-1">
      {children}
    </h4>
  ),
  // Paragraphs & Lists
  p: ({ children }) => (
    <p className="mb-2 text-sm text-[#dfe2eb] leading-relaxed">
      {children}
    </p>
  ),
  ul: ({ children }) => (
    <ul className="list-disc pl-5 my-2 space-y-1 text-sm text-[#dfe2eb]">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="list-decimal pl-5 my-2 space-y-1 text-sm text-[#dfe2eb]">
      {children}
    </ol>
  ),
  li: ({ children }) => (
    <li className="leading-relaxed">
      {children}
    </li>
  ),
  blockquote: ({ children }) => (
    <blockquote className="my-3 pl-3.5 border-l-2 border-[#38bdf8] text-[#87929a] italic bg-[#10141a]/60 py-1 rounded-r-lg text-sm">
      {children}
    </blockquote>
  ),
  hr: () => <hr className="my-4 border-[#31353c]" />
};

// Only the streaming message changes per token, so memoizing by content string
// skips re-parsing every completed message's Markdown.
const MarkdownContent = memo(function MarkdownContent({ content }) {
  return (
    <ReactMarkdown remarkPlugins={REMARK_PLUGINS} components={MARKDOWN_COMPONENTS}>
      {content}
    </ReactMarkdown>
  );
});

export default function AgentChat({
  messages,
  onSendMessage,
  onStopGeneration,
  isGenerating,
  activeModel,
  chatMode = 'agent',
  basicInfo,
  onClearChat,
  onExportMessages,
  onUploadFiles,
  onRemoveUploadedFile,
  onOpenVault,
  isChatUnsaved,
  onSaveChatToDevice,
  onSaveChatToBrowser,
  onOpenSavedChats,
  onImportChatFile
}) {
  const [input, setInput] = useState('');
  const [showAllTopics, setShowAllTopics] = useState(false);
  const [selectedMessageIds, setSelectedMessageIds] = useState([]);
  const [actionNotice, setActionNotice] = useState('');
  const [chatActionsOpen, setChatActionsOpen] = useState(false);
  const [uploadedFiles, setUploadedFiles] = useState([]);
  const [indexedFiles, setIndexedFiles] = useState([]);
  const [isUploading, setIsUploading] = useState(false);
  const [removingFileIds, setRemovingFileIds] = useState([]);
  const [uploadNotice, setUploadNotice] = useState('');
  const [exportingFormats, setExportingFormats] = useState([]);
  const exportingRef = useRef([]);
  const [isResetting, setIsResetting] = useState(false);
  const [resetConfirm, setResetConfirm] = useState(false);
  const resetConfirmTimerRef = useRef(null);
  const messagesEndRef = useRef(null);
  const timelineRef = useRef(null);
  const chatActionsRef = useRef(null);
  const fileInputRef = useRef(null);
  const memoryInputRef = useRef(null);
  const stickToBottomRef = useRef(true);
  const isBasic = chatMode === 'basic';
  const basicCategories = basicInfo?.categories || [];
  const basicSampleQuestions = basicCategories
    .flatMap((category) => category.sample_questions || [])
    .slice(0, 6);

  const handleTimelineScroll = () => {
    const timeline = timelineRef.current;
    if (!timeline) return;
    stickToBottomRef.current =
      timeline.scrollHeight - timeline.scrollTop - timeline.clientHeight < 120;
  };

  // Follow new output only when the user is already near the bottom, and coalesce
  // token-by-token updates into one scroll per animation frame.
  useEffect(() => {
    if (!stickToBottomRef.current) return undefined;
    const frame = requestAnimationFrame(() => {
      messagesEndRef.current?.scrollIntoView({ block: 'end' });
    });
    return () => cancelAnimationFrame(frame);
  }, [messages]);

  // Close the conversation actions menu on outside click or Escape.
  useEffect(() => () => {
    if (resetConfirmTimerRef.current) clearTimeout(resetConfirmTimerRef.current);
  }, []);

  useEffect(() => {
    if (!chatActionsOpen) return undefined;
    const handlePointerDown = (event) => {
      if (!chatActionsRef.current?.contains(event.target)) setChatActionsOpen(false);
    };
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') setChatActionsOpen(false);
    };
    document.addEventListener('pointerdown', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [chatActionsOpen]);

  const sendMessage = (query, sourceFiles = indexedFiles) => {
    onSendMessage(query, sourceFiles);
  };

  // Files are scoped to one message; detach them so the next message does not
  // silently reuse the previous attachments.
  const sendOneOffMessage = (query) => {
    sendMessage(query);
    setUploadedFiles([]);
    setIndexedFiles([]);
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!input.trim() || isGenerating || isUploading || removingFileIds.length > 0) return;
    const query = input.trim();
    setInput('');
    sendOneOffMessage(query);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  };

  const copyMessages = async (targetMessages) => {
    try {
      const text = targetMessages.length === 1
        ? targetMessages[0].content || ''
        : targetMessages.map((message) =>
          `${message.role === 'user' ? 'You' : 'OMNI'}:\n${message.content || ''}`
        ).join('\n\n');
      await navigator.clipboard.writeText(
        text
      );
      setActionNotice(`Copied ${targetMessages.length} message${targetMessages.length === 1 ? '' : 's'}.`);
    } catch (error) {
      setActionNotice(`Copy failed: ${error.message}`);
    }
  };

  const selectedMessages = messages.filter((message, index) =>
    selectedMessageIds.includes(message.id ?? index)
  );

  // Each format is independent: a slow PDF export must not block MD/JSON.
  const runExport = async (format, scopedMessages, successNotice) => {
    if (exportingRef.current.includes(format)) return;
    exportingRef.current = [...exportingRef.current, format];
    setExportingFormats(exportingRef.current);
    setActionNotice(`Preparing ${format.toUpperCase()} export…`);
    try {
      const result = await onExportMessages(format, scopedMessages);
      setActionNotice(
        result === 'cancelled'
          ? `${format.toUpperCase()} export cancelled.`
          : successNotice
      );
    } catch (error) {
      setActionNotice(`${format.toUpperCase()} export failed: ${error.message}`);
    } finally {
      exportingRef.current = exportingRef.current.filter((item) => item !== format);
      setExportingFormats(exportingRef.current);
    }
  };

  const exportMessages = (format) =>
    runExport(
      format,
      selectedMessages,
      `Exported ${selectedMessages.length} selected message${selectedMessages.length === 1 ? '' : 's'}.`
    );

  const exportConversation = (format) =>
    runExport(format, null, 'Exported the full conversation.');

  const handleFilesSelected = async (event) => {
    const files = Array.from(event.target.files || []);
    event.target.value = '';
    if (!files.length) return;

    const unsupported = files.filter((file) => !/\.(pdf|md|json)$/i.test(file.name));
    if (unsupported.length) {
      setUploadNotice(`Unsupported file type: ${unsupported.map((file) => file.name).join(', ')}`);
      return;
    }

    setIsUploading(true);
    setUploadNotice('');
    try {
      const result = await onUploadFiles(files);
      if (
        !Array.isArray(result.files)
        || !Array.isArray(result.file_ids)
        || result.files.length !== result.file_ids.length
      ) {
        throw new Error('The server returned an invalid temporary-file response.');
      }
      const addedFiles = result.files.map((name, index) => ({
        id: result.file_ids[index],
        name
      }));
      setUploadedFiles((current) => [...current, ...addedFiles]);
      setIndexedFiles((current) => [...current, ...addedFiles]);
      setUploadNotice(`Added ${result.files.length} file${result.files.length === 1 ? '' : 's'} for this chat.`);
    } catch (error) {
      setUploadNotice(`Upload failed: ${error.message}`);
    } finally {
      setIsUploading(false);
    }
  };

  const handleRemoveUploadedFile = async (file) => {
    setRemovingFileIds((current) => [...current, file.id]);
    try {
      await onRemoveUploadedFile(file.id);
      setUploadedFiles((current) => current.filter(({ id }) => id !== file.id));
      setIndexedFiles((current) => current.filter(({ id }) => id !== file.id));
      setUploadNotice(`Removed ${file.name} from this chat.`);
    } catch (error) {
      setUploadNotice(`Could not remove ${file.name}: ${error.message}`);
    } finally {
      setRemovingFileIds((current) => current.filter((id) => id !== file.id));
    }
  };

  const handleReset = async () => {
    if (isResetting) return;

    // Resetting discards the conversation: require a second click when it is unsaved.
    if (isChatUnsaved && !resetConfirm) {
      setResetConfirm(true);
      if (resetConfirmTimerRef.current) clearTimeout(resetConfirmTimerRef.current);
      resetConfirmTimerRef.current = setTimeout(() => setResetConfirm(false), 5000);
      return;
    }

    setResetConfirm(false);
    if (resetConfirmTimerRef.current) clearTimeout(resetConfirmTimerRef.current);
    setIsResetting(true);
    try {
      await onClearChat();
    } finally {
      setIsResetting(false);
    }
  };

  const toggleMessageSelection = (messageId) => {
    setSelectedMessageIds((current) =>
      current.includes(messageId)
        ? current.filter((id) => id !== messageId)
        : [...current, messageId]
    );
  };

  let latestUserMessageId;
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    if (messages[i].role === 'user') {
      latestUserMessageId = messages[i].id;
      break;
    }
  }

  return (
    <main aria-label="Chat" className="flex-1 flex flex-col h-full bg-[#10141a] overflow-hidden relative">
      {/* Messages Timeline */}
      <div
        ref={timelineRef}
        onScroll={handleTimelineScroll}
        aria-busy={isGenerating}
        className="flex-1 overflow-y-auto px-4 md:px-8 py-6 space-y-6"
      >
        {messages.length > 0 && (
          <div className="sticky top-0 z-10 flex justify-end">
            {actionNotice && selectedMessages.length === 0 && (
              <span role="status" className="mr-2 self-center text-xs text-[#87929a]">
                {actionNotice}
              </span>
            )}
            <div ref={chatActionsRef} className="relative">
              <button
                type="button"
                aria-label={isChatUnsaved ? 'Conversation actions (unsaved changes)' : 'Conversation actions'}
                aria-expanded={chatActionsOpen}
                aria-controls="chat-actions-menu"
                onClick={() => setChatActionsOpen((open) => !open)}
                className="relative rounded-lg border border-[#31353c] bg-[#10141a]/95 p-2 text-[#87929a] backdrop-blur hover:text-[#dfe2eb] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#38bdf8]"
              >
                <MoreHorizontal aria-hidden="true" className="h-4 w-4" />
                {isChatUnsaved && (
                  <span
                    aria-hidden="true"
                    title="Unsaved changes"
                    className="absolute -right-0.5 -top-0.5 h-2 w-2 rounded-full bg-[#f59e0b]"
                  />
                )}
              </button>
              {chatActionsOpen && (
                <div id="chat-actions-menu" className="absolute right-0 mt-1 flex min-w-40 flex-col rounded-lg border border-[#31353c] bg-[#181c22] p-1 shadow-xl">
                  <button
                    type="button"
                    onClick={() => {
                      copyMessages(messages);
                      setChatActionsOpen(false);
                    }}
                    className="rounded px-3 py-2 text-left text-xs text-[#dfe2eb] hover:bg-[#262a31]"
                  >
                    Copy conversation
                  </button>
                  <div className="my-1 border-t border-[#31353c]" />
                  {['md', 'pdf', 'json'].map((format) => (
                    <button
                      key={format}
                      type="button"
                      onClick={() => exportConversation(format)}
                      disabled={exportingFormats.includes(format)}
                      className="flex items-center gap-2 rounded px-3 py-2 text-left text-xs uppercase text-[#38bdf8] hover:bg-[#262a31] disabled:opacity-50 disabled:pointer-events-none"
                    >
                      {exportingFormats.includes(format) && <Spinner />}
                      Export full chat as {format}
                    </button>
                  ))}
                  <div className="my-1 border-t border-[#31353c]" />
                  <button
                    type="button"
                    onClick={() => {
                      onSaveChatToDevice();
                      setChatActionsOpen(false);
                    }}
                    className="rounded px-3 py-2 text-left text-xs text-[#dfe2eb] hover:bg-[#262a31]"
                  >
                    Save chat memory to device
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      onSaveChatToBrowser();
                      setChatActionsOpen(false);
                    }}
                    className="rounded px-3 py-2 text-left text-xs text-[#dfe2eb] hover:bg-[#262a31]"
                  >
                    Save chat memory to browser
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      onOpenSavedChats();
                      setChatActionsOpen(false);
                    }}
                    className="rounded px-3 py-2 text-left text-xs text-[#dfe2eb] hover:bg-[#262a31]"
                  >
                    Saved chats…
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      memoryInputRef.current?.click();
                      setChatActionsOpen(false);
                    }}
                    className="rounded px-3 py-2 text-left text-xs text-[#dfe2eb] hover:bg-[#262a31]"
                  >
                    Import chat memory…
                  </button>
                </div>
              )}
            </div>
          </div>
        )}
        {messages.length === 0 && isBasic ? (
          <div className="h-full flex flex-col items-center justify-center text-center max-w-2xl mx-auto p-6">
            <div className="w-16 h-16 rounded-3xl bg-emerald-400/10 border border-emerald-400/30 flex items-center justify-center text-emerald-400 mb-4 shadow-xl shadow-emerald-400/10">
              <BookOpen className="w-8 h-8" />
            </div>
            <h2 className="text-xl font-bold text-[#dfe2eb] mb-2 font-mono">OMNI Basic Mode</h2>
            <p className="text-sm text-[#87929a] mb-5 leading-relaxed">
              Offline Q&amp;A chatbot backed by <span className="text-emerald-400 font-mono">{basicInfo?.total_entries ?? '130+'}</span> predefined questions across {basicCategories.length || 16} topics. No API key, model, or internet required.
            </p>

            <div className="flex flex-wrap items-center justify-center gap-2 mb-5 max-w-xl">
              {(showAllTopics ? basicCategories : basicCategories.slice(0, 8)).map((category) => (
                <button
                  key={category.id}
                  type="button"
                  onClick={() => sendOneOffMessage(category.sample_questions?.[0] || category.label)}
                  title={category.description}
                  className="px-2.5 py-1.5 rounded-xl bg-[#181c22] border border-[#31353c] text-[11px] font-mono text-[#dfe2eb] hover:border-emerald-400/50 hover:text-emerald-300 transition-colors"
                >
                  {category.label}
                  <span className="ml-1.5 text-[#87929a]">{category.count}</span>
                </button>
              ))}
            </div>
            {basicCategories.length > 8 && (
              <button
                type="button"
                onClick={() => setShowAllTopics((open) => !open)}
                className="mb-5 text-[11px] font-mono text-[#87929a] hover:text-emerald-300 transition-colors"
              >
                {showAllTopics ? 'Show fewer topics' : `Browse all ${basicCategories.length} topics`}
              </button>
            )}

            <div className="w-full max-w-xl text-left">
              <div className="text-[10px] font-mono uppercase tracking-wider text-[#87929a] mb-2">Try asking</div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {(basicSampleQuestions.length
                  ? basicSampleQuestions
                  : ['What is Basic Mode?', 'How do I start the web version?', 'What permission modes exist?', 'What is RAG?']
                ).map((question) => (
                  <button
                    key={question}
                    type="button"
                    onClick={() => sendOneOffMessage(question)}
                    className="p-2.5 rounded-xl bg-[#181c22] border border-[#31353c] text-left text-xs text-[#dfe2eb] hover:border-emerald-400/50 hover:bg-[#1c2026] transition-all"
                  >
                    {question}
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center max-w-lg mx-auto p-6">
            <div className="w-16 h-16 rounded-3xl bg-[#38bdf8]/10 border border-[#38bdf8]/30 flex items-center justify-center text-[#38bdf8] mb-4 shadow-xl shadow-[#38bdf8]/10">
              <Sparkles className="w-8 h-8" />
            </div>
            <h2 className="text-xl font-bold text-[#dfe2eb] mb-2 font-mono">OMNI Harmonic Agent</h2>
            <p className="text-sm text-[#87929a] mb-6 leading-relaxed">
              Autonomous research agent with live vector recall, DuckDuckGo web extraction, rich markdown tables, and strict Human-in-the-Loop tool permission gating.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full text-xs font-mono">
              <button
                onClick={() => sendOneOffMessage("Show me a comparison table of OpenRouter, Gemini, and FreeAI with pros, cons, and latency.")}
                className="p-3 rounded-xl bg-[#181c22] border border-[#31353c] text-left hover:border-[#38bdf8]/50 hover:bg-[#1c2026] text-[#dfe2eb] transition-all"
              >
                <div className="flex items-center gap-1.5 text-[#38bdf8] font-bold mb-1">
                  <Database className="w-3.5 h-3.5" />
                  <span>Comparison Table</span>
                </div>
                <div className="text-[#87929a] line-clamp-1">Rich Markdown table formatting</div>
              </button>

              <button
                onClick={() => sendOneOffMessage("Search the web for the latest LangChain LangGraph agent architectures and summarize key features.")}
                className="p-3 rounded-xl bg-[#181c22] border border-[#31353c] text-left hover:border-[#38bdf8]/50 hover:bg-[#1c2026] text-[#dfe2eb] transition-all"
              >
                <div className="flex items-center gap-1.5 text-[#ffc174] font-bold mb-1">
                  <Globe className="w-3.5 h-3.5" />
                  <span>Live Web Extraction</span>
                </div>
                <div className="text-[#87929a] line-clamp-1">DuckDuckGo + Page scraper</div>
              </button>
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-center gap-2 text-xs font-mono">
              <button
                type="button"
                onClick={() => memoryInputRef.current?.click()}
                className="flex items-center gap-1.5 rounded-xl border border-[#31353c] bg-[#10141a] px-3 py-2 text-[#8ed5ff] hover:border-[#38bdf8]/50 hover:bg-[#1c2026] transition-colors"
              >
                <FileUp aria-hidden="true" className="w-3.5 h-3.5" />
                Import chat to continue
              </button>
              <button
                type="button"
                onClick={onOpenSavedChats}
                className="flex items-center gap-1.5 rounded-xl border border-[#31353c] bg-[#10141a] px-3 py-2 text-[#87929a] hover:border-[#38bdf8]/50 hover:text-[#dfe2eb] transition-colors"
              >
                <Archive aria-hidden="true" className="w-3.5 h-3.5" />
                Saved chats
              </button>
            </div>
          </div>
        ) : (
          messages.map((msg, index) => {
            const messageId = msg.id ?? index;
            const isSelected = selectedMessageIds.includes(messageId);

            return (
              <div key={messageId} className={`group relative flex gap-3 max-w-4xl mx-auto ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <button
                  type="button"
                  aria-label={`${isSelected ? 'Deselect' : 'Select'} ${msg.role} message ${index + 1}`}
                  aria-pressed={isSelected}
                  onClick={() => {
                    toggleMessageSelection(messageId);
                    setActionNotice('');
                  }}
                  className={`mt-1 shrink-0 self-start rounded-full p-1 text-[#38bdf8] transition-opacity focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#38bdf8] [@media(hover:none)]:opacity-100 ${isSelected ? 'opacity-100' : 'opacity-0 group-hover:opacity-100 focus-visible:opacity-100'}`}
                >
                  {isSelected
                    ? <CheckCircle2 className="h-4 w-4" />
                    : <Circle className="h-4 w-4" />}
                </button>
                {/* Agent Avatar */}
                {msg.role !== 'user' && (
                  <div className="w-8 h-8 rounded-xl bg-[#38bdf8]/10 border border-[#38bdf8]/30 flex items-center justify-center text-[#38bdf8] shrink-0 mt-1">
                    <Bot className="w-4 h-4" />
                  </div>
                )}

                {/* Message Content Box */}
                <div className={`flex-1 min-w-0 ${msg.role === 'user' ? 'max-w-xl' : 'max-w-3xl'}`}>
                  {msg.role === 'user' ? (
                    <div className={`group relative p-4 pr-16 rounded-2xl bg-[#1c2026] border border-[#31353c] text-sm text-[#dfe2eb] ml-auto ${isSelected ? 'ring-1 ring-[#38bdf8]/60' : ''}`}>
                      <span className="whitespace-pre-wrap">{msg.content}</span>
                      {msg.attachments?.length > 0 && (
                        <div className="mt-3 flex flex-wrap gap-1.5">
                          {msg.attachments.map((file, index) => (
                            <span
                              key={`${file.id}-${index}`}
                              className="inline-flex max-w-full items-center gap-1 rounded bg-[#10141a] px-2 py-1 text-[11px] text-[#8ed5ff]"
                            >
                              <FileText className="h-3 w-3 shrink-0" />
                              <span className="truncate">{file.name}</span>
                            </span>
                          ))}
                        </div>
                      )}
                      {messageId === latestUserMessageId && (
                        <button
                          type="button"
                          disabled={isGenerating}
                          onClick={() => sendMessage(msg.content, msg.attachments || [])}
                          aria-label="Run this prompt again with its original files"
                          title="Run again with the same files"
                          className="absolute right-8 top-2 rounded p-1 text-[#87929a] opacity-0 transition-opacity hover:text-[#38bdf8] group-hover:opacity-100 focus:opacity-100 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                          <RotateCw className="h-3.5 w-3.5" />
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => copyMessages([msg])}
                        aria-label="Copy this message"
                        className="absolute right-2 top-2 rounded p-1 text-[#87929a] opacity-0 transition-opacity hover:text-[#38bdf8] group-hover:opacity-100 focus:opacity-100"
                      >
                        <Copy className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {/* Model & Timestamp Tag */}
                      <div className="flex flex-wrap items-center gap-2 text-xs font-mono">
                        {msg.kbMatch || msg.model === 'predefined-kb' ? (
                          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#1c2026] border border-emerald-400/30 text-emerald-300 font-bold shadow-sm">
                            <BookOpen className="w-3.5 h-3.5 text-emerald-400" />
                            <span>predefined-kb</span>
                            {msg.kbMatch?.category_label && (
                              <span className="text-[#87929a] font-normal">· {msg.kbMatch.category_label}</span>
                            )}
                          </div>
                        ) : (
                          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#1c2026] border border-[#38bdf8]/30 text-[#8ed5ff] font-bold shadow-sm">
                            <Cpu className="w-3.5 h-3.5 text-[#38bdf8]" />
                            <span className="truncate max-w-[280px] sm:max-w-md">{msg.resolvedModel || msg.model || activeModel}</span>
                          </div>
                        )}

                        {msg.model !== 'predefined-kb' && msg.resolvedModel && msg.model && msg.resolvedModel !== msg.model && (
                          <span className="text-[10px] px-2 py-0.5 rounded bg-[#10141a] border border-[#31353c] text-[#87929a]">
                            routed via <span className="text-[#dfe2eb] font-semibold">{msg.model}</span>
                          </span>
                        )}

                        <span className="text-[#87929a]/50">·</span>
                        <span className="text-[#87929a] text-[11px]">{msg.timestamp || 'Just now'}</span>
                        <button
                          type="button"
                          onClick={() => copyMessages([msg])}
                          aria-label="Copy this message"
                          className="ml-auto rounded p-1 text-[#87929a] hover:text-[#38bdf8]"
                        >
                          <Copy className="h-3.5 w-3.5" />
                        </button>
                      </div>

                      {/* Reasoning Accordion (if present) */}
                      {msg.reasoning && (
                        <div className="p-3 rounded-xl bg-[#181c22] border border-[#31353c] text-xs font-mono text-[#87929a]">
                          <div className="flex items-center gap-2 text-[#38bdf8] font-bold mb-1">
                            <Terminal className="w-3.5 h-3.5" />
                            <span>Agent Execution Protocol</span>
                          </div>
                          <p>{msg.reasoning}</p>
                        </div>
                      )}

                      {/* Main Agent Answer with ReactMarkdown & RemarkGFM */}
                      {msg.content ? (
                        <div className={`p-5 rounded-2xl bg-[#181c22] border border-[#31353c] shadow-lg leading-relaxed ${isSelected ? 'ring-1 ring-[#38bdf8]/60' : ''}`}>
                          <MarkdownContent content={msg.content} />

                          {msg.kbMatch?.matched_question && (
                            <div className="mt-3 text-[11px] font-mono text-[#87929a]">
                              Matched Q&amp;A: <span className="text-emerald-300">{msg.kbMatch.matched_question}</span>
                              {typeof msg.kbMatch.score === 'number' && msg.kbMatch.score > 0 && (
                                <span className="ml-2 text-[#87929a]/80">(score: {msg.kbMatch.score})</span>
                              )}
                            </div>
                          )}

                          {msg.kbMatch && (
                            msg.kbMatch.parse?.focus
                            || msg.kbMatch.parse?.verbs?.length > 0
                            || msg.kbMatch.rules_used?.length > 0
                            || msg.kbMatch.facts_used?.length > 0
                            || msg.kbMatch.learned_facts?.length > 0
                          ) && (
                            <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[10px] font-mono text-[#87929a]">
                              {msg.kbMatch.parse?.focus && (
                                <span className="px-2 py-0.5 rounded bg-[#10141a] border border-[#31353c] text-[#8ed5ff]">
                                  focus: {msg.kbMatch.parse.focus}
                                </span>
                              )}
                              {msg.kbMatch.parse?.verbs?.length > 0 && (
                                <span className="px-2 py-0.5 rounded bg-[#10141a] border border-[#31353c] text-[#c4b5fd]">
                                  verb: {msg.kbMatch.parse.verbs.slice(0, 3).join(', ')}
                                </span>
                              )}
                              {msg.kbMatch.rules_used?.length > 0 && (
                                <span className="px-2 py-0.5 rounded bg-amber-400/10 border border-amber-400/25 text-amber-300">
                                  rules: {msg.kbMatch.rules_used.join(', ')}
                                </span>
                              )}
                              {msg.kbMatch.facts_used?.length > 0 && (
                                <span className="px-2 py-0.5 rounded bg-emerald-400/10 border border-emerald-400/25 text-emerald-300">
                                  facts: {msg.kbMatch.facts_used.length}
                                </span>
                              )}
                              {msg.kbMatch.learned_facts?.length > 0 && (
                                <span className="px-2 py-0.5 rounded bg-sky-400/10 border border-sky-400/25 text-sky-300">
                                  learned: {msg.kbMatch.learned_facts.map((f) => f.expression).join(', ')}
                                </span>
                              )}
                            </div>
                          )}

                          {msg.kbMatch?.suggestions?.length > 0 && (
                            <div className="mt-3 flex flex-wrap gap-1.5">
                              {msg.kbMatch.suggestions.map((suggestion) => (
                                <button
                                  key={suggestion}
                                  type="button"
                                  disabled={isGenerating}
                                  onClick={() => sendOneOffMessage(suggestion)}
                                  className="px-2.5 py-1 rounded-lg bg-[#10141a] border border-[#31353c] text-[11px] font-mono text-[#8ed5ff] hover:border-emerald-400/50 hover:text-emerald-300 transition-colors disabled:opacity-50"
                                >
                                  {suggestion}
                                </button>
                              ))}
                            </div>
                          )}

                          {/* Message Output Model Footer */}
                          {msg.resolvedModel && (
                            <div className="mt-3 pt-2.5 border-t border-white/5 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-[#87929a]">
                              <div className="flex items-center gap-1.5">
                                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                                <span>Engine: <strong className="text-[#8ed5ff]">{msg.resolvedModel}</strong></span>
                              </div>
                              {msg.model !== 'predefined-kb' && (msg.model?.includes('openrouter') || msg.resolvedModel?.includes(':free')) && (
                                <span className="text-[10px] text-[#ffc174] bg-[#ffc174]/10 px-2 py-0.5 rounded border border-[#ffc174]/20 font-semibold">
                                  OpenRouter Dynamic Engine
                                </span>
                              )}
                              {msg.kbMatch && (
                                <span className="text-[10px] text-emerald-400">Offline predefined knowledgebase</span>
                              )}
                            </div>
                          )}
                        </div>
                      ) : isGenerating && index === messages.length - 1 ? (
                        <div role="status" className="p-4 rounded-2xl bg-[#181c22] border border-[#31353c] flex items-center gap-2.5 text-xs text-[#8ed5ff] font-mono">
                          <span aria-hidden="true" className="w-2 h-2 rounded-full bg-[#38bdf8] animate-ping" />
                          <span>{isBasic ? 'Searching predefined knowledgebase...' : 'Generating agent reasoning...'}</span>
                        </div>
                      ) : null}
                    </div>
                  )}
                </div>

                {/* User Avatar */}
                {msg.role === 'user' && (
                  <div className="w-8 h-8 rounded-xl bg-[#262a31] border border-white/10 flex items-center justify-center text-[#dfe2eb] shrink-0 mt-1">
                    <User className="w-4 h-4" />
                  </div>
                )}
              </div>
            );
          })
        )}
        {selectedMessages.length > 0 && (
          <div className="sticky bottom-2 z-10 mx-auto flex w-fit max-w-full flex-wrap items-center justify-center gap-2 rounded-xl border border-[#38bdf8]/30 bg-[#181c22]/95 px-3 py-2 shadow-xl backdrop-blur">
            <span className="px-1 text-xs font-mono text-[#dfe2eb]">
              {selectedMessages.length} selected
            </span>
            <button
              type="button"
              onClick={() => copyMessages(selectedMessages)}
              className="rounded-lg px-2.5 py-1.5 text-xs text-[#dfe2eb] hover:bg-[#262a31]"
            >
              Copy
            </button>
            {['md', 'pdf', 'json'].map((format) => (
              <button
                key={format}
                type="button"
                onClick={() => exportMessages(format)}
                disabled={exportingFormats.includes(format)}
                className="flex items-center gap-1.5 rounded-lg border border-[#31353c] px-2.5 py-1.5 text-xs uppercase text-[#38bdf8] hover:bg-[#262a31] disabled:opacity-50 disabled:pointer-events-none"
              >
                {exportingFormats.includes(format) && <Spinner />}
                {format}
              </button>
            ))}
            <button
              type="button"
              aria-label="Clear message selection"
              onClick={() => {
                setSelectedMessageIds([]);
                setActionNotice('');
              }}
              className="rounded-lg p-1.5 text-[#87929a] hover:bg-[#262a31] hover:text-[#dfe2eb]"
            >
              <X className="h-4 w-4" />
            </button>
            {actionNotice && (
              <span role="status" className="basis-full text-center text-xs text-[#87929a]">
                {actionNotice}
              </span>
            )}
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Bottom Prompt Bar */}
      <div className="p-4 bg-[#181c22]/90 backdrop-blur-md border-t border-[#31353c]">
        <div className="max-w-4xl mx-auto space-y-2.5">
          {/* Quick command tags */}
          <div className="flex items-center justify-between gap-2 overflow-x-auto text-[11px] font-mono text-[#87929a] pb-1">
            {isBasic ? (
              <div className="flex items-center gap-2">
                <span className="flex items-center gap-1 text-emerald-400">
                  <BookOpen className="w-3 h-3" />
                  <span>Predefined Q&amp;A</span>
                </span>
                {basicSampleQuestions.slice(0, 3).map((question) => (
                  <button
                    key={question}
                    type="button"
                    onClick={() => setInput(question)}
                    title={question}
                    className="max-w-[180px] truncate px-2 py-0.5 rounded bg-[#10141a] hover:bg-[#262a31] hover:text-emerald-300 transition-colors"
                  >
                    {question}
                  </button>
                ))}
              </div>
            ) : (
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setInput('/search ')}
                  className="px-2 py-0.5 rounded bg-[#10141a] hover:bg-[#262a31] hover:text-[#38bdf8] transition-colors"
                >
                  /search
                </button>
                <button
                  onClick={() => setInput('/rag ')}
                  className="px-2 py-0.5 rounded bg-[#10141a] hover:bg-[#262a31] hover:text-[#38bdf8] transition-colors"
                >
                  /rag
                </button>
                <button
                  onClick={onOpenVault}
                  className="px-2 py-0.5 rounded bg-[#10141a] hover:bg-[#262a31] hover:text-[#38bdf8] transition-colors flex items-center gap-1"
                >
                  <Shield className="w-3 h-3" />
                  <span>/vault</span>
                </button>
              </div>
            )}

            {(messages.length > 0 || uploadedFiles.length > 0) && (
              <button
                type="button"
                onClick={handleReset}
                disabled={isUploading || isResetting}
                aria-live="polite"
                className={`transition-colors flex items-center gap-1 disabled:opacity-50 disabled:pointer-events-none ${resetConfirm ? 'font-bold text-[#ffb4ab]' : 'hover:text-[#ffb4ab]'}`}
                title={resetConfirm ? 'Click again to discard this chat' : 'Clear current session'}
              >
                {isResetting ? <Spinner className="h-3 w-3" /> : <RotateCcw aria-hidden="true" className="w-3 h-3" />}
                <span>
                  {isResetting
                    ? 'Resetting…'
                    : resetConfirm
                      ? 'Confirm reset? (unsaved)'
                      : 'Reset session'}
                </span>
              </button>
            )}
          </div>

          {uploadedFiles.length > 0 && (
            <div className="rounded-xl border border-[#31353c] bg-[#10141a] px-3 py-2">
              <div className="flex items-center gap-2 text-xs text-[#dfe2eb]">
                <FileText className="h-3.5 w-3.5 text-[#38bdf8]" />
                <span>{uploadedFiles.length} temporary file{uploadedFiles.length === 1 ? '' : 's'}</span>
                <span className="ml-auto text-[10px] text-[#87929a]">Attached to the next message only; the server copy is cleared on reset.</span>
              </div>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {uploadedFiles.map((file) => (
                  <span key={file.id} className="inline-flex max-w-full items-center gap-1 rounded bg-[#1c2026] pl-2 py-1 text-[11px] text-[#8ed5ff]">
                    <span className="max-w-[240px] truncate">{file.name}</span>
                    <button
                      type="button"
                      aria-label={`Remove ${file.name}`}
                      title={`Remove ${file.name}`}
                      disabled={isUploading || isGenerating || removingFileIds.includes(file.id)}
                      onClick={() => handleRemoveUploadedFile(file)}
                      className="rounded p-1 text-[#87929a] hover:bg-[#31353c] hover:text-[#ffb4ab] disabled:opacity-40"
                    >
                      {removingFileIds.includes(file.id)
                        ? <Spinner className="h-3 w-3" />
                        : <X aria-hidden="true" className="h-3.5 w-3.5" />}
                    </button>
                  </span>
                ))}
              </div>
            </div>
          )}
          {uploadNotice && (
            <p role="status" className="text-xs text-[#87929a]">{uploadNotice}</p>
          )}

          {/* Form */}
          <form onSubmit={handleSubmit} className="flex items-center gap-2.5">
            <div className="flex-1 relative flex items-center bg-[#10141a] border border-[#31353c] rounded-2xl focus-within:border-[#38bdf8] transition-colors shadow-inner">
              {!isBasic && (
                <button
                  type="button"
                  aria-label="Attach PDF, Markdown, or JSON files"
                  title="Attach files for this chat only"
                  disabled={isUploading || isGenerating}
                  onClick={() => fileInputRef.current?.click()}
                  className="ml-2 rounded-lg p-2 text-[#87929a] hover:bg-[#262a31] hover:text-[#38bdf8] disabled:opacity-40 focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#38bdf8]"
                >
                  {isUploading
                    ? <span className="block h-4 w-4 animate-spin rounded-full border-2 border-[#87929a] border-t-[#38bdf8]" />
                    : <Plus className="h-4 w-4" />}
                </button>
              )}
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.md,.json,application/pdf,text/markdown,application/json"
                multiple
                onChange={handleFilesSelected}
                className="hidden"
              />
              <input
                ref={memoryInputRef}
                type="file"
                accept=".json,application/json"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  event.target.value = '';
                  if (file) onImportChatFile(file);
                }}
                className="hidden"
              />
              <textarea
                aria-label="Message OMNI"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={isBasic
                  ? 'Ask the predefined knowledgebase a question... (Enter to submit, Shift+Enter for newline)'
                  : 'Ask OMNI anything or dispatch agent research task... (Enter to submit, Shift+Enter for newline)'}
                rows={1}
                className="w-full px-4 py-3 bg-transparent text-sm text-[#dfe2eb] placeholder-[#87929a]/50 focus:outline-none resize-none font-sans"
              />
            </div>

            {isGenerating ? (
              <button
                type="button"
                onClick={onStopGeneration}
                className="p-3 rounded-2xl bg-[#93000a] text-[#ffb4ab] hover:bg-red-700 transition-all shadow-md flex items-center justify-center shrink-0"
                title="Halt generation"
              >
                <Square className="w-5 h-5 fill-current" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim() || isUploading || removingFileIds.length > 0}
                className="p-3 rounded-2xl bg-[#38bdf8] text-[#00354a] font-bold hover:bg-[#38bdf8]/90 disabled:opacity-40 disabled:pointer-events-none transition-all shadow-lg shadow-[#38bdf8]/20 flex items-center justify-center shrink-0"
                title="Send query"
              >
                <Send className="w-5 h-5" />
              </button>
            )}
          </form>
        </div>
      </div>
    </main>
  );
}
