
from fastapi import APIRouter
import os
import json

router = APIRouter(prefix="/api/ml", tags=["ml"])

MODELS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../models/defect_predictor"))

@router.get("/model-info")
async def get_model_info():
    """Return model metadata."""
    try:
        with open(os.path.join(MODELS_DIR, "metadata.json"), "r") as f:
            metadata = json.load(f)
        with open(os.path.join(MODELS_DIR, "feature_schema.json"), "r") as f:
            schema = json.load(f)
        with open(os.path.join(MODELS_DIR, "evaluation.json"), "r") as f:
            evaluation = json.load(f)
            
        return {
            "model_type": metadata.get("model", "Unknown"),
            "model_version": metadata.get("model_version", "1.0.0"),
            "dataset": metadata.get("dataset", "Unknown"),
            "number_of_training_samples": sum(metadata.get("class_distribution", {}).get("training_distribution", {}).values()),
            "number_of_test_samples": sum(metadata.get("class_distribution", {}).get("test_distribution", {}).values()),
            "feature_count": len(schema.get("features", [])),
            "feature_names": schema.get("features", []),
            "evaluation_metrics": evaluation.get("baselines", {}).get(metadata.get("model", "XGBoost"), {}),
            "training_timestamp": metadata.get("timestamp", "Unknown"),
            "class_distribution": metadata.get("class_distribution", {})
        }
    except Exception as e:
        return {"error": f"Model artifacts not found or incomplete: {e}"}

@router.get("/evaluation")
async def get_evaluation():
    """Return comprehensive evaluation results."""
    try:
        with open(os.path.join(MODELS_DIR, "evaluation.json"), "r") as f:
            evaluation = json.load(f)
        return evaluation
    except Exception as e:
        return {"error": f"Evaluation artifact not found: {e}"}
