import React, { useCallback, useEffect, useState } from 'react';
import {
  ShieldCheck, Database, Workflow, Lock,
  Search, Upload, RefreshCw, Send, CheckCheck, X
} from 'lucide-react';
import { apiService } from '../services/api';
import ToolPermissionCard from './ToolPermissionCard';
import Spinner from './Spinner';

export default function InspectorPanel({
  permissionsQueue,
  onApproveTool,
  onRejectTool,
  onApproveAll,
  onRejectAll,
  onClearResolved,
  permissionError,
  hasVault,
  onOpenVault,
  isOpen,
  onToggle,
  activeTab = 'permissions',
  onTabChange
}) {
  const [collections, setCollections] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCol, setSelectedCol] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [isSearching, setIsSearching] = useState(false);
  const [uploadFile, setUploadFile] = useState(null);
  const [uploadColName, setUploadColName] = useState('');
  const [isUploading, setIsUploading] = useState(false);
  const [plan, setPlan] = useState(null);
  const [steerText, setSteerText] = useState('');
  const [telemetry, setTelemetry] = useState(null);
  const [notice, setNotice] = useState(null);
  const [batchBusy, setBatchBusy] = useState(false);

  const pendingItems = permissionsQueue.filter(p => p.status === 'pending');
  const pendingCount = pendingItems.length;
  const resolvedCount = permissionsQueue.length - pendingCount;

  const loadCollections = useCallback(async () => {
    const list = await apiService.getCollections();
    const items = Array.isArray(list) ? list : [];
    setCollections(items);
    setSelectedCol((current) => current || items[0]?.name || '');
  }, []);

  const loadPlan = useCallback(async () => {
    const currentPlan = await apiService.getPlanner();
    setPlan(currentPlan);
  }, []);

  const loadTelemetry = useCallback(async () => {
    const stats = await apiService.getSystemStats();
    setTelemetry(stats);
  }, []);

  useEffect(() => {
    if (!isOpen) return undefined;
    // Async loaders: state updates happen after their awaits resolve.
    // oxlint-disable-next-line react/set-state-in-effect
    loadCollections();
    loadPlan();
    loadTelemetry();
    const interval = setInterval(() => {
      if (!document.hidden) loadTelemetry();
    }, 5000);
    return () => clearInterval(interval);
  }, [isOpen, loadCollections, loadPlan, loadTelemetry]);

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!searchQuery || !selectedCol) return;
    setIsSearching(true);
    setNotice(null);
    try {
      const res = await apiService.searchKnowledge(searchQuery, selectedCol);
      setSearchResults(res.results || []);
      if (!res.results?.length) setNotice({ type: 'info', text: 'No vector matches for that query.' });
    } catch (error) {
      setNotice({ type: 'error', text: `Search failed: ${error.message}` });
    } finally {
      setIsSearching(false);
    }
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!uploadFile || !uploadColName) return;
    setIsUploading(true);
    setNotice(null);
    try {
      const res = await apiService.uploadKnowledge(uploadFile, uploadColName);
      setNotice({ type: 'success', text: `Ingested ${res.chunks_ingested} chunks into ${res.collection}.` });
      setUploadFile(null);
      setUploadColName('');
      loadCollections();
    } catch (error) {
      setNotice({ type: 'error', text: `Upload error: ${error.message}` });
    } finally {
      setIsUploading(false);
    }
  };

  const runBatch = async (action) => {
    if (batchBusy) return;
    setBatchBusy(true);
    try {
      await action?.();
    } finally {
      setBatchBusy(false);
    }
  };

  const handleSteer = async (e) => {
    e.preventDefault();
    if (!steerText.trim()) return;
    setNotice(null);
    try {
      await apiService.steerPlanner(steerText.trim());
      setSteerText('');
      loadPlan();
      setNotice({ type: 'success', text: 'Steering directive injected.' });
    } catch (error) {
      setNotice({ type: 'error', text: `Steering failed: ${error.message}` });
    }
  };

  if (!isOpen) return null;

  return (
    <aside
      id="inspector-panel"
      aria-label="Agent inspector"
      className="absolute inset-y-0 right-0 z-30 w-full max-w-sm sm:static sm:w-96 md:w-[420px] bg-[#181c22] border-l border-[#31353c] flex flex-col h-full shrink-0 shadow-2xl panel-enter"
    >
      {/* Top Inspector Tabs */}
      <div className="flex items-center justify-between px-3.5 py-2.5 bg-[#1c2026] border-b border-[#31353c] select-none">
        <div role="group" aria-label="Inspector views" className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => onTabChange && onTabChange('permissions')}
            aria-pressed={activeTab === 'permissions'}
            className={`px-3 py-1.5 rounded-lg text-xs font-mono flex items-center gap-1.5 transition-colors ${activeTab === 'permissions' ? 'bg-[#262a31] text-[#38bdf8] font-bold shadow-sm' : 'text-[#87929a] hover:text-[#dfe2eb]'}`}
            title="Human-In-The-Loop Permissions Queue"
          >
            <ShieldCheck aria-hidden="true" className="w-4 h-4" />
            <span>HITL</span>
            {pendingCount > 0 && (
              <span className="px-1.5 py-0.2 rounded-full bg-[#f59e0b] text-[#10141a] text-[10px] font-bold animate-pulse">
                {pendingCount}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={() => onTabChange && onTabChange('knowledge')}
            aria-pressed={activeTab === 'knowledge'}
            className={`px-3 py-1.5 rounded-lg text-xs font-mono flex items-center gap-1.5 transition-colors ${activeTab === 'knowledge' ? 'bg-[#262a31] text-[#38bdf8] font-bold shadow-sm' : 'text-[#87929a] hover:text-[#dfe2eb]'}`}
            title="ChromaDB Vector Store"
          >
            <Database aria-hidden="true" className="w-4 h-4" />
            <span>RAG</span>
          </button>

          <button
            type="button"
            onClick={() => onTabChange && onTabChange('planner')}
            aria-pressed={activeTab === 'planner'}
            className={`px-3 py-1.5 rounded-lg text-xs font-mono flex items-center gap-1.5 transition-colors ${activeTab === 'planner' ? 'bg-[#262a31] text-[#38bdf8] font-bold shadow-sm' : 'text-[#87929a] hover:text-[#dfe2eb]'}`}
            title="Reasoning Plan & Steer"
          >
            <Workflow aria-hidden="true" className="w-4 h-4" />
            <span>Plan</span>
          </button>
        </div>

        <button
          type="button"
          onClick={onToggle}
          aria-label="Close inspector panel"
          className="text-[#87929a] hover:text-[#dfe2eb] p-1.5 rounded-lg hover:bg-[#262a31] transition-colors"
          title="Close Inspector Panel"
        >
          <span aria-hidden="true">✕</span>
        </button>
      </div>

      {/* Tab Content */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4 font-mono text-xs">
        {notice && (
          <div
            role={notice.type === 'error' ? 'alert' : 'status'}
            className={`rounded-lg border p-2 text-xs ${notice.type === 'error' ? 'border-red-500/30 bg-red-950/30 text-red-300' : notice.type === 'success' ? 'border-emerald-500/30 bg-emerald-950/30 text-emerald-300' : 'border-[#31353c] bg-[#10141a] text-[#87929a]'}`}
          >
            {notice.text}
          </div>
        )}
        {/* TAB 1: PERMISSIONS QUEUE (HITL) */}
        {activeTab === 'permissions' && (
          <div className="space-y-3.5">
            {permissionError && (
              <div role="alert" className="rounded-lg border border-red-500/30 bg-red-950/30 p-2 text-xs text-red-300">
                {permissionError}
              </div>
            )}
            <div className="flex items-center justify-between pb-2 border-b border-[#31353c]">
              <div>
                <span className="font-semibold text-sm text-[#dfe2eb] font-sans">Human-in-the-Loop Gates</span>
                <p className="text-[11px] text-[#87929a] font-normal">Operator authorization &amp; risk governance</p>
              </div>
              <div className="flex items-center gap-1.5">
                {resolvedCount > 0 && (
                  <button
                    type="button"
                    onClick={onClearResolved}
                    className="text-[10px] px-2 py-0.5 rounded border border-[#31353c] text-[#87929a] hover:text-[#ffb4ab] hover:border-[#ffb4ab]/40 transition-colors"
                    title="Remove approved and rejected requests from this list"
                  >
                    Clear resolved ({resolvedCount})
                  </button>
                )}
                <span className="text-[10px] px-2 py-0.5 rounded bg-[#38bdf8]/10 text-[#38bdf8]">
                  {permissionsQueue.length} records
                </span>
              </div>
            </div>

            {/* Batch Action Bar if any tools are pending */}
            {pendingCount > 0 && (
              <div className="p-3 rounded-xl bg-[#262a31] border border-[#38bdf8]/40 shadow-lg space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <div className="flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-[#f59e0b] animate-ping" />
                    <span className="text-[#dfe2eb] font-bold">{pendingCount} Action{pendingCount > 1 ? 's' : ''} Awaiting Approval</span>
                  </div>
                </div>

                <div className="flex items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => runBatch(onRejectAll)}
                    disabled={batchBusy}
                    className="flex-1 py-1.5 rounded-lg bg-[#93000a]/50 hover:bg-[#93000a] text-[#ffb4ab] text-xs font-bold transition-all flex items-center justify-center gap-1 disabled:opacity-50 disabled:pointer-events-none"
                  >
                    {batchBusy ? <Spinner /> : <X aria-hidden="true" className="w-3.5 h-3.5" />}
                    <span>{batchBusy ? 'Working…' : 'Reject All'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => runBatch(onApproveAll)}
                    disabled={batchBusy}
                    className="flex-1 py-1.5 rounded-lg bg-[#38bdf8] text-[#00354a] hover:bg-[#38bdf8]/90 text-xs font-bold transition-all flex items-center justify-center gap-1 shadow-md shadow-[#38bdf8]/20 disabled:opacity-50 disabled:pointer-events-none"
                  >
                    {batchBusy ? <Spinner /> : <CheckCheck aria-hidden="true" className="w-3.5 h-3.5" />}
                    <span>{batchBusy ? 'Working…' : `Accept All (${pendingCount})`}</span>
                  </button>
                </div>
              </div>
            )}

            {/* Permissions List */}
            {permissionsQueue.length === 0 ? (
              <div className="p-8 text-center text-[#87929a] bg-[#10141a] rounded-xl border border-[#31353c]">
                <ShieldCheck className="w-9 h-9 text-[#38bdf8]/40 mx-auto mb-2" />
                <p className="font-semibold text-xs text-[#dfe2eb]">No Tool Permissions Pending</p>
                <p className="text-[11px] text-[#87929a] mt-1">
                  Strict asks before every tool. Safe Auto runs local reads and asks before writes or web access. Full Auto skips approvals; file access stays in the workspace.
                </p>
              </div>
            ) : (
              <div className="space-y-2.5">
                {permissionsQueue.map((item, idx) => (
                  <ToolPermissionCard
                    key={item.id || idx}
                    tool={item.tool}
                    args={item.args}
                    risk={item.risk}
                    status={item.status}
                    onApprove={() => onApproveTool && onApproveTool(item.id)}
                    onReject={() => onRejectTool && onRejectTool(item.id)}
                  />
                ))}
              </div>
            )}
          </div>
        )}

        {/* TAB 2: KNOWLEDGE BASE */}
        {activeTab === 'knowledge' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between pb-2 border-b border-[#31353c]">
              <span className="font-semibold text-sm text-[#dfe2eb]">ChromaDB Collections</span>
              <button type="button" onClick={loadCollections} className="text-[#38bdf8] hover:underline flex items-center gap-1">
                <RefreshCw aria-hidden="true" className="w-3 h-3" />
                <span>Refresh</span>
              </button>
            </div>

            {/* Collection list */}
            <div className="space-y-1.5 max-h-36 overflow-y-auto">
              {collections.map((c, i) => (
                <button
                  type="button"
                  key={c.name ?? i}
                  onClick={() => setSelectedCol(c.name)}
                  aria-pressed={selectedCol === c.name}
                  className={`w-full p-2 rounded-lg flex items-center justify-between border text-left transition-colors ${selectedCol === c.name ? 'bg-[#262a31] border-[#38bdf8] text-[#38bdf8]' : 'bg-[#10141a] border-[#31353c] text-[#dfe2eb]'}`}
                >
                  <span className="truncate">{c.name}</span>
                  <span className="text-[10px] text-[#87929a]">{c.count} docs</span>
                </button>
              ))}
              {collections.length === 0 && (
                <p className="p-2 text-[11px] text-[#87929a]">No collections found.</p>
              )}
            </div>

            {/* Search Box */}
            <form onSubmit={handleSearch} className="space-y-2 pt-2 border-t border-[#31353c]">
              <span className="text-[11px] font-bold text-[#87929a] uppercase">Vector Query Inspector</span>
              <input
                type="text"
                aria-label="Semantic memory query"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Query semantic memory..."
                className="w-full px-2.5 py-1.5 rounded-lg bg-[#10141a] border border-[#31353c] text-[#dfe2eb] placeholder-[#87929a]/50 text-xs focus:outline-none focus:border-[#38bdf8]"
              />
              <button
                type="submit"
                disabled={isSearching}
                className="w-full py-1.5 rounded-lg bg-[#38bdf8] text-[#00354a] font-bold text-xs flex items-center justify-center gap-1.5"
              >
                {isSearching ? <Spinner /> : <Search aria-hidden="true" className="w-3.5 h-3.5" />}
                <span>{isSearching ? 'Querying vectors...' : 'Search Vector Memory'}</span>
              </button>
            </form>

            {/* Results */}
            {searchResults.length > 0 && (
              <div className="space-y-2 max-h-40 overflow-y-auto">
                {searchResults.map((r, i) => (
                  <div key={i} className="p-2 rounded-lg bg-[#10141a] border border-white/5 text-[11px] text-[#87929a]">
                    <div className="text-[#38bdf8] font-bold mb-1">Match #{i + 1} (Score: {(r.score * 100).toFixed(0)}%)</div>
                    <p className="line-clamp-3 text-[#dfe2eb]">{r.content}</p>
                  </div>
                ))}
              </div>
            )}

            {/* Fast Upload */}
            <form onSubmit={handleUpload} className="space-y-2 pt-2 border-t border-[#31353c]">
              <span className="text-[11px] font-bold text-[#87929a] uppercase">Ingest File into RAG</span>
              <input
                type="text"
                aria-label="Target collection name"
                value={uploadColName}
                onChange={(e) => setUploadColName(e.target.value)}
                placeholder="Collection name (e.g. dev_runbooks)"
                className="w-full px-2.5 py-1 rounded bg-[#10141a] border border-[#31353c] text-[#dfe2eb] text-xs focus:outline-none"
              />
              <input
                type="file"
                aria-label="Choose a document to ingest"
                onChange={(e) => setUploadFile(e.target.files[0])}
                className="w-full text-[11px] text-[#87929a] file:mr-2 file:py-1 file:px-2 file:rounded file:border-0 file:bg-[#262a31] file:text-[#38bdf8]"
                accept=".pdf,.txt,.md"
              />
              <button
                type="submit"
                disabled={isUploading || !uploadFile}
                className="w-full py-1.5 rounded-lg bg-[#c0c1ff] text-[#1000a9] font-bold text-xs flex items-center justify-center gap-1.5 disabled:opacity-50"
              >
                {isUploading ? <Spinner /> : <Upload aria-hidden="true" className="w-3.5 h-3.5" />}
                <span>{isUploading ? 'Chunking & Ingesting...' : 'Upload & Embed'}</span>
              </button>
            </form>
          </div>
        )}

        {/* TAB 3: PLANNER & STEER */}
        {activeTab === 'planner' && (
          <div className="space-y-3">
            <div className="flex items-center justify-between pb-2 border-b border-[#31353c]">
              <span className="font-semibold text-sm text-[#dfe2eb]">Agent Plan DAG</span>
              <button type="button" onClick={loadPlan} className="text-[#38bdf8] hover:underline flex items-center gap-1">
                <RefreshCw aria-hidden="true" className="w-3 h-3" />
                <span>Sync</span>
              </button>
            </div>

            {plan && plan.steps ? (
              <div className="space-y-2">
                {plan.steps.map((st, i) => (
                  <div key={i} className="p-2.5 rounded-xl bg-[#10141a] border border-[#31353c] space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-[#dfe2eb]">Step {st.id}: {st.title}</span>
                      <span className={`text-[9px] px-1.5 py-0.5 rounded font-bold ${st.status === 'completed' ? 'bg-emerald-500/20 text-emerald-400' : (st.status === 'in_progress' ? 'bg-amber-500/20 text-amber-400' : 'bg-white/10 text-white/50')}`}>
                        {st.status}
                      </span>
                    </div>
                    <p className="text-[11px] text-[#87929a]">{st.description}</p>
                    {st.tool && <div className="text-[10px] text-[#38bdf8]">Tool: {st.tool}</div>}
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center text-[#87929a] py-6">No active plan recorded.</div>
            )}

            {/* Steer Directive */}
            <form onSubmit={handleSteer} className="pt-2 border-t border-[#31353c] space-y-2">
              <span className="text-[11px] font-bold text-[#87929a] uppercase">Operator Steering Directive</span>
              <textarea
                aria-label="Operator steering directive"
                value={steerText}
                onChange={(e) => setSteerText(e.target.value)}
                placeholder="Direct the agent to adjust reasoning priorities..."
                rows={3}
                className="w-full p-2 rounded-lg bg-[#10141a] border border-[#31353c] text-xs text-[#dfe2eb] focus:outline-none focus:border-[#38bdf8] resize-none"
              />
              <button
                type="submit"
                className="w-full py-1.5 rounded-lg bg-[#38bdf8] text-[#00354a] font-bold text-xs flex items-center justify-center gap-1.5"
              >
                <Send className="w-3.5 h-3.5" />
                <span>Inject Steering Directive</span>
              </button>
            </form>
          </div>
        )}
      </div>

      {/* Footer Vault Badge */}
      <div className="p-3 bg-[#1c2026] border-t border-[#31353c] flex items-center justify-between text-xs">
        <button
          type="button"
          onClick={onOpenVault}
          className="flex items-center gap-2 text-[#87929a] hover:text-[#38bdf8] transition-colors"
        >
          <Lock aria-hidden="true" className="w-3.5 h-3.5 text-[#38bdf8]" />
          <span>{hasVault ? 'Vault: AES-GCM Active' : 'Vault: Unset'}</span>
        </button>

        {telemetry && (
          <span className="text-[11px] text-[#87929a] font-mono">
            {telemetry.latency_ms ?? '—'}ms · {telemetry.tokens_per_second ?? '—'} tps
          </span>
        )}
      </div>
    </aside>
  );
}
