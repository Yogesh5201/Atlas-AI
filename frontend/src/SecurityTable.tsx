
export default function SecurityTable({ data }: { data: any[] }) {
  if (!data || data.length === 0) {
    return <div className="text-sm text-zinc-500">No security vulnerabilities detected.</div>;
  }

  return (
    <div className="space-y-3">
      {data.map((item, i) => (
        <div key={i} className={`p-4 bg-zinc-800/20 border rounded-md flex flex-col gap-2 ${item.severity === 'CRITICAL' ? 'border-red-500/50' : 'border-amber-500/50'}`}>
          <div className="flex justify-between items-center">
            <span className="text-sm font-medium text-white truncate font-mono">{item.vulnerability}</span>
            <span className={`text-xs font-semibold px-2 py-1 rounded font-mono ${item.severity === 'CRITICAL' ? 'bg-red-500/10 text-red-400 border border-red-500/20' : 'bg-amber-500/10 text-amber-400 border border-amber-500/20'}`}>
              {item.severity}
            </span>
          </div>
          <div className="flex gap-4 text-xs font-mono text-zinc-500 mt-1">
            <span>File: {item.file}{item.line ? `:${item.line}` : ''}</span>
            <span>Type: {item.type}</span>
          </div>
        </div>
      ))}
    </div>
  );
}
