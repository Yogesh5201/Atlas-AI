
export default function RiskTable({ data }: { data: any[] }) {
  if (!data || data.length === 0) {
    return <div className="text-sm text-zinc-500">No risk findings available.</div>;
  }

  // Sort by risk descending
  const sorted = [...data].sort((a, b) => b.risk_score - a.risk_score);

  return (
    <div className="space-y-3">
      {sorted.map((item, i) => {
        const hasBreakdown = Array.isArray(item.shap_breakdown) && item.shap_breakdown.length > 0;
        const maxAbsShap = hasBreakdown
          ? Math.max(...item.shap_breakdown.map((s: any) => Math.abs(s.shap_value)), 0.01)
          : 1;

        return (
          <div key={i} className="p-4 bg-zinc-800/20 border border-zinc-800/50 rounded-md flex flex-col gap-2">
            <div className="flex justify-between items-center gap-3">
              <div className="min-w-0">
                <span className="text-sm font-medium text-white truncate block font-mono">
                  {item.file?.split('/').pop()}
                </span>
                <span className="text-[11px] text-zinc-500 font-mono truncate block">{item.file}</span>
              </div>
              <span className={`text-xs font-semibold px-2 py-1 rounded font-mono shrink-0 ${item.risk_score > 70 ? 'bg-red-500/10 text-red-400 border border-red-500/20' : item.risk_score > 40 ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20' : 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'}`}>
                {item.risk_score}% ({item.risk_level})
              </span>
            </div>

            <div className="flex flex-wrap gap-4 text-xs font-mono text-zinc-400 mt-1">
              <span>LOC: {item.metrics?.lines_of_code ?? '—'}</span>
              <span>Cyclomatic v(g): {item.complexity ?? '—'}</span>
              <span>Essential ev(g): {item.metrics?.essential_complexity ?? '—'}</span>
              <span>Design iv(g): {item.metrics?.design_complexity ?? '—'}</span>
              <span>Halstead n: {item.metrics?.halstead_length ?? '—'}</span>
            </div>

            {hasBreakdown ? (
              <div className="mt-2 pt-2 border-t border-zinc-800/60 space-y-1.5">
                <div className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">
                  SHAP Feature Attribution (Per-File Drivers)
                </div>
                {item.shap_breakdown.slice(0, 3).map((s: any, idx: number) => {
                  const isPos = s.shap_value > 0;
                  const barWidth = Math.max(6, Math.round((Math.abs(s.shap_value) / maxAbsShap) * 100));
                  return (
                    <div key={idx} className="grid grid-cols-12 items-center gap-2 text-xs font-mono">
                      <span className="col-span-4 text-zinc-300 truncate">
                        {s.label} ({s.value})
                      </span>
                      <div className="col-span-5 h-2 bg-zinc-900 rounded overflow-hidden">
                        <div
                          className={`h-full rounded ${isPos ? 'bg-red-500/80' : 'bg-emerald-500/80'}`}
                          style={{ width: `${barWidth}%` }}
                        />
                      </div>
                      <span className={`col-span-3 text-right ${isPos ? 'text-red-400' : 'text-emerald-400'}`}>
                        {isPos ? '+' : ''}{Number(s.shap_value).toFixed(2)} ({s.share_pct}%)
                      </span>
                    </div>
                  );
                })}
              </div>
            ) : (
              item.top_factors && item.top_factors.length > 0 && (
                <div className="mt-2 text-xs text-zinc-400">
                  <span className="font-semibold text-zinc-300 mr-2">Top Drivers:</span>
                  {item.top_factors.join(" | ")}
                </div>
              )
            )}
          </div>
        );
      })}
    </div>
  );
}
