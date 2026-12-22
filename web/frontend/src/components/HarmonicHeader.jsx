import React from 'react';
import { Lock, ChevronDown, PanelRightOpen, PanelRightClose, BookOpen, Sparkles } from 'lucide-react';

const FALLBACK_MODELS = [
  { id: 'openrouter/free', name: 'OpenRouter (Cloud Free)' },
  { id: 'gemini-3.6-flash', name: 'Google Gemini 3.6 Flash' },
  { id: 'auto/coding:free', name: 'FreeAI Auto Coding' }
];

const CHAT_MODES = [
  { id: 'basic', label: 'Basic KB', title: 'Offline predefined Q&A chatbot — no API key or internet required', Icon: BookOpen },
  { id: 'agent', label: 'Agent', title: 'LLM-powered autonomous agent with live tools and HITL approvals', Icon: Sparkles }
];

const PERMISSION_MODES = [
  { id: 'strict', label: 'Strict HITL', activeClass: 'text-[#ffc174]', title: 'Require operator approval for all tools' },
  { id: 'safe', label: 'Safe Auto', activeClass: 'text-[#38bdf8]', title: 'Auto-run read-only tools; ask before file writes, destructive changes, or web access' },
  { id: 'auto', label: 'Full Auto', activeClass: 'text-emerald-400', title: 'Run tools without approval; file access remains limited to the workspace' }
];

