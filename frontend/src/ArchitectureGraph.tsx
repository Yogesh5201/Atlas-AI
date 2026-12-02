import { useState, useEffect, useCallback } from 'react';
import ReactFlow, {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  MarkerType,
  useNodesState,
  useEdgesState,
  useReactFlow,
  ReactFlowProvider,
  Panel,
} from 'reactflow';
import 'reactflow/dist/style.css';
import dagre from 'dagre';

type GraphType = 'full' | 'dfd' | 'class' | 'call';

interface RawNode { id: string; type: string; label: string; path?: string; [k: string]: any; }
interface RawEdge { source: string; target: string; type: string; }
interface GraphData { nodes?: RawNode[]; edges?: RawEdge[]; error?: string; }

// Edge visual vocabulary — one colour/meaning per relationship type.
const EDGE_STYLES: Record<string, { color: string; animated: boolean }> = {
  CONTAINS:   { color: '#52525b', animated: false },
  DEPENDS_ON: { color: '#0ea5e9', animated: false },
  IMPORTS:    { color: '#0ea5e9', animated: false },
  INHERITS:   { color: '#818cf8', animated: false },
  CALLS:      { color: '#f59e0b', animated: true },
};

// Per-view dagre configuration. Each view has a single, clear purpose, so it
// gets its own flow direction and generous spacing (nodes never overlap; the
// graph is meant to be read, not decoded).
const LAYOUT_BY_VIEW: Record<GraphType, { dir: 'TB' | 'LR'; ranksep: number; nodesep: number }> = {
  full: { dir: 'TB', ranksep: 120, nodesep: 55 },
  dfd:  { dir: 'LR', ranksep: 220, nodesep: 80 },
  class:{ dir: 'TB', ranksep: 100, nodesep: 55 },
  call: { dir: 'LR', ranksep: 200, nodesep: 60 },
};

const NODE_HEIGHT = 46;
const MIN_NODE_WIDTH = 160;
const MAX_NODE_WIDTH = 340;

const nodeWidthFor = (label: string) =>
  Math.min(MAX_NODE_WIDTH, Math.max(MIN_NODE_WIDTH, (label?.length || 8) * 7.7 + 48));

// Lay out with dagre AND pin each node's rendered width/height to exactly what
// dagre reserved for it. If the DOM node were allowed to size to its content,
// its real width would differ from dagre's estimate and neighbours would
// overlap — pinning the width is what actually keeps the graph clean.
const getLayoutedElements = (
  nodes: any[],
  edges: any[],
  cfg: { dir: 'TB' | 'LR'; ranksep: number; nodesep: number },
) => {
  const dagreGraph = new dagre.graphlib.Graph();
  dagreGraph.setDefaultEdgeLabel(() => ({}));
  const isHorizontal = cfg.dir === 'LR';
  dagreGraph.setGraph({ rankdir: cfg.dir, ranksep: cfg.ranksep, nodesep: cfg.nodesep, marginx: 24, marginy: 24 });

  nodes.forEach((node) => {
    const width = nodeWidthFor(node.data.label);
    node.__w = width;
    dagreGraph.setNode(node.id, { width, height: NODE_HEIGHT });
  });
  edges.forEach((edge) => dagreGraph.setEdge(edge.source, edge.target));

  dagre.layout(dagreGraph);

  nodes.forEach((node) => {
    const p = dagreGraph.node(node.id);
    node.position = { x: p.x - p.width / 2, y: p.y - p.height / 2 };
    node.targetPosition = isHorizontal ? 'left' : 'top';
    node.sourcePosition = isHorizontal ? 'right' : 'bottom';
    node.style = { ...node.style, width: node.__w, height: NODE_HEIGHT };
    delete node.__w;
  });

  return { nodes, edges };
};

