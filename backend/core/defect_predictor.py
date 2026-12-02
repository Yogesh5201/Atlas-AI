import os
import joblib
import json
import numpy as np

MODELS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../models/defect_predictor"))

FEATURE_LABELS = {
    "v(g)": "Cyclomatic Complexity",
    "loc": "Lines of Code",
    "n": "Halstead Length",
    "ev(g)": "Essential Complexity",
    "iv(g)": "Design Complexity",
}


class DefectPredictor:
    def __init__(self):
        self.model = None
        self.scaler = None
        self.schema = None
        self.metadata = None
        self.explainer = None
        self.load_artifacts()

    def load_artifacts(self):
        try:
            self.scaler = joblib.load(os.path.join(MODELS_DIR, "scaler.joblib"))
            with open(os.path.join(MODELS_DIR, "feature_schema.json"), "r") as f:
                self.schema = json.load(f)
            with open(os.path.join(MODELS_DIR, "metadata.json"), "r") as f:
                self.metadata = json.load(f)

            joblib_path = os.path.join(MODELS_DIR, "model.joblib")
            ubj_path = os.path.join(MODELS_DIR, "model.ubj")
            try:
                self.model = joblib.load(joblib_path)
            except Exception as joblib_err:
                if os.path.exists(ubj_path):
                    from xgboost import XGBClassifier
                    clf = XGBClassifier()
                    clf.load_model(ubj_path)
                    self.model = clf
                else:
                    raise joblib_err

            try:
                import shap
                self.explainer = shap.TreeExplainer(self.model)
            except Exception as shap_err:
                print(f"Could not initialize SHAP TreeExplainer: {shap_err}")
                self.explainer = None
        except Exception as e:
            print(f"Could not load ML artifacts: {e}")

    @staticmethod
    def _extract_shap_vector(shap_values) -> np.ndarray:
        """Normalize SHAP output across versions/model types into a 1D vector."""
        if hasattr(shap_values, "values"):
            shap_values = shap_values.values
        if isinstance(shap_values, list):
            arr = np.asarray(shap_values[1] if len(shap_values) > 1 else shap_values[0])
        else:
            arr = np.asarray(shap_values)
        if arr.ndim == 3:
            # (samples, features, classes) -> take positive class (index 1) for sample 0
            return arr[0, :, 1 if arr.shape[2] > 1 else 0]
        if arr.ndim == 2:
            return arr[0]
        return arr

    @staticmethod
    def _coerce_metric(node_metrics: dict, key: str, default: float) -> float:
        val = node_metrics.get(key)
        if val is None:
            return float(default)
        try:
            return float(val)
        except (TypeError, ValueError):
            return float(default)

    def predict_risk(self, node_metrics: dict) -> dict:
        """
        Predict defect risk for a given file node and compute per-file SHAP explanations.
        """
        if not self.model or not self.scaler or not self.schema:
            return {"error": "Model unavailable"}

        features = self.schema["features"]
        x_input = []
        for f in features:
            if f == "v(g)":
                val = self._coerce_metric(node_metrics, "cyclomatic_complexity", 1)
            elif f == "loc":
                val = self._coerce_metric(node_metrics, "lines_of_code", 50)
            elif f == "n":
                val = self._coerce_metric(node_metrics, "halstead_length", 100)
            elif f == "ev(g)":
                val = self._coerce_metric(node_metrics, "essential_complexity", 1)
            elif f == "iv(g)":
                val = self._coerce_metric(node_metrics, "design_complexity", 1)
            else:
                val = self._coerce_metric(node_metrics, f, 0)
            x_input.append(val)

        x_arr = np.asarray([x_input], dtype=float)
        x_scaled = self.scaler.transform(x_arr)

        prob = self.model.predict_proba(x_scaled)[0]
        risk_prob = float(prob[1])

        top_factors = []
        shap_breakdown = []
        base_value = 0.0

        try:
            if self.explainer is None:
                import shap
                self.explainer = shap.TreeExplainer(self.model)

            shap_values = self.explainer.shap_values(x_scaled)
            sv = self._extract_shap_vector(shap_values)

            ev = getattr(self.explainer, "expected_value", 0.0)
            if isinstance(ev, (list, np.ndarray)):
                ev_arr = np.asarray(ev).ravel()
                base_value = float(ev_arr[1] if len(ev_arr) > 1 else ev_arr[0])
            else:
                base_value = float(ev)

            total_abs = float(np.sum(np.abs(sv))) or 1.0
            ranked_idx = np.argsort(np.abs(sv))[::-1]

            for idx in ranked_idx:
                feat = features[idx]
                label = FEATURE_LABELS.get(feat, feat)
                raw_val = x_input[idx]
                display_val = int(raw_val) if float(raw_val).is_integer() else round(float(raw_val), 2)
                contribution = float(sv[idx])
                share_pct = round(abs(contribution) / total_abs * 100.0, 1)
                direction = "increased" if contribution > 0 else "decreased" if contribution < 0 else "neutral"

                shap_breakdown.append({
                    "feature": feat,
                    "label": label,
                    "value": display_val,
                    "shap_value": round(contribution, 4),
                    "share_pct": share_pct,
                    "direction": direction,
                })

            for item in shap_breakdown[:3]:
                sign = "+" if item["shap_value"] >= 0 else ""
                explanation = (
                    f"{item['label']} = {item['value']} "
                    f"({sign}{item['shap_value']:.2f} SHAP, {item['share_pct']:.0f}% share — {item['direction']} risk)"
                )
                top_factors.append(explanation)

        except Exception as e:
            print(f"SHAP explanation failed: {e}")
            top_factors = ["SHAP explanation unavailable"]

        return {
            "risk_score": round(risk_prob * 100),
            "risk_level": "HIGH" if risk_prob > 0.7 else "MEDIUM" if risk_prob > 0.4 else "LOW",
            "model_used": self.metadata.get("model", "XGBoost"),
            "model_version": self.metadata.get("model_version", "unknown"),
            "base_value": round(base_value, 4),
            "top_factors": top_factors,
            "shap_breakdown": shap_breakdown,
        }


defect_predictor = DefectPredictor()
