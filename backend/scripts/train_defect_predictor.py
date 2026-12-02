import os
import sys

# Ensure backend root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from backend.core.ml_pipeline import run_pipeline, download_promise_data
import json

def main():
    print("=" * 60)
    print("  ATLAS AI - SOFTWARE DEFECT PREDICTION TRAINING PIPELINE")
    print("=" * 60)
    print("\n[Step 1] Loading NASA PROMISE JM1 Dataset...")
    df = download_promise_data()
    print(f"  -> Total records loaded: {len(df)}")
    print(f"  -> Total columns: {len(df.columns)}")
    print(f"  -> Target column: 'defects'")
    
    print("\n[Step 2] Executing ML Training Pipeline with SMOTE & Multi-Model Baselines...")
    run_pipeline()
    
    print("\n[Step 3] Model Evaluation Results:")
    eval_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../models/defect_predictor/evaluation.json"))
    if os.path.exists(eval_path):
        with open(eval_path, "r") as f:
            eval_data = json.load(f)
        
        print("\n  Baseline Model Comparison on NASA JM1 Test Set:")
        print("  " + "-" * 65)
        print(f"  {'Model':<22} | {'Accuracy':<10} | {'F1-Score':<10} | {'ROC-AUC':<10}")
        print("  " + "-" * 65)
        for model_name, metrics in eval_data.get("baselines", {}).items():
            acc = f"{metrics.get('accuracy', 0):.4f}"
            f1 = f"{metrics.get('f1_score', 0):.4f}"
            roc = f"{metrics.get('roc_auc', 0):.4f}"
            print(f"  {model_name:<22} | {acc:<10} | {f1:<10} | {roc:<10}")
        print("  " + "-" * 65)
        print(f"\n  Best Performing Model Selected: {eval_data.get('best_model')}")
    
    print("\n[Step 4] Saved Artifacts in models/defect_predictor/:")
    print("  - model.joblib (Trained XGBoost model)")
    print("  - scaler.joblib (Fitted StandardScaler)")
    print("  - feature_schema.json (Selected McCabe/Halstead features)")
    print("  - metadata.json (Training configuration & distributions)")
    print("  - evaluation.json (Model comparison metrics)")
    print("\n" + "=" * 60)
    print("  TRAINING PIPELINE COMPLETE & READY FOR EVALUATION!")
    print("=" * 60)

if __name__ == "__main__":
    main()
