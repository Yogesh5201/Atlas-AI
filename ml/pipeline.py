import os
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import classification_report, roc_auc_score
from imblearn.over_sampling import SMOTE
import joblib

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../data/promise/raw"))
MODELS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../models/defect_predictor"))

class DefectPredictionPipeline:
    def __init__(self):
        if not os.path.exists(MODELS_DIR):
            os.makedirs(MODELS_DIR)

    def generate_mock_data(self) -> pd.DataFrame:
        """Generate synthetic dataset mimicking PROMISE for MVP."""
        np.random.seed(42)
        n_samples = 1000
        
        # Features: cyclomatic_complexity, halstead_effort, cbo, loc
        X = np.random.lognormal(mean=2.0, sigma=1.0, size=(n_samples, 4))
        
        # Risk score calculation
        risk = (X[:, 0] * 0.3) + (X[:, 1] * 0.001) + (X[:, 2] * 0.5) + (X[:, 3] * 0.05)
        y = (risk > np.percentile(risk, 80)).astype(int) # 20% defective class
        
        df = pd.DataFrame(X, columns=['cyclomatic_complexity', 'halstead_effort', 'cbo', 'loc'])
        df['defective'] = y
        return df

    def run_pipeline(self):
        print("Loading dataset...")
        df = self.generate_mock_data()
        
        X = df.drop(columns=['defective'])
        y = df['defective']
        
        print("Splitting dataset...")
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
        
        print("Preprocessing features...")
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)
        
        print("Applying SMOTE on training data only...")
        smote = SMOTE(random_state=42)
        X_train_resampled, y_train_resampled = smote.fit_resample(X_train_scaled, y_train)
        
        print("Training Logistic Regression...")
        model = LogisticRegression(random_state=42)
        model.fit(X_train_resampled, y_train_resampled)
        
        print("Evaluating model...")
        y_pred = model.predict(X_test_scaled)
        y_prob = model.predict_proba(X_test_scaled)[:, 1]
        
        print(classification_report(y_test, y_pred))
        print(f"ROC-AUC: {roc_auc_score(y_test, y_prob):.4f}")
        
        print("Saving model and scaler...")
        joblib.dump(model, os.path.join(MODELS_DIR, "model.joblib"))
        joblib.dump(scaler, os.path.join(MODELS_DIR, "scaler.joblib"))
        
        print("Pipeline complete.")

if __name__ == "__main__":
    pipeline = DefectPredictionPipeline()
    pipeline.run_pipeline()
