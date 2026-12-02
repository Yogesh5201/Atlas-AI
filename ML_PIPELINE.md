# ML Pipeline

The complete pipeline for the Defect Prediction Engine:

PROMISE -> Validate Dataset -> Clean Missing Values -> Remove Duplicates -> Select Compatible Features -> Analyze Class Distribution -> Train/Validation/Test Split -> Feature Preprocessing -> SMOTE (Training only) -> Train Model -> Evaluation.

## Model Selection
- **Baseline**: Logistic Regression
- **Production**: XGBoost

Evaluated via precision, recall, F1, ROC-AUC, and PR-AUC.
