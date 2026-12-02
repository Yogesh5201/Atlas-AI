# Dataset Documentation

This file documents the PROMISE Software Engineering Repository dataset used for the Defect Prediction Engine.

## Source
PROMISE Repository. Contains historical software metrics and defect labels.

## Preprocessing
- Handles missing values.
- Removes duplicates.
- Applies SMOTE (Synthetic Minority Over-sampling Technique) to the training set only to handle class imbalance.

## Features
Calculated from AST metrics: Cyclomatic Complexity, Halstead metrics, LOC, CK metrics.