function FlowComponent({ data }: { data: GraphData }) {
  const [graphType, setGraphType] = useState<GraphType>('full');
  const [selectedNode, setSelectedNode] = useState<RawNode | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [legendOpen, setLegendOpen] = useState(true);
  const [hiddenCount, setHiddenCount] = useState(0);

  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const { fitView } = useReactFlow();

  const getNodeStyle = (type: string) => {
    switch (type) {
      case 'Class': return { bg: '#1e1b4b', border: '#4338ca', color: '#c7d2fe', shape: '4px' };
      case 'Method':
      case 'Function': return { bg: '#064e3b', border: '#059669', color: '#a7f3d0', shape: '16px' };
      case 'Directory': return { bg: '#451a03', border: '#d97706', color: '#fde68a', shape: '2px' };
      case 'File': return { bg: '#18181b', border: '#52525b', color: '#e4e4e7', shape: '4px' };
      case 'Repository': return { bg: '#3b0764', border: '#a21caf', color: '#f0abfc', shape: '4px' };
      default: return { bg: '#18181b', border: '#3f3f46', color: '#d4d4d8', shape: '4px' };
    }
  };

  // Build the filtered node/edge set for the active view.
  //
  // GUIDING RULE: every node shown in a relationship view must actually take
  // part in a relationship of that view's type. We never invent an edge to
  // connect a lonely node — instead we hide nodes that have no real link, so
  // "everything on screen is connected" holds honestly. The Architecture view
  // is the one complete map; it is a pure CONTAINS tree, so it is connected by
  // construction.
  useEffect(() => {
    if (!data?.nodes) return;

    const allNodes: RawNode[] = data.nodes;
    const allEdges: RawEdge[] = data.edges || [];

    const classIds = new Set(allNodes.filter(n => n.type === 'Class').map(n => n.id));
    const methodsInClass = new Set(
      allEdges.filter(e => e.type === 'CONTAINS' && classIds.has(e.source)).map(e => e.target),
    );

    let fNodes: RawNode[] = [];
    let fEdges: RawEdge[] = [];
    let candidateCount = 0;
    const cfg = LAYOUT_BY_VIEW[graphType];

    if (graphType === 'dfd') {
      // File-to-file dependency flow. Show ONLY files that have a real
      // DEPENDS_ON link (directories and dependency-free files are omitted —
      // they belong on the Architecture map, not in a flow diagram).
      const depEdges = allEdges.filter(e => e.type === 'DEPENDS_ON');
      const connected = new Set<string>();
      depEdges.forEach(e => { connected.add(e.source); connected.add(e.target); });
      const files = allNodes.filter(n => n.type === 'File');
      candidateCount = files.length;
      fNodes = files.filter(n => connected.has(n.id));
      const ids = new Set(fNodes.map(n => n.id));
      fEdges = depEdges.filter(e => ids.has(e.source) && ids.has(e.target));
    } else if (graphType === 'class') {
      // Class hierarchy + the methods each class owns. Keep only classes/methods
      // that participate in an edge (a class with methods is connected via
      // CONTAINS; an inheritance chain via INHERITS). Truly isolated classes
      // are hidden rather than left floating.
      const candidates = allNodes.filter(
        n => n.type === 'Class' || (n.type === 'Method' && methodsInClass.has(n.id)),
      );
      candidateCount = candidates.length;
      const candIds = new Set(candidates.map(n => n.id));
      const relevant = allEdges.filter(
        e => candIds.has(e.source) && candIds.has(e.target) &&
             (e.type === 'INHERITS' || (e.type === 'CONTAINS' && classIds.has(e.source))),
      );
      const connected = new Set<string>();
      relevant.forEach(e => { connected.add(e.source); connected.add(e.target); });
      fNodes = candidates.filter(n => connected.has(n.id));
      const ids = new Set(fNodes.map(n => n.id));
      fEdges = relevant.filter(e => ids.has(e.source) && ids.has(e.target));
    } else if (graphType === 'call') {
      // Resolved call graph. Only methods/functions that actually participate
      // in a CALLS edge are shown, so the view isn't a field of orphans.
      const callEdges = allEdges.filter(e => e.type === 'CALLS');
      const connected = new Set<string>();
      callEdges.forEach(e => { connected.add(e.source); connected.add(e.target); });
      const funcs = allNodes.filter(n => n.type === 'Method' || n.type === 'Function');
      candidateCount = funcs.length;
      fNodes = funcs.filter(n => connected.has(n.id));
      const ids = new Set(fNodes.map(n => n.id));
      fEdges = callEdges.filter(e => ids.has(e.source) && ids.has(e.target));
    } else {
      // Full architecture: the complete containment skeleton
      // (Repository → Directory → File → Class) using CONTAINS only, so it
      // reads as one clean tree instead of a tangle of every edge type.
      fNodes = allNodes.filter(n => n.type !== 'Method' && n.type !== 'Function');
      candidateCount = fNodes.length;
      const ids = new Set(fNodes.map(n => n.id));
      fEdges = allEdges.filter(e => ids.has(e.source) && ids.has(e.target) && e.type === 'CONTAINS');
    }

    setHiddenCount(Math.max(0, candidateCount - fNodes.length));

    // Only the Classes view mixes two edge types (CONTAINS + INHERITS), so it is
    // the only view that needs edge labels; elsewhere colour + legend suffice.
    const showEdgeLabels = graphType === 'class';

    const rawNodes = fNodes.map(n => {
      const style = getNodeStyle(n.type);
      return {
        id: n.id,
        data: { label: n.label, fullData: n },
        position: { x: 0, y: 0 },
        style: {
          background: style.bg,
          color: style.color,
          border: `1px solid ${style.border}`,
          borderRadius: style.shape,
          fontSize: '12px',
          fontFamily: 'monospace',
          padding: '8px 12px',
          boxShadow: '0 4px 6px -1px rgba(0, 0, 0, 0.5)',
          opacity: 1,
          boxSizing: 'border-box' as const,
          whiteSpace: 'nowrap' as const,
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          textAlign: 'center' as const,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        },
      };
    });

    const rawEdges = fEdges.map(e => {
      const es = EDGE_STYLES[e.type] || { color: '#71717a', animated: false };
      return {
        id: `${e.source}-${e.target}-${e.type}`,
        source: e.source,
        target: e.target,
        label: showEdgeLabels && e.type !== 'CONTAINS' ? e.type : '',
        animated: es.animated,
        style: { stroke: es.color, strokeWidth: 1.5 },
        labelStyle: { fill: '#a1a1aa', fontSize: 10, fontFamily: 'monospace' },
        labelBgStyle: { fill: '#0c0c0e', fillOpacity: 0.7 },
        markerEnd: { type: MarkerType.ArrowClosed, color: es.color },
      };
    });

    const { nodes: layoutedNodes, edges: layoutedEdges } = getLayoutedElements(rawNodes, rawEdges, cfg);

    setNodes(layoutedNodes);
    setEdges(layoutedEdges);
    setSelectedNode(null);
    setTimeout(() => fitView({ padding: 0.2, duration: 400 }), 60);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, graphType]);

  // Neighbour highlighting: when a node is selected, dim everything except the
  // node, its direct neighbours, and the edges connecting them.
  useEffect(() => {
    if (!selectedNode) {
      setNodes(nds => nds.map(n => ({ ...n, style: { ...n.style, opacity: 1 } })));
      setEdges(eds => eds.map(e => ({
        ...e,
        style: { ...e.style, opacity: 1 },
        labelStyle: { ...(e as any).labelStyle, opacity: 1 },
      })));
      return;
    }
    const sel = selectedNode.id;
    const neighbours = new Set<string>([sel]);
    edges.forEach(e => {
      if (e.source === sel) neighbours.add(e.target);
      if (e.target === sel) neighbours.add(e.source);
    });
    setNodes(nds => nds.map(n => ({
      ...n,
      style: { ...n.style, opacity: neighbours.has(n.id) ? 1 : 0.12 },
    })));
    setEdges(eds => eds.map(e => {
      const on = e.source === sel || e.target === sel;
      return {
        ...e,
        style: { ...e.style, opacity: on ? 1 : 0.06, strokeWidth: on ? 2.5 : 1 },
        labelStyle: { ...(e as any).labelStyle, opacity: on ? 1 : 0 },
      };
    }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedNode]);

  // Search: dim non-matches and focus the viewport on the matches.
  useEffect(() => {
    if (!searchQuery) {
      if (!selectedNode) setNodes(nds => nds.map(n => ({ ...n, style: { ...n.style, opacity: 1 } })));
      return;
    }
    const q = searchQuery.toLowerCase();
    const matchIds: string[] = [];
    setNodes(nds => nds.map(n => {
      const isMatch =
        n.data.label.toLowerCase().includes(q) ||
        n.data.fullData?.path?.toLowerCase().includes(q);
      if (isMatch) matchIds.push(n.id);
      return { ...n, style: { ...n.style, opacity: isMatch ? 1 : 0.15 } };
    }));
    if (matchIds.length) {
      setTimeout(() => fitView({ padding: 0.3, duration: 600, nodes: matchIds.map(id => ({ id })) }), 40);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchQuery]);

  const onNodeClick = useCallback((_evt: any, node: any) => {
    setSelectedNode(node.data.fullData);
  }, []);

  const onPaneClick = useCallback(() => setSelectedNode(null), []);

  if (!data || !data.nodes) return <div className="p-8 text-zinc-500 font-mono">Loading...</div>;
  if (data.error) return <div className="p-8 text-red-500 font-mono">{data.error}</div>;

  const relLabel = graphType === 'dfd' ? 'DEPENDS_ON' : graphType === 'call' ? 'CALLS' : graphType === 'class' ? 'class' : 'CONTAINS';

  const emptyState = nodes.length === 0 && (
    <div className="absolute inset-0 flex items-center justify-center z-10 pointer-events-none">
      <div className="bg-[#18181b] border border-zinc-800 p-6 rounded-lg text-center shadow-xl pointer-events-auto">
        <h3 className="text-zinc-300 font-medium mb-2">No {graphType === 'full' ? 'architecture' : graphType} relationships detected</h3>
        <p className="text-zinc-500 text-sm">The analyzed repository does not contain this relationship type.</p>
      </div>
    </div>
  );

  // Legend entries relevant to the active view (edges + node kinds shown).
  const nodeLegend = graphType === 'dfd'
    ? [['File', '#18181b', '#52525b', '4px']]
    : graphType === 'class'
    ? [['Class', '#1e1b4b', '#4338ca', '4px'], ['Method', '#064e3b', '#059669', '16px']]
    : graphType === 'call'
    ? [['Method / Function', '#064e3b', '#059669', '16px']]
    : [['Repository', '#3b0764', '#a21caf', '4px'], ['Directory', '#451a03', '#d97706', '2px'], ['File', '#18181b', '#52525b', '4px'], ['Class', '#1e1b4b', '#4338ca', '4px']];

  const edgeLegend = graphType === 'dfd'
    ? [['DEPENDS_ON', '#0ea5e9']]
    : graphType === 'class'
    ? [['CONTAINS', '#52525b'], ['INHERITS', '#818cf8']]
    : graphType === 'call'
    ? [['CALLS', '#f59e0b']]
    : [['CONTAINS', '#52525b']];

  return (
    <div className="relative w-full h-full flex flex-col bg-[#0c0c0e]">
      {/* Dark-theme the React Flow zoom controls so the buttons are clearly
          visible against the dark canvas. */}
      <style>{`
        .react-flow__controls { box-shadow: 0 4px 12px rgba(0,0,0,0.6); border-radius: 6px; overflow: hidden; }
        .react-flow__controls-button {
          background: #18181b; border-bottom: 1px solid #27272a; width: 30px; height: 30px;
        }
        .react-flow__controls-button:hover { background: #27272a; }
        .react-flow__controls-button svg { fill: #d4d4d8; max-width: 14px; max-height: 14px; }
      `}</style>

      <div className="h-14 border-b border-zinc-800 bg-[#121214] flex items-center justify-between px-4 z-10 shadow-sm">
        <div className="flex space-x-2">
          {(['full', 'dfd', 'class', 'call'] as GraphType[]).map(t => (
            <button
              key={t}
              onClick={() => { setGraphType(t); setSelectedNode(null); setSearchQuery(''); }}
              className={`px-3 py-1.5 rounded text-xs font-medium uppercase tracking-wider transition-colors ${graphType === t ? 'bg-indigo-600 text-white' : 'bg-zinc-800 text-zinc-400 hover:bg-zinc-700'}`}
            >
              {t === 'full' ? 'Architecture' : t === 'dfd' ? 'Data Flow' : t === 'class' ? 'Classes' : 'Calls'}
            </button>
          ))}
        </div>
        <div className="flex items-center space-x-4">
          <input
            type="text"
            placeholder="Search nodes..."
            className="bg-[#18181b] border border-zinc-700 rounded px-3 py-1.5 text-sm text-white focus:outline-none focus:border-indigo-500 font-mono w-64"
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
          />
          <button onClick={() => fitView({ duration: 800 })} className="text-zinc-400 hover:text-white px-2 py-1" title="Fit view to screen">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 8V4m0 0h4M4 4l5 5m11-1V4m0 0h-4m4 0l-5 5M4 16v4m0 0h4m-4 0l5-5m11 5l-5-5m5 5v-4m0 4h-4" /></svg>
          </button>
        </div>
      </div>

      <div className="flex-1 flex overflow-hidden">
        <div className="flex-1 relative">
          {emptyState}
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onNodeClick={onNodeClick}
            onPaneClick={onPaneClick}
            fitView
            minZoom={0.05}
            maxZoom={2.5}
            zoomOnScroll
            panOnScroll={false}
            attributionPosition="bottom-right"
          >
            <Background color="#27272a" variant={BackgroundVariant.Dots} />
            {/* Zoom in / out / fit / lock — bottom-left, unobstructed. */}
            <Controls showInteractive={false} />
            <MiniMap style={{ backgroundColor: '#18181b' }} nodeColor="#3f3f46" maskColor="rgba(0,0,0,0.5)" pannable zoomable />

            <Panel position="top-left" className="bg-[#121214]/95 rounded border border-zinc-800 backdrop-blur-sm text-xs font-mono text-zinc-400 shadow-lg">
              <button
                onClick={() => setLegendOpen(o => !o)}
                className="w-full flex items-center justify-between gap-3 px-3 py-2 text-zinc-300 hover:text-white"
              >
                <span className="font-bold">LEGEND — {graphType === 'full' ? 'ARCHITECTURE' : graphType === 'dfd' ? 'DATA FLOW' : graphType.toUpperCase()}</span>
                <span className="text-zinc-500">{legendOpen ? '▾' : '▸'}</span>
              </button>
              {legendOpen && (
                <div className="px-3 pb-3">
                  {nodeLegend.map(([label, bg, border, shape]) => (
                    <div key={label} className="flex items-center gap-2 mb-1">
                      <div className="w-3 h-3 shrink-0" style={{ background: bg as string, border: `1px solid ${border}`, borderRadius: shape as string }}></div> {label}
                    </div>
                  ))}
                  <div className="mt-2 pt-1 border-t border-zinc-800">
                    {edgeLegend.map(([label, color]) => (
                      <div key={label} className="flex items-center gap-2 mb-1">
                        <div className="w-4 h-0.5 shrink-0" style={{ background: color as string }}></div> {label}
                      </div>
                    ))}
                  </div>
                  <div className="mt-2 pt-1 border-t border-zinc-800 text-zinc-500">{nodes.length} nodes · {edges.length} edges</div>
                  {graphType !== 'full' && hiddenCount > 0 && (
                    <div className="mt-1 text-zinc-600 leading-snug max-w-[190px]">
                      {hiddenCount} node{hiddenCount === 1 ? '' : 's'} with no {relLabel} link hidden — see the Architecture tab for the full map.
                    </div>
                  )}
                </div>
              )}
            </Panel>
          </ReactFlow>
        </div>

        {selectedNode && (
          <div className="w-80 bg-[#121214] border-l border-zinc-800 flex flex-col shadow-2xl z-20 overflow-y-auto">
            <div className="p-4 border-b border-zinc-800 flex justify-between items-center bg-[#18181b]">
              <h2 className="font-bold text-zinc-200 uppercase tracking-wider text-sm flex items-center gap-2">
                <span className="px-2 py-0.5 bg-indigo-900/50 text-indigo-400 rounded border border-indigo-800/50 text-xs">{selectedNode.type}</span>
              </h2>
              <button onClick={() => setSelectedNode(null)} className="text-zinc-500 hover:text-white">✕</button>
            </div>
            <div className="p-4 space-y-4 font-mono text-sm">
              <div>
                <div className="text-zinc-500 text-xs mb-1">IDENTIFIER</div>
                <div className="text-zinc-200 break-all bg-[#09090b] p-2 rounded border border-zinc-800">{selectedNode.label}</div>
              </div>

              {selectedNode.path && (
                <div>
                  <div className="text-zinc-500 text-xs mb-1">PATH</div>
                  <div className="text-zinc-400 text-xs break-all leading-relaxed">{selectedNode.path}</div>
                </div>
              )}

              <div className="grid grid-cols-2 gap-2 pt-2">
                <div className="bg-[#09090b] border border-zinc-800 p-2 rounded text-center">
                  <div className="text-zinc-500 text-xs">INBOUND</div>
                  <div className="text-indigo-400 text-lg font-bold">{(data.edges || []).filter(e => e.target === selectedNode.id).length}</div>
                </div>
                <div className="bg-[#09090b] border border-zinc-800 p-2 rounded text-center">
                  <div className="text-zinc-500 text-xs">OUTBOUND</div>
                  <div className="text-emerald-400 text-lg font-bold">{(data.edges || []).filter(e => e.source === selectedNode.id).length}</div>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default function ArchitectureGraph(props: any) {
  return (
    <ReactFlowProvider>
      <FlowComponent {...props} />
    </ReactFlowProvider>
  );
}
