import os
import json
import pandas as pd
import numpy as np
import urllib.request
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier
from sklearn.metrics import classification_report, accuracy_score
from imblearn.over_sampling import SMOTE
import joblib

MODELS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../models/defect_predictor"))
DATA_URL = "https://raw.githubusercontent.com/promiseData/defect/master/data/jm1.csv" # PROMISE jm1 subset format

def download_promise_data():
    data_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data/promise/jm1.csv"))
    if not os.path.exists(data_path):
        raise Exception(
            "PROMISE JM1 dataset is unavailable.\n"
            "Please download the dataset from Kaggle: https://www.kaggle.com/datasets/iamsouvik/promise\n"
            f"Extract it and place 'jm1.csv' at the following location:\n{data_path}\n"
            "REAL dataset is required. Fake/synthetic data is prohibited."
        )
            
    # Load and explicitly verify we have the PROMISE jm1 dataset
    df = pd.read_csv(data_path)
    if 'defects' not in df.columns:
        raise Exception("Dataset does not contain 'defects' column. Not the valid PROMISE jm1 dataset.")
    return df

from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import precision_score, recall_score, f1_score, roc_auc_score, average_precision_score, confusion_matrix

def evaluate_model(y_true, y_pred, y_prob):
    cm = confusion_matrix(y_true, y_pred)
    tn, fp, fn, tp = cm.ravel()
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1_score": float(f1_score(y_true, y_pred, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, y_prob)),
        "pr_auc": float(average_precision_score(y_true, y_prob)),
        "specificity": float(tn / (tn + fp) if (tn + fp) > 0 else 0),
        "defective_class_recall": float(tp / (tp + fn) if (tp + fn) > 0 else 0),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}
    }

def run_pipeline():
    os.makedirs(MODELS_DIR, exist_ok=True)
    
    df = download_promise_data()
    
    df = df.replace('?', np.nan).dropna()
    for col in df.columns:
        df[col] = pd.to_numeric(df[col], errors='coerce')
    df = df.dropna()
    
    features = ['loc', 'v(g)', 'ev(g)', 'iv(g)', 'n']
    target = 'defects'
    available_features = [f for f in features if f in df.columns]
    
    X = df[available_features].to_numpy(dtype=float)
    y = df[target].astype(int).to_numpy()
    
    # Class imbalance analysis
    total_samples = len(y)
    defective_samples = int(y.sum())
    non_defective_samples = total_samples - defective_samples
    
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    
    smote = SMOTE(random_state=42)
    X_train_res, y_train_res = smote.fit_resample(X_train_scaled, y_train)
    
    distribution_stats = {
        "total_samples": total_samples,
        "non_defective_samples": non_defective_samples,
        "defective_samples": defective_samples,
        "defect_percentage": float(defective_samples / total_samples),
        "training_distribution": {"0": int((y_train == 0).sum()), "1": int((y_train == 1).sum())},
        "test_distribution": {"0": int((y_test == 0).sum()), "1": int((y_test == 1).sum())},
        "post_smote_training_distribution": {"0": int((y_train_res == 0).sum()), "1": int((y_train_res == 1).sum())}
    }
    
    models = {
        "Dummy": DummyClassifier(strategy="stratified", random_state=42),
        "Logistic Regression": LogisticRegression(random_state=42, max_iter=1000),
        "Random Forest": RandomForestClassifier(n_estimators=100, random_state=42, max_depth=10),
        "XGBoost": XGBClassifier(
            n_estimators=100,
            max_depth=6,
            learning_rate=0.1,
            subsample=0.8,
            colsample_bytree=0.8,
            min_child_weight=1,
            gamma=0,
            eval_metric='logloss',
            random_state=42
        )
    }
    
    evaluations = {}
    
    for name, model in models.items():
        model.fit(X_train_res, y_train_res)
        y_pred = model.predict(X_test_scaled)
        y_prob = model.predict_proba(X_test_scaled)[:, 1] if hasattr(model, "predict_proba") else y_pred
        evaluations[name] = evaluate_model(y_test, y_pred, y_prob)
    
    best_model_name = "XGBoost"
    best_model = models[best_model_name]
    
    joblib.dump(best_model, os.path.join(MODELS_DIR, 'model.joblib'))
    if hasattr(best_model, "save_model"):
        best_model.save_model(os.path.join(MODELS_DIR, 'model.ubj'))
    joblib.dump(scaler, os.path.join(MODELS_DIR, 'scaler.joblib'))
    
    schema = {
        "features": available_features,
        "target": target
    }
    with open(os.path.join(MODELS_DIR, 'feature_schema.json'), 'w') as f:
        json.dump(schema, f)
        
    metadata = {
        "model_version": "1.1.0",
        "model": best_model_name,
        "dataset": "PROMISE jm1",
        "random_seed": 42,
        "training_configuration": best_model.get_params() if hasattr(best_model, 'get_params') else {},
        "timestamp": pd.Timestamp.now().isoformat(),
        "class_distribution": distribution_stats
    }
    with open(os.path.join(MODELS_DIR, 'metadata.json'), 'w') as f:
        json.dump(metadata, f)
        
    with open(os.path.join(MODELS_DIR, 'evaluation.json'), 'w') as f:
        json.dump({"baselines": evaluations, "best_model": best_model_name}, f, indent=2)
        
    print("ML Pipeline completed successfully.")

if __name__ == "__main__":
    run_pipeline()
