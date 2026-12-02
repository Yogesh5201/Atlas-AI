import { useState, useEffect } from 'react';
import ConnectScreen from './ConnectScreen';
import ProgressScreen from './ProgressScreen';
import ArchitectureGraph from './ArchitectureGraph';
import RiskTable from './RiskTable';
import AIAssistant from './AIAssistant';
import SecurityTable from './SecurityTable';
import EvolutionTimeline from './EvolutionTimeline';
import MLPanel from './MLPanel';

function App() {
  const [appState, setAppState] = useState<'idle' | 'analyzing' | 'completed'>('idle');
  const [repoUrl, setRepoUrl] = useState('');
  const [jobState, setJobState] = useState<any>(null);
  
  const [repoId, setRepoId] = useState('');
  const [overview, setOverview] = useState<any>(null);
  const [graphData, setGraphData] = useState<any>(null);
  const [riskData, setRiskData] = useState<any>(null);
  const [securityData, setSecurityData] = useState<any>(null);
  const [evolutionData, setEvolutionData] = useState<any>(null);
  
  const [activeTab, setActiveTab] = useState('Overview');

  const startAnalysis = async () => {
    if (!repoUrl) return;
    setAppState('analyzing');
    try {
      const res = await fetch('http://localhost:8000/api/repositories/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: repoUrl })
      });
      if (!res.ok) {
         const err = await res.json().catch(() => ({}));
         throw new Error(err.detail ? JSON.stringify(err.detail) : 'Backend returned an error');
      }
      const data = await res.json();
      setJobState({ job_id: data.job_id, status: 'pending' });
    } catch (e: any) {
      console.error(e);
      setJobState({ status: 'failed', error: e.message === 'Failed to fetch' ? 'Failed to connect to backend.' : e.message });
    }
  };

  // Poll job status
  useEffect(() => {
    let interval: any;
    let failCount = 0;
    if (appState === 'analyzing' && jobState?.job_id && jobState?.status !== 'completed' && jobState?.status !== 'failed') {
      interval = setInterval(async () => {
        try {
          const res = await fetch(`http://localhost:8000/api/analysis/${jobState.job_id}/status`);
          if (!res.ok) throw new Error('Failed status');
          const currentJob = await res.json();
          setJobState(currentJob);
          failCount = 0;
          
          if (currentJob.status === 'completed') {
            setRepoId(currentJob.repository_id);
            setAppState('completed');
          }
        } catch (e) {
          console.error(e);
          failCount++;
          if (failCount > 5) {
             setJobState((prev: any) => ({ ...prev, status: 'failed', error: 'Lost connection to backend server.' }));
          }
        }
      }, 1000);
    }
    return () => clearInterval(interval);
  }, [appState, jobState?.job_id, jobState?.status]);

  // Load Dashboard Data
  useEffect(() => {
    if (appState === 'completed' && repoId) {
      // Fetch overview
      fetch(`http://localhost:8000/api/repositories/${repoId}/overview`)
        .then(r => r.json()).then(setOverview).catch(console.error);
        
      // Fetch architecture
      fetch(`http://localhost:8000/api/repositories/${repoId}/architecture`)
        .then(async r => {
          if (!r.ok) {
            const err = await r.json();
            setGraphData({ error: err.detail || 'Architecture analysis unavailable' });
          } else {
            setGraphData(await r.json());
          }
        }).catch(() => setGraphData({ error: 'Architecture analysis unavailable' }));
        
      // Fetch risk
      fetch(`http://localhost:8000/api/repositories/${repoId}/risk`)
        .then(r => r.json()).then(setRiskData).catch(console.error);

      // Fetch security
      fetch(`http://localhost:8000/api/repositories/${repoId}/security`)
        .then(r => r.json()).then(setSecurityData).catch(console.error);
        
      // Fetch evolution
      fetch(`http://localhost:8000/api/repositories/${repoId}/evolution`)
        .then(r => r.json()).then(setEvolutionData).catch(console.error);
    }
  }, [appState, repoId]);

  if (appState === 'idle') {
    return <ConnectScreen url={repoUrl} setUrl={setRepoUrl} onAnalyze={startAnalysis} analyzing={false} />;
  }

  if (appState === 'analyzing') {
    return <ProgressScreen jobState={jobState} />;
  }

  return (
    <div className="min-h-screen bg-[#050505] text-zinc-300 flex font-sans selection:bg-zinc-800">
      {/* Sidebar */}
      <aside className="w-56 border-r border-[#1a1a1a] bg-[#0a0a0a] flex flex-col">
        <div className="p-4 border-b border-[#1a1a1a]">
          <h1 className="text-sm font-bold text-white tracking-tight flex items-center gap-2">
            <span className="w-2 h-2 bg-white rounded-full"></span>
            ATLAS AI
          </h1>
        </div>
        <nav className="flex-1 py-4 flex flex-col gap-0.5 px-2">
          {['Overview', 'Architecture', 'Risk', 'Security', 'Evolution', 'AI Assistant', 'ML Model'].map((item) => (
            <button 
              key={item} 
              onClick={() => setActiveTab(item)}
              className={`w-full text-left px-3 py-1.5 text-xs rounded-sm transition-colors ${activeTab === item ? 'bg-white/10 text-white font-medium' : 'text-zinc-500 hover:text-zinc-300 hover:bg-white/5'}`}
            >
              {item}
            </button>
          ))}
        </nav>
        <div className="p-4 border-t border-[#1a1a1a] text-[10px] text-zinc-600 font-mono">
          System Core v1.1.0
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 flex flex-col overflow-hidden bg-[#050505]">
        {/* Header */}
        <header className="border-b border-[#1a1a1a] px-6 py-4 flex justify-between items-center bg-[#0a0a0a]/50 shrink-0">
          <div className="flex flex-col">
            <div className="flex items-center gap-3">
              <h2 className="text-lg font-medium text-white">{repoId}</h2>
              <span className="text-[10px] px-1.5 py-0.5 bg-[#1a1a1a] border border-[#2a2a2a] rounded-sm font-mono text-zinc-400">main</span>
              <span className="text-[10px] px-1.5 py-0.5 bg-[#1a1a1a] border border-[#2a2a2a] rounded-sm font-mono text-zinc-400">HEAD</span>
            </div>
            <div className="flex items-center gap-2 mt-1 text-xs text-zinc-500">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span> Analysis Complete
              <span className="mx-1">•</span>
              <span className="font-mono text-[10px]">{jobState?.job_id?.split('-')[0]}</span>
            </div>
          </div>
          <button onClick={() => setAppState('idle')} className="btn-secondary text-xs">Analyze Another</button>
        </header>

        <div className="flex-1 overflow-auto p-6">
          <div className="max-w-7xl mx-auto h-full flex flex-col">
            
            {activeTab === 'Overview' && (
              <div className="space-y-6">
                <section>
                  <h3 className="text-xs font-semibold text-zinc-100 uppercase tracking-wider mb-3">System Overview</h3>
                  <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
                    {[
                      { label: 'Files', value: overview?.files ?? '—' },
                      { label: 'Classes', value: overview?.classes ?? '—' },
                      { label: 'Methods', value: overview?.methods ?? '—' },
                      { label: 'Dependencies', value: overview?.dependencies ?? '—' },
                      { label: 'Circular Deps', value: overview?.circular_dependencies ?? '—' },
                      { label: 'Health Score', value: overview?.health_score != null ? `${overview.health_score}%` : '—' },
                    ].map(stat => (
                      <div key={stat.label} className="card p-3 flex flex-col justify-between">
                        <p className="text-[10px] text-zinc-500 uppercase tracking-wider font-semibold">{stat.label}</p>
                        <p className="text-xl font-mono text-zinc-200 mt-2">{stat.value}</p>
                      </div>
                    ))}
                  </div>
                </section>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                  <div>
                    <h3 className="text-xs font-semibold text-zinc-100 uppercase tracking-wider mb-3">Recent Activity</h3>
                    <div className="card p-4 flex flex-col gap-3 text-xs font-mono">
                      <div className="flex justify-between text-zinc-400">
                        <span>Parsed ASTs</span>
                        <span className="text-emerald-400">OK</span>
                      </div>
                      <div className="flex justify-between text-zinc-400">
                        <span>Populated Graph Database</span>
                        <span className="text-emerald-400">OK</span>
                      </div>
                      <div className="flex justify-between text-zinc-400">
                        <span>Generated Embeddings</span>
                        <span className="text-emerald-400">OK</span>
                      </div>
                      <div className="flex justify-between text-zinc-400">
                        <span>Security Deterministic Scan</span>
                        <span className="text-emerald-400">OK</span>
                      </div>
                      <div className="mt-2 pt-2 border-t border-[#1a1a1a] flex justify-between text-zinc-500">
                        <span>Total Duration</span>
                        <span>{jobState?.completed_at ? ((new Date(jobState.completed_at).getTime() - new Date(jobState.created_at).getTime()) / 1000).toFixed(1) + 's' : '—'}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {activeTab === 'Architecture' && (
              <section className="flex-1 flex flex-col">
                <h3 className="text-xs font-semibold text-zinc-100 uppercase tracking-wider mb-3 flex justify-between items-center">
                  Multi-Graph Visualizer
                  {graphData?.nodes?.length > 0 && <span className="text-[10px] font-mono text-zinc-500 normal-case">{graphData.nodes.length} nodes parsed</span>}
                </h3>
                <div className="card flex-1 min-h-[600px] relative overflow-hidden bg-[#0c0c0e]">
                  <ArchitectureGraph data={graphData} />
                </div>
              </section>
            )}

            {activeTab === 'Risk' && (
              <section className="flex-1 flex flex-col">
                <h3 className="text-xs font-semibold text-zinc-100 uppercase tracking-wider mb-3 flex items-center gap-2">
                  ML Risk Assessment
                  <span className="text-[10px] font-mono text-zinc-500 normal-case border border-zinc-800 bg-zinc-900 px-1.5 py-0.5 rounded-sm">Powered by {riskData?.model_used || 'XGBoost'}</span>
                  {typeof riskData?.overall_risk_score === 'number' && (
                    <span className="text-[10px] font-mono text-zinc-400 normal-case border border-zinc-800 bg-zinc-900 px-1.5 py-0.5 rounded-sm">
                      Avg Risk: {riskData.overall_risk_score}%
                    </span>
                  )}
                </h3>
                <div className="card flex-1 overflow-auto p-4">
                  {riskData?.high_risk_files ? <RiskTable data={riskData.high_risk_files} /> : <div className="p-4 text-xs text-zinc-500">Loading risk predictions...</div>}
                </div>
              </section>
            )}
            
            {activeTab === 'Security' && (
              <section className="flex-1 flex flex-col">
                <h3 className="text-xs font-semibold text-zinc-100 uppercase tracking-wider mb-3 flex items-center gap-2">
                  Security Assessment
                  <span className="text-[10px] font-mono text-zinc-500 normal-case border border-zinc-800 bg-zinc-900 px-1.5 py-0.5 rounded-sm">Regex Scan</span>
                </h3>
                <div className="card flex-1 overflow-auto p-4">
                  {securityData ? <SecurityTable data={securityData} /> : <div className="p-4 text-xs text-zinc-500">Loading security findings...</div>}
                </div>
              </section>
            )}

            {activeTab === 'Evolution' && (
              <section className="flex-1 flex flex-col">
                <h3 className="text-xs font-semibold text-zinc-100 uppercase tracking-wider mb-3">Code Evolution & Churn</h3>
                <div className="card flex-1 overflow-auto p-4">
                  {evolutionData ? <EvolutionTimeline data={evolutionData} /> : <div className="p-4 text-xs text-zinc-500">Extracting git history...</div>}
                </div>
              </section>
            )}
            
            {activeTab === 'AI Assistant' && (
              <section className="flex-1 flex flex-col">
                <h3 className="text-xs font-semibold text-zinc-100 uppercase tracking-wider mb-3">AI Assistant (Qdrant RAG)</h3>
                <div className="card flex-1 relative overflow-hidden bg-[#0c0c0e]">
                  <AIAssistant repoId={repoId} />
                </div>
              </section>
            )}
            
            {activeTab === 'ML Model' && (
              <section className="flex-1 flex flex-col">
                <h3 className="text-xs font-semibold text-zinc-100 uppercase tracking-wider mb-3">ML Model Health & Metrics</h3>
                <div className="card flex-1 overflow-auto p-4">
                  <MLPanel />
                </div>
              </section>
            )}

          </div>
        </div>
      </main>
    </div>
  );
}

export default App;
