import React, { useId, useState } from 'react';
import { Check, X, Terminal, ChevronDown, ChevronUp, FileText, Globe, Search, Database } from 'lucide-react';
import Spinner from './Spinner';

const RISK_CONFIG = {
  critical: {
    bg: 'bg-red-950/40 border-red-500/40 text-red-400',
    badge: 'bg-red-500/20 text-red-300 border-red-500/30',
    label: 'CRITICAL RISK',
    desc: 'Potential data loss or irreversible database purge'
  },
  high: {
    bg: 'bg-orange-950/40 border-orange-500/40 text-orange-400',
    badge: 'bg-orange-500/20 text-orange-300 border-orange-500/30',
    label: 'HIGH RISK',
    desc: 'File mutation or collection alteration'
  },
  medium: {
    bg: 'bg-amber-950/40 border-amber-500/40 text-amber-400',
    badge: 'bg-amber-500/20 text-amber-300 border-amber-500/30',
    label: 'MEDIUM RISK',
    desc: 'Outbound network egress or document generation'
  },
  low: {
    bg: 'bg-sky-950/40 border-sky-500/40 text-sky-400',
    badge: 'bg-sky-500/20 text-sky-300 border-sky-500/30',
    label: 'LOW RISK',
    desc: 'Read-only vector search or telemetry query'
  }
};

function getToolIcon(name = '') {
  if (name.includes('Search') || name.includes('search')) return <Search aria-hidden="true" className="w-4 h-4" />;
  if (name.includes('Knowledge') || name.includes('Chroma')) return <Database aria-hidden="true" className="w-4 h-4" />;
  if (name.includes('File') || name.includes('MD') || name.includes('PDF')) return <FileText aria-hidden="true" className="w-4 h-4" />;
  if (name.includes('Page') || name.includes('open_links')) return <Globe aria-hidden="true" className="w-4 h-4" />;
  return <Terminal aria-hidden="true" className="w-4 h-4" />;
}

export default function ToolPermissionCard({
  tool,
  args,
  risk = 'medium',
  status = 'pending', // 'pending' | 'approved' | 'rejected'
  onApprove,
  onReject
}) {
  const [expanded, setExpanded] = useState(false);
  const [submitting, setSubmitting] = useState(null); // 'approve' | 'reject'
  const argsPanelId = useId();
  const cfg = RISK_CONFIG[risk] || RISK_CONFIG.medium;

  const decide = async (action, handler) => {
    if (submitting) return;
    setSubmitting(action);
    try {
      await handler?.();
    } finally {
      setSubmitting(null);
    }
  };

  return (
    <div className={`my-3 rounded-xl border p-4 transition-all shadow-md ${cfg.bg}`}>
      {/* Top Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-lg bg-[#10141a] border border-white/10 text-[#dfe2eb]">
            {getToolIcon(tool)}
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-mono font-semibold text-sm text-[#dfe2eb]">{tool}</span>
              <span className={`text-[10px] font-mono px-2 py-0.5 rounded-full font-bold border ${cfg.badge}`}>
                {cfg.label}
              </span>
            </div>
            <p className="text-xs text-[#87929a] mt-0.5">{cfg.desc}</p>
          </div>
        </div>

        {/* Status Pill or Decision Buttons */}
        <div className="flex items-center gap-2">
          {status === 'pending' ? (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => decide('reject', onReject)}
                disabled={Boolean(submitting)}
                className="px-3 py-1.5 rounded-lg bg-[#93000a]/50 hover:bg-[#93000a] text-[#ffb4ab] text-xs font-semibold flex items-center gap-1.5 border border-[#ffb4ab]/30 transition hover:scale-105 disabled:opacity-50 disabled:pointer-events-none"
                title="Deny tool execution"
              >
                {submitting === 'reject' ? <Spinner /> : <X aria-hidden="true" className="w-3.5 h-3.5" />}
                <span>{submitting === 'reject' ? 'Rejecting…' : 'Reject'}</span>
              </button>
              <button
                type="button"
                onClick={() => decide('approve', onApprove)}
                disabled={Boolean(submitting)}
                className="px-3.5 py-1.5 rounded-lg bg-[#38bdf8] hover:bg-[#38bdf8]/90 text-[#00354a] text-xs font-bold flex items-center gap-1.5 shadow-md shadow-[#38bdf8]/20 transition hover:scale-105 disabled:opacity-50 disabled:pointer-events-none"
                title="Grant permission to run"
              >
                {submitting === 'approve' ? <Spinner /> : <Check aria-hidden="true" className="w-3.5 h-3.5" />}
                <span>{submitting === 'approve' ? 'Approving…' : 'Approve & Run'}</span>
              </button>
            </div>
          ) : status === 'approved' ? (
            <div role="status" className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 text-xs font-mono font-semibold">
              <Check aria-hidden="true" className="w-3.5 h-3.5" />
              <span>Permission Granted</span>
            </div>
          ) : (
            <div role="status" className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-red-500/15 border border-red-500/30 text-red-400 text-xs font-mono font-semibold">
              <X aria-hidden="true" className="w-3.5 h-3.5" />
              <span>Rejected by Operator</span>
            </div>
          )}
        </div>
      </div>

      {/* Arguments Toggle */}
      {args && Object.keys(args).length > 0 && (
        <div className="mt-3 pt-2.5 border-t border-white/5">
          <button
            type="button"
            onClick={() => setExpanded(!expanded)}
            aria-expanded={expanded}
            aria-controls={argsPanelId}
            className="flex items-center justify-between w-full text-left text-xs font-mono text-[#87929a] hover:text-[#dfe2eb] transition-colors"
          >
            <span>Arguments Payload ({Object.keys(args).length} params)</span>
            {expanded
              ? <ChevronUp aria-hidden="true" className="w-3.5 h-3.5" />
              : <ChevronDown aria-hidden="true" className="w-3.5 h-3.5" />}
          </button>

          {expanded && (
            <pre id={argsPanelId} className="mt-2 p-3 rounded-lg bg-[#0a0e14] border border-white/10 font-mono text-xs text-[#8ed5ff] overflow-x-auto leading-relaxed select-text">
              {JSON.stringify(args, null, 2)}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
