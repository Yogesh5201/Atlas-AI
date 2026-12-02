import { useState } from 'react';

interface RetrievedChunk {
  file_path?: string;
  symbol?: string;
  type?: string;
  line_start?: number;
  line_end?: number;
  score?: number;
  snippet?: string;
}

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  evidence?: string[];
  retrieved?: RetrievedChunk[];
}

export default function AIAssistant({ repoId }: { repoId: string }) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    { id: 'initial', role: 'assistant', content: 'Hello! I am your Atlas AI Assistant. Ask me anything about the repository architecture, dependencies, or risk factors.' }
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSend = async () => {
    if (!input.trim()) return;
    
    const userMsg = { id: Date.now().toString(), role: 'user' as const, content: input.trim() };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setLoading(true);

    try {
      const res = await fetch(`http://localhost:8000/api/repositories/${repoId}/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: userMsg.content })
      });
      const data = await res.json();
      
      setMessages(prev => [...prev, {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: data.answer || "No answer received.",
        evidence: data.evidence,
        retrieved: data.retrieved,
      }]);
    } catch (e) {
      setMessages(prev => [...prev, {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: "Error: Could not connect to Atlas AI backend."
      }]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col h-full bg-zinc-950">
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.map((msg) => (
          <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[85%] rounded-lg p-3 ${msg.role === 'user' ? 'bg-zinc-100 text-zinc-900' : 'bg-zinc-900 border border-zinc-800 text-zinc-300'}`}>
              <div className="text-sm leading-relaxed whitespace-pre-wrap">{msg.content}</div>
              {msg.retrieved && msg.retrieved.length > 0 ? (
                <div className="mt-3 pt-3 border-t border-zinc-800">
                  <p className="text-xs text-zinc-500 font-medium mb-2">Retrieved sources ({msg.retrieved.length}):</p>
                  <div className="space-y-2">
                    {msg.retrieved.map((r, i) => (
                      <div key={i} className="bg-zinc-950 border border-zinc-800 rounded p-2">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-mono text-emerald-400 truncate">{r.file_path}</span>
                          {typeof r.score === 'number' && (
                            <span className="text-[10px] font-mono text-zinc-500 shrink-0">sim {r.score.toFixed(3)}</span>
                          )}
                        </div>
                        <div className="text-[10px] font-mono text-zinc-500 mt-0.5">
                          {r.type}:{r.symbol}
                          {typeof r.line_start === 'number' && (
                            <span> · L{r.line_start + 1}{typeof r.line_end === 'number' ? `–${r.line_end + 1}` : ''}</span>
                          )}
                        </div>
                        {r.snippet && (
                          <pre className="mt-1 text-[10px] font-mono text-zinc-400 whitespace-pre-wrap max-h-24 overflow-y-auto leading-snug">{r.snippet}</pre>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              ) : msg.evidence && msg.evidence.length > 0 ? (
                <div className="mt-3 pt-3 border-t border-zinc-800">
                  <p className="text-xs text-zinc-500 font-medium mb-1">Retrieved Context:</p>
                  <ul className="text-xs font-mono text-emerald-400 space-y-1">
                    {msg.evidence.map((ev, i) => (
                      <li key={i}>{ev.split('/').pop()}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          </div>
        ))}
        {loading && (
          <div className="flex justify-start">
            <div className="bg-zinc-900 border border-zinc-800 rounded-lg p-3 flex gap-1 items-center">
              <span className="w-1.5 h-1.5 rounded-full bg-zinc-500 animate-bounce" style={{ animationDelay: '0ms' }} />
              <span className="w-1.5 h-1.5 rounded-full bg-zinc-500 animate-bounce" style={{ animationDelay: '150ms' }} />
              <span className="w-1.5 h-1.5 rounded-full bg-zinc-500 animate-bounce" style={{ animationDelay: '300ms' }} />
            </div>
          </div>
        )}
      </div>
      
      <div className="p-4 border-t border-zinc-800 bg-zinc-950">
        <div className="relative flex items-center">
          <input
            type="text"
            className="w-full bg-zinc-900 border border-zinc-800 rounded-md py-2.5 pl-4 pr-12 text-sm text-zinc-100 placeholder-zinc-500 focus:outline-none focus:border-zinc-700"
            placeholder="Ask about the architecture..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleSend()}
            disabled={loading}
          />
          <button 
            onClick={handleSend}
            disabled={!input.trim() || loading}
            className="absolute right-2 p-1.5 text-zinc-400 hover:text-white disabled:opacity-50"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  );
}
