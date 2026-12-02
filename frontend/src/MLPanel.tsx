
import { useState, useEffect } from "react";

export default function MLPanel() {
  const [modelInfo, setModelInfo] = useState<any>(null);
  const [evaluation, setEvaluation] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      fetch("http://localhost:8000/api/ml/model-info").then(r => r.json()),
      fetch("http://localhost:8000/api/ml/evaluation").then(r => r.json())
    ]).then(([info, evalData]) => {
      setModelInfo(info);
      setEvaluation(evalData);
      setLoading(false);
    }).catch(e => {
      console.error(e);
      setLoading(false);
    });
  }, []);

  if (loading) return <div className="p-4 text-xs text-zinc-500">Loading ML artifacts...</div>;
  if (modelInfo?.error) return <div className="p-4 text-xs text-red-500">{modelInfo.error}</div>;

  const metrics = modelInfo?.evaluation_metrics || {};
  const dist = modelInfo?.class_distribution || {};

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        
        {/* Model Metadata */}
        <section>
          <h3 className="text-xs font-semibold text-zinc-100 uppercase tracking-wider mb-3">Model Details</h3>
          <div className="card p-4 flex flex-col gap-3 text-xs font-mono">
            <div className="flex justify-between text-zinc-400">
              <span>Model Type</span>
              <span className="text-zinc-200">{modelInfo?.model_type} v{modelInfo?.model_version}</span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Dataset</span>
              <span className="text-zinc-200">{modelInfo?.dataset}</span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Training Samples</span>
              <span className="text-zinc-200">{modelInfo?.number_of_training_samples}</span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Test Samples</span>
              <span className="text-zinc-200">{modelInfo?.number_of_test_samples}</span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Features</span>
              <span className="text-zinc-200">{modelInfo?.feature_names?.join(", ")}</span>
            </div>
          </div>
        </section>

        {/* Performance */}
        <section>
          <h3 className="text-xs font-semibold text-zinc-100 uppercase tracking-wider mb-3">Primary Evaluation ({modelInfo?.model_type})</h3>
          <div className="card p-4 grid grid-cols-2 gap-4">
            <div>
              <p className="text-[10px] text-zinc-500 uppercase tracking-wider">Accuracy</p>
              <p className="text-lg font-mono text-emerald-400">{(metrics.accuracy * 100).toFixed(1)}%</p>
            </div>
            <div>
              <p className="text-[10px] text-zinc-500 uppercase tracking-wider">F1-Score</p>
              <p className="text-lg font-mono text-zinc-200">{(metrics.f1_score * 100).toFixed(1)}%</p>
            </div>
            <div>
              <p className="text-[10px] text-zinc-500 uppercase tracking-wider">ROC-AUC</p>
              <p className="text-lg font-mono text-zinc-200">{(metrics.roc_auc * 100).toFixed(1)}%</p>
            </div>
            <div>
              <p className="text-[10px] text-zinc-500 uppercase tracking-wider">Defect Recall</p>
              <p className="text-lg font-mono text-amber-400">{(metrics.defective_class_recall * 100).toFixed(1)}%</p>
            </div>
          </div>
        </section>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        
        {/* Class Distribution */}
        <section>
          <h3 className="text-xs font-semibold text-zinc-100 uppercase tracking-wider mb-3">Class Imbalance Analysis</h3>
          <div className="card p-4 flex flex-col gap-3 text-xs font-mono">
             <div className="flex justify-between text-zinc-400">
              <span>Raw Dataset Defect %</span>
              <span className="text-amber-400">{(dist.defect_percentage * 100).toFixed(1)}%</span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Raw Non-Defective (Train)</span>
              <span className="text-zinc-200">{dist.training_distribution?.["0"]}</span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Raw Defective (Train)</span>
              <span className="text-zinc-200">{dist.training_distribution?.["1"]}</span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Post-SMOTE Non-Defective</span>
              <span className="text-emerald-400">{dist.post_smote_training_distribution?.["0"]}</span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Post-SMOTE Defective</span>
              <span className="text-emerald-400">{dist.post_smote_training_distribution?.["1"]}</span>
            </div>
          </div>
        </section>

        {/* Model Comparison */}
        <section>
          <h3 className="text-xs font-semibold text-zinc-100 uppercase tracking-wider mb-3">Baseline Comparison</h3>
          <div className="card overflow-hidden">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#1a1a1a] text-zinc-400 font-mono">
                <tr>
                  <th className="p-3">Model</th>
                  <th className="p-3">Acc</th>
                  <th className="p-3">Recall</th>
                  <th className="p-3">F1</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1a1a1a] text-zinc-300 font-mono">
                {evaluation?.baselines && Object.entries(evaluation.baselines).map(([name, m]: [string, any]) => (
                  <tr key={name} className={name === modelInfo?.model_type ? "bg-emerald-900/10 text-emerald-400" : ""}>
                    <td className="p-3">{name}</td>
                    <td className="p-3">{(m.accuracy * 100).toFixed(1)}%</td>
                    <td className="p-3">{(m.defective_class_recall * 100).toFixed(1)}%</td>
                    <td className="p-3">{(m.f1_score * 100).toFixed(1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
