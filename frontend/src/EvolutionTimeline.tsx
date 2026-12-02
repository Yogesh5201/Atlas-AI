
export default function EvolutionTimeline({ data }: { data: any }) {
  if (data?.error) {
    return <div className="text-sm text-zinc-500">Evolution data unavailable: {data.error}</div>;
  }

  if (!data || data.length === 0) {
    return <div className="text-sm text-zinc-500">No commit history available.</div>;
  }

  return (
    <div className="space-y-4">
      {data.map((commit: any, i: number) => (
        <div key={i} className="flex gap-4 relative">
          {/* Vertical line connecting commits */}
          {i !== data.length - 1 && (
            <div className="absolute left-2.5 top-8 bottom-[-16px] w-px bg-zinc-800"></div>
          )}
          
          {/* Commit Node */}
          <div className="w-5 h-5 rounded-full bg-zinc-900 border-2 border-zinc-700 flex items-center justify-center shrink-0 z-10 mt-1">
            <div className="w-1.5 h-1.5 bg-zinc-500 rounded-full"></div>
          </div>
          
          <div className="flex-1 bg-zinc-800/20 border border-zinc-800/50 rounded-md p-3">
            <div className="flex justify-between items-start mb-2">
              <div>
                <div className="text-sm text-zinc-200 font-medium">{commit.msg?.split('\n')[0] || 'No message'}</div>
                <div className="text-[10px] font-mono text-zinc-500 mt-1 flex items-center gap-2">
                  <span className="text-zinc-400">{commit.author}</span>
                  <span>•</span>
                  <span>{new Date(commit.date).toLocaleString()}</span>
                  <span>•</span>
                  <span className="text-blue-400">{commit.commit_hash?.substring(0, 7)}</span>
                </div>
              </div>
              <div className="text-right">
                <div className="text-xs font-mono text-amber-400">{commit.files_changed_count} files changed</div>
                <div className="text-[10px] font-mono text-zinc-500 mt-1">Complexity: {commit.complexity_trend}</div>
              </div>
            </div>
            
            {commit.files && commit.files.length > 0 && (
              <div className="mt-3 text-[10px] font-mono text-zinc-600 bg-zinc-900/50 p-2 rounded">
                <div className="font-semibold text-zinc-500 mb-1">Impacted Files:</div>
                <ul className="list-disc pl-4 space-y-0.5">
                  {commit.files.map((f: string, idx: number) => (
                    <li key={idx} className="truncate">{f}</li>
                  ))}
                  {commit.files_changed_count > commit.files.length && (
                    <li className="list-none text-zinc-700 italic pt-1">... and {commit.files_changed_count - commit.files.length} more</li>
                  )}
                </ul>
              </div>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
