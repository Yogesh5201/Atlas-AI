
import pytest
import os
import json
import numpy as np
from fastapi.testclient import TestClient
from backend.main import app
from backend.core.defect_predictor import DefectPredictor
from backend.core.ml_pipeline import download_promise_data

client = TestClient(app)

def test_dataset_loading():
    df = download_promise_data()
    assert not df.empty
    assert "defects" in df.columns

def test_model_loading_and_prediction():
    predictor = DefectPredictor()
    # If trained properly, model is not None
    assert predictor.model is not None
    assert predictor.scaler is not None
    assert predictor.schema is not None
    
    # Prediction
    metrics = {"lines_of_code": 100, "cyclomatic_complexity": 10, "essential_complexity": 5, "design_complexity": 5, "halstead_length": 200}
    res = predictor.predict_risk(metrics)
    assert "risk_score" in res
    assert "risk_level" in res
    assert "top_factors" in res
    assert "shap_breakdown" in res
    assert "model_version" in res
    assert len(res["top_factors"]) > 0
    assert len(res["shap_breakdown"]) == 5


def test_shap_explanations_differ_across_profiles():
    predictor = DefectPredictor()
    assert predictor.model is not None

    small_clean = {"lines_of_code": 10, "cyclomatic_complexity": 1, "essential_complexity": 1, "design_complexity": 1, "halstead_length": 25}
    medium_coupled = {"lines_of_code": 120, "cyclomatic_complexity": 16, "essential_complexity": 9, "design_complexity": 3, "halstead_length": 420}
    large_complex = {"lines_of_code": 400, "cyclomatic_complexity": 45, "essential_complexity": 32, "design_complexity": 31, "halstead_length": 1300}

    r1 = predictor.predict_risk(small_clean)
    r2 = predictor.predict_risk(medium_coupled)
    r3 = predictor.predict_risk(large_complex)

    assert r1["top_factors"] != r2["top_factors"]
    assert r2["top_factors"] != r3["top_factors"]
    assert r1["top_factors"] != r3["top_factors"]
    assert r1["shap_breakdown"] != r2["shap_breakdown"]
    assert r2["shap_breakdown"] != r3["shap_breakdown"]
    assert r3["risk_score"] > r1["risk_score"]

def test_ml_model_info_api():
    response = client.get("/api/ml/model-info")
    assert response.status_code == 200
    data = response.json()
    if "error" not in data:
        assert "model_type" in data
        assert "evaluation_metrics" in data
        assert "class_distribution" in data

def test_ml_evaluation_api():
    response = client.get("/api/ml/evaluation")
    assert response.status_code == 200
    data = response.json()
    if "error" not in data:
        assert "baselines" in data
        assert "XGBoost" in data["baselines"]

def test_risk_api_missing_repo():
    response = client.get("/api/repositories/nonexistent-repo/risk")
    assert response.status_code == 200
    data = response.json()
    assert data["high_risk_files"] == []
    assert data["overall_risk_score"] == 0