export default function HarmonicHeader({
  activeModel,
  onSelectModel,
  models,
  hasVault,
  onOpenVault,
  apiHealth,
  chatMode = 'agent',
  onChangeChatMode,
  basicInfo,
  permissionMode,
  onChangePermissionMode,
  inspectorOpen,
  onToggleInspector
}) {
  const modelOptions = Array.isArray(models) && models.length > 0 ? models : FALLBACK_MODELS;
  const isHealthy = apiHealth?.status === 'healthy';
  const isBasic = chatMode === 'basic';

  return (
    <header className="h-14 px-3 sm:px-4 bg-[#181c22]/90 backdrop-blur-md border-b border-[#31353c] flex items-center justify-between gap-2 sm:gap-4 z-30 shrink-0 select-none">
      {/* Left: Window Controls & Branding */}
      <div className="flex items-center gap-2 sm:gap-3 shrink-0">
        <div className="flex items-center gap-2">
          <div aria-hidden="true" className="w-7 h-7 rounded-lg bg-[#38bdf8]/15 border border-[#38bdf8]/40 flex items-center justify-center font-mono font-bold text-[#38bdf8] text-sm">
            Ω
          </div>
          <h1 className="font-mono font-bold text-[#dfe2eb] tracking-tight text-base">OMNI</h1>
          <span className="hidden lg:inline text-[10px] px-2 py-0.5 rounded-full bg-[#38bdf8]/10 text-[#38bdf8] font-mono border border-[#38bdf8]/20">
            {isBasic ? 'Basic Knowledgebase' : 'Harmonic Agent'}
          </span>
        </div>
      </div>

      {/* Center: Chat Mode, Model Selector & Permission Policy */}
      <div className="flex items-center gap-2 md:gap-3 flex-1 min-w-0 max-w-2xl justify-center">
        {/* Chat Mode selector */}
        <div role="group" aria-label="Chat mode" className="flex items-center gap-1 p-0.5 rounded-xl bg-[#10141a] border border-[#31353c] shrink-0">
          {CHAT_MODES.map(({ id, label, title, Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => onChangeChatMode?.(id)}
              aria-pressed={chatMode === id}
              title={title}
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-mono transition-colors ${chatMode === id ? `bg-[#262a31] ${id === 'basic' ? 'text-emerald-400' : 'text-[#38bdf8]'} font-bold shadow-sm` : 'text-[#87929a] hover:text-[#dfe2eb]'}`}
            >
              <Icon aria-hidden="true" className="w-3.5 h-3.5" />
              <span>{label}</span>
            </button>
          ))}
        </div>

        {/* Model dropdown (Agent Mode only) */}
        <div className="relative min-w-0">
          <select
            aria-label="Select AI model"
            value={activeModel}
            disabled={isBasic}
            onChange={(e) => onSelectModel(e.target.value)}
            title={isBasic ? 'Basic Mode answers offline from the predefined Q&A knowledgebase' : 'Select AI model'}
            className={`appearance-none w-full max-w-[190px] sm:max-w-none truncate pl-3 pr-8 py-1.5 rounded-xl bg-[#10141a] border border-[#31353c] text-xs font-mono transition-colors ${isBasic ? 'text-[#87929a]/60 opacity-60 cursor-not-allowed' : 'text-[#dfe2eb] hover:border-[#38bdf8]/50 focus:outline-none focus-visible:border-[#38bdf8] cursor-pointer'}`}
          >
            {modelOptions.map((model) => (
              <option key={model.id} value={model.id}>
                {model.name}
              </option>
            ))}
          </select>
          <ChevronDown aria-hidden="true" className="w-3.5 h-3.5 text-[#87929a] absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
        </div>

        {isBasic ? (
          <span
            className="hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-emerald-400/10 border border-emerald-400/25 text-[11px] font-mono text-emerald-400 shrink-0"
            title="Predefined Q&A entries available offline"
          >
            {basicInfo?.total_entries ? `${basicInfo.total_entries} Q&A · Offline` : 'Offline Q&A'}
          </span>
        ) : (
          /* Permission Mode selector */
          <div role="group" aria-label="Tool permission mode" className="hidden sm:flex items-center gap-1 p-0.5 rounded-xl bg-[#10141a] border border-[#31353c]">
            {PERMISSION_MODES.map((mode) => (
              <button
                key={mode.id}
                type="button"
                onClick={() => onChangePermissionMode(mode.id)}
                aria-pressed={permissionMode === mode.id}
                title={mode.title}
                className={`px-2.5 py-1 rounded-lg text-xs font-mono transition-colors ${permissionMode === mode.id ? `bg-[#262a31] ${mode.activeClass} font-bold shadow-sm` : 'text-[#87929a] hover:text-[#dfe2eb]'}`}
              >
                {mode.label}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Right: Security Vault, API Health, Inspector Toggle */}
      <div className="flex items-center gap-2 sm:gap-2.5 shrink-0">
        {/* Security Vault Button */}
        <button
          type="button"
          onClick={onOpenVault}
          aria-label={hasVault ? 'Open security vault (keys configured)' : 'Open security vault to add API keys'}
          className={`flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-xl border text-xs font-mono transition-colors ${hasVault ? 'bg-[#38bdf8]/10 border-[#38bdf8]/40 text-[#8ed5ff] hover:bg-[#38bdf8]/20' : 'bg-[#10141a] border-[#31353c] text-[#87929a] hover:text-[#dfe2eb]'}`}
          title="Open Encrypted Client Vault (AES-GCM)"
        >
          <Lock aria-hidden="true" className="w-3.5 h-3.5 text-[#38bdf8]" />
          <span className="hidden md:inline">{hasVault ? 'Vault Active' : 'Set Keys'}</span>
        </button>

        {/* API Health Pill */}
        <div
          role="status"
          aria-live="polite"
          className="flex items-center gap-1.5 px-2 sm:px-2.5 py-1 rounded-xl bg-[#10141a] border border-[#31353c]"
          title={isHealthy ? 'Backend API is healthy' : 'Backend API is offline'}
        >
          <span aria-hidden="true" className={`w-2 h-2 rounded-full ${isHealthy ? 'bg-emerald-400 animate-pulse' : 'bg-red-400'}`} />
          <span className={`hidden sm:inline text-[11px] font-mono font-medium ${isHealthy ? 'text-emerald-400' : 'text-red-400'}`}>
            {isHealthy ? 'API: HEALTHY' : 'API: OFFLINE'}
          </span>
          <span className="sr-only sm:hidden">{isHealthy ? 'API healthy' : 'API offline'}</span>
        </div>

        {/* Inspector Panel Toggle */}
        <button
          type="button"
          onClick={onToggleInspector}
          aria-label={inspectorOpen ? 'Close inspector panel' : 'Open inspector panel'}
          aria-expanded={inspectorOpen}
          aria-controls="inspector-panel"
          className={`p-1.5 rounded-xl border transition-colors ${inspectorOpen ? 'bg-[#262a31] border-[#38bdf8]/40 text-[#38bdf8]' : 'bg-[#10141a] border-[#31353c] text-[#87929a] hover:text-[#dfe2eb]'}`}
          title="Toggle Inspector Sidebar"
        >
          {inspectorOpen
            ? <PanelRightClose aria-hidden="true" className="w-4 h-4" />
            : <PanelRightOpen aria-hidden="true" className="w-4 h-4" />}
        </button>
      </div>
    </header>
  );
}
