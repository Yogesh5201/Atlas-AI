
const STAGES = [
  { id: 'pending', label: 'Queued' },
  { id: 'cloning', label: 'Clone Repository' },
  { id: 'parsing', label: 'AST Parsing' },
  { id: 'metrics', label: 'Calculate Metrics' },
  { id: 'graph', label: 'Architecture Graph' },
  { id: 'completed', label: 'Analysis Complete' }
];

export default function ProgressScreen({ jobState }: { jobState: any }) {
  if (!jobState) return null;

  const currentStageIndex = STAGES.findIndex(s => s.id === jobState.status);
  
  return (
    <div className="min-h-screen flex items-center justify-center bg-zinc-950 p-4">
      <div className="max-w-md w-full">
        <h2 className="text-xl font-medium text-white mb-8 tracking-tight">Atlas Analysis</h2>
        
        <div className="card p-6">
          <div className="mb-6 pb-6 border-b border-zinc-800">
            <h3 className="font-mono text-sm text-white">{jobState.repository_id || 'repository'}</h3>
            <p className="text-xs text-zinc-500 mt-1">Job ID: {jobState.job_id?.split('-')[0]}...</p>
          </div>

          <div className="space-y-4">
            {STAGES.map((stage, idx) => {
              const isPast = currentStageIndex > idx || jobState.status === 'completed';
              const isCurrent = currentStageIndex === idx && jobState.status !== 'completed';
              
              let icon;
              if (isPast) {
                icon = <svg className="w-4 h-4 text-zinc-400" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" /></svg>;
              } else if (isCurrent) {
                icon = <svg className="animate-spin w-4 h-4 text-zinc-300" viewBox="0 0 24 24"><circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none"/><path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"/></svg>;
              } else {
                icon = <div className="w-4 h-4 rounded-full border border-zinc-700" />;
              }

              return (
                <div key={stage.id} className={`flex items-center gap-3 text-sm ${isPast ? 'text-zinc-500' : isCurrent ? 'text-zinc-200 font-medium' : 'text-zinc-600'}`}>
                  <div className="w-5 flex justify-center">{icon}</div>
                  {stage.label}
                </div>
              );
            })}
          </div>

          {jobState.status === 'failed' && (
            <div className="mt-6 p-3 bg-red-900/20 border border-red-900/50 rounded-md">
              <p className="text-xs text-red-400 font-medium uppercase tracking-wider mb-1">Analysis Failed</p>
              <p className="text-sm text-red-300 font-mono break-all">{jobState.error || 'Unknown error'}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
