
export default function ConnectScreen({ url, setUrl, onAnalyze, analyzing }: { url: string, setUrl: (v: string) => void, onAnalyze: () => void, analyzing: boolean }) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-zinc-950 p-4">
      <div className="max-w-xl w-full">
        <div className="mb-10 text-center">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-zinc-900 border border-zinc-800 mb-6 shadow-2xl shadow-zinc-900/50">
            <svg className="w-8 h-8 text-zinc-300" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
            </svg>
          </div>
          <h1 className="text-3xl font-semibold tracking-tight text-white mb-3">Connect a Repository</h1>
          <p className="text-zinc-400 text-sm max-w-sm mx-auto leading-relaxed">
            Analyze a GitHub repository to understand its architecture, dependencies, quality, and risk.
          </p>
        </div>

        <div className="card p-6">
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-zinc-400 mb-2 uppercase tracking-wider">GitHub Repository URL</label>
              <input 
                type="text" 
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://github.com/username/repository" 
                className="input-field w-full font-mono text-sm"
                onKeyDown={(e) => e.key === 'Enter' && onAnalyze()}
              />
            </div>
            <button 
              onClick={onAnalyze} 
              disabled={analyzing || !url}
              className="btn-primary w-full py-2.5 flex items-center justify-center gap-2"
            >
              {analyzing ? (
                <>
                  <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                  </svg>
                  Starting Analysis...
                </>
              ) : (
                'Analyze Repository'
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
