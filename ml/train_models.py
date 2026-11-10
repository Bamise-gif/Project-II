import pandas as pd
import numpy as np
from sklearn.ensemble import IsolationForest, RandomForestRegressor, RandomForestClassifier
from sklearn.model_selection import train_test_split, GroupShuffleSplit
from sklearn.metrics import classification_report, mean_absolute_error, roc_auc_score
import xgboost as xgb
import joblib

import os
_csv = "sensor_data.csv"
if not os.path.exists(_csv) and os.path.exists(os.path.join("..", "data", "sensor_data.csv")):
    _csv = os.path.join("..", "data", "sensor_data.csv")
df = pd.read_csv(_csv)

# ---------- Group-based split: hold out whole assets for generalization ----------
# Assets are split so test assets are completely unseen during training.
groups = df["asset_id"].values
gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
train_idx, test_idx = next(gss.split(df, groups=groups))
train_df = df.iloc[train_idx].reset_index(drop=True)
test_df = df.iloc[test_idx].reset_index(drop=True)

print(f"Train assets: {train_df.asset_id.nunique()}  Test assets: {test_df.asset_id.nunique()}")
print(f"Train rows: {len(train_df)}  Test rows: {len(test_df)}")

# ---------- MODEL 1: Isolation Forest (Routine Anomaly Detection) ----------
print("\n=== Isolation Forest ===")
anomaly_features = ["temperature", "vibration", "current_draw"]
X_anom_train = train_df[anomaly_features]
X_anom_test = test_df[anomaly_features]

# Contamination tuned to observed anomaly rate in training data (avoid hard-coding 0.07)
contam = float(train_df["is_anomaly"].mean())
contam = min(max(contam, 0.01), 0.5)
print(f"Contamination: {contam:.3f}")

iso_forest = IsolationForest(contamination=contam, n_estimators=200,
                             max_samples="auto", random_state=42, n_jobs=-1)
iso_forest.fit(X_anom_train)

test_iso_pred = (iso_forest.predict(X_anom_test) == -1).astype(int)
print(classification_report(test_df["is_anomaly"], test_iso_pred, target_names=["Normal", "Anomaly"]))
joblib.dump(iso_forest, "model_isolation_forest.pkl")

# ---------- MODEL 2: XGBoost (Emergency Fault Detection) ----------
print("\n=== XGBoost (Emergency Fault) ===")
fault_features = ["temperature", "vibration", "current_draw", "age_years",
                  "days_since_maintenance", "is_anomaly"]
X_fault_train = train_df[fault_features]
y_fault_train = train_df["is_emergency_fault"]
X_fault_test = test_df[fault_features]
y_fault_test = test_df["is_emergency_fault"]

# Regularized XGBoost to reduce overfitting
pos = y_fault_train.sum()
neg = len(y_fault_train) - pos
scale_pos_weight = float(neg) / float(pos) if pos > 0 else 1.0

xgb_model = xgb.XGBClassifier(
    n_estimators=400, max_depth=5, learning_rate=0.05,
    min_child_weight=3, subsample=0.85, colsample_bytree=0.85,
    reg_alpha=0.05, reg_lambda=1.0, gamma=0.05,
    scale_pos_weight=scale_pos_weight,
    random_state=42, eval_metric="aucpr", early_stopping_rounds=30,
)
# validation split from training assets for early stopping
val_assets = train_df["asset_id"].drop_duplicates().sample(frac=0.2, random_state=7).values
val_mask = train_df["asset_id"].isin(val_assets)
xgb_model.fit(X_fault_train[~val_mask.values], y_fault_train[~val_mask.values],
              eval_set=[(X_fault_train[val_mask.values], y_fault_train[val_mask.values])],
              verbose=False)

y_pred = xgb_model.predict(X_fault_test)
print(classification_report(y_fault_test, y_pred, target_names=["No Fault", "Emergency Fault"]))
try:
    print(f"ROC-AUC: {roc_auc_score(y_fault_test, xgb_model.predict_proba(X_fault_test)[:,1]):.4f}")
except Exception:
    pass
joblib.dump(xgb_model, "model_xgboost.pkl")

# ---------- MODEL 2b: Random Forest (Backup) ----------
print("\n=== Random Forest (Backup Emergency Fault) ===")
rf_classifier = RandomForestClassifier(
    n_estimators=200, max_depth=6, min_samples_leaf=5,
    max_features="sqrt", class_weight="balanced", random_state=42, n_jobs=-1)
rf_classifier.fit(X_fault_train, y_fault_train)
y_pred_backup = rf_classifier.predict(X_fault_test)
print(classification_report(y_fault_test, y_pred_backup, target_names=["No Fault", "Emergency Fault"]))
joblib.dump(rf_classifier, "model_xgboost_backup_rf.pkl")

# ---------- MODEL 3: Random Forest Regression (RUL) ----------
print("\n=== Random Forest Regression (RUL) ===")
degrading_train = train_df[train_df["days_until_failure"] < 999]
degrading_test = test_df[test_df["days_until_failure"] < 999]

rul_features = ["temperature", "vibration", "current_draw", "age_years", "days_since_maintenance"]
X_rul_train = degrading_train[rul_features]
y_rul_train = degrading_train["days_until_failure"]
X_rul_test = degrading_test[rul_features]
y_rul_test = degrading_test["days_until_failure"]

rf_model = RandomForestRegressor(
    n_estimators=200, max_depth=8, min_samples_leaf=5,
    max_features="sqrt", random_state=42, n_jobs=-1)
rf_model.fit(X_rul_train, y_rul_train)
y_pred = rf_model.predict(X_rul_test)
mae = mean_absolute_error(y_rul_test, y_pred)
print(f"Mean Absolute Error: {mae:.2f} days")
joblib.dump(rf_model, "model_random_forest.pkl")

# ---------- MODEL 3b: XGBoost Regressor (Backup) ----------
print("\n=== XGBoost Regressor (Backup RUL) ===")
xgb_regressor = xgb.XGBRegressor(
    n_estimators=300, max_depth=5, learning_rate=0.05,
    min_child_weight=5, subsample=0.8, colsample_bytree=0.8,
    reg_alpha=0.1, reg_lambda=1.0, random_state=42,
    early_stopping_rounds=20, eval_metric="rmse")
xgb_regressor.fit(X_rul_train, y_rul_train,
                  eval_set=[(X_rul_test, y_rul_test)], verbose=False)
y_pred_backup = xgb_regressor.predict(X_rul_test)
mae_backup = mean_absolute_error(y_rul_test, y_pred_backup)
print(f"Mean Absolute Error (backup): {mae_backup:.2f} days")
joblib.dump(xgb_regressor, "model_rf_backup_xgb.pkl")

print("\nAll models trained and saved.")
print(f"Emergency fault rate (train/test): {train_df.is_emergency_fault.mean():.4f} / {test_df.is_emergency_fault.mean():.4f}")
print(f"Anomaly rate (train/test): {train_df.is_anomaly.mean():.4f} / {test_df.is_anomaly.mean():.4f}")
