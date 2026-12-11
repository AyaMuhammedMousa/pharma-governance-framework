import pandas as pd
import numpy as np
import json
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    roc_auc_score,
    average_precision_score,
    fbeta_score,
    precision_recall_curve,
)

# ===== 1. تحميل البيانات =====
df = pd.read_csv("vaccine_sensor_cleaned.csv")
df['timestamp'] = pd.to_datetime(df['timestamp'])
df = df.sort_values(['batch_id', 'timestamp']).reset_index(drop=True)

print(f"عدد القراءات الكلي: {len(df)}")
print(f"نسبة الشذوذ الحقيقية: {df['is_anomaly'].mean() * 100:.2f}%")

# ===== 2. نفس المتغيرات المُشتقة من التجربة السابقة =====
df['temp_rolling_mean_3'] = df.groupby('batch_id')['temperature_celsius'].transform(
    lambda x: x.rolling(window=3, min_periods=1).mean()
)
df['temp_change_rate'] = df.groupby('batch_id')['temperature_celsius'].transform(
    lambda x: x.diff().fillna(0)
)
df['humidity_rolling_mean_3'] = df.groupby('batch_id')['humidity_percent'].transform(
    lambda x: x.rolling(window=3, min_periods=1).mean()
)

hop_dummies = pd.get_dummies(df['current_hop'], prefix='hop')
features = pd.concat([
    df[['temperature_celsius', 'humidity_percent',
        'temp_rolling_mean_3', 'temp_change_rate', 'humidity_rolling_mean_3']],
    hop_dummies
], axis=1)

labels = df['is_anomaly']

# ===== 3. تقسيم البيانات =====
X_train, X_test, y_train, y_test = train_test_split(
    features, labels, test_size=0.3, random_state=42, stratify=labels
)

# ===== 4. تدريب موديل Random Forest (Supervised) =====
# class_weight='balanced' يعوّض التفاوت بين نسبة الطبيعي والشاذ في البيانات
model = RandomForestClassifier(
    n_estimators=200,
    max_depth=10,
    class_weight='balanced',
    random_state=42
)
model.fit(X_train, y_train)

# ===== 5. التنبؤ عند threshold الافتراضي (0.5) =====
predicted = model.predict(X_test)
actual = y_test.values

# probabilities: العمود [1] هو احتمالية "شذوذ" (True)
# محتاجينها لحساب PR-AUC وROC-AUC ولضبط الـ threshold لاحقاً
y_proba = model.predict_proba(X_test)[:, 1]

true_positive = np.sum((actual == True) & (predicted == True))
true_negative = np.sum((actual == False) & (predicted == False))
false_positive = np.sum((actual == False) & (predicted == True))
false_negative = np.sum((actual == True) & (predicted == False))

total = len(actual)
accuracy = (true_positive + true_negative) / total
precision = true_positive / (true_positive + false_positive) if (true_positive + false_positive) > 0 else 0
recall = true_positive / (true_positive + false_negative) if (true_positive + false_negative) > 0 else 0
f1_score = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0
specificity = true_negative / (true_negative + false_positive) if (true_negative + false_positive) > 0 else 0

# False Positive Rate و False Negative Rate: مكملتين لـ Specificity و Recall
# FPR = نسبة الحالات الطبيعية اللي اتصنّفت غلط كشاذة (= 1 - Specificity)
# FNR = نسبة الحالات الشاذة اللي فاتت الموديل (= 1 - Recall) — رقم حساس جداً في سياق سلامة الدواء
fpr = false_positive / (false_positive + true_negative) if (false_positive + true_negative) > 0 else 0
fnr = false_negative / (false_negative + true_positive) if (false_negative + true_positive) > 0 else 0

# Balanced Accuracy: متوسط (Recall + Specificity)
# أعدل من الـ Accuracy العادية في البيانات غير المتوازنة (هنا 81% تقريباً "طبيعي")،
# لأن الـ Accuracy العادية ممكن تدّي انطباع مبالغ فيه حتى لو الموديل بيهمل الفئة الأقل
balanced_accuracy = (recall + specificity) / 2

# F2-Score: بيدي وزن مضاعف للـ Recall عن الـ Precision (beta=2)
# مناسب هنا لأن تفويت شذوذ حقيقي (False Negative) أخطر من إنذار كاذب (False Positive)
# في سياق سلامة سلسلة إمداد اللقاحات/الأدوية
f2_score = fbeta_score(actual, predicted, beta=2)

print("\n===== نتائج موديل Random Forest (Supervised) عند threshold=0.5 =====")
print(f"\nمصفوفة الالتباس (Confusion Matrix):")
print(f"  True Positive:  {true_positive}")
print(f"  True Negative:  {true_negative}")
print(f"  False Positive: {false_positive}")
print(f"  False Negative: {false_negative}")
print(f"\nAccuracy:          {accuracy*100:.2f}%")
print(f"Balanced Accuracy: {balanced_accuracy*100:.2f}%")
print(f"Precision:         {precision*100:.2f}%")
print(f"Recall:            {recall*100:.2f}%")
print(f"Specificity:       {specificity*100:.2f}%")
print(f"False Positive Rate: {fpr*100:.2f}%")
print(f"False Negative Rate: {fnr*100:.2f}%")
print(f"F1-Score:          {f1_score*100:.2f}%")
print(f"F2-Score:          {f2_score*100:.2f}%")

# ===== 6. PR-AUC و ROC-AUC =====
# PR-AUC (Average Precision) أدق من ROC-AUC هنا لأن الفئة الشاذة أقلية (imbalanced data)؛
# ROC-AUC ممكن يعطي انطباع متفائل زيادة لأنه بيحسب FPR بالنسبة لعدد الـ negatives الكبير
roc_auc = roc_auc_score(actual, y_proba)
pr_auc = average_precision_score(actual, y_proba)

print(f"\nROC-AUC: {roc_auc:.4f}")
print(f"PR-AUC:  {pr_auc:.4f}  (المقياس الأهم هنا بسبب عدم توازن الفئات)")

# ===== 7. أهم المتغيرات تأثيراً (Feature Importance) =====
importance = pd.Series(model.feature_importances_, index=features.columns).sort_values(ascending=False)
print("\n===== أهم 5 متغيرات تأثيراً في القرار =====")
print(importance.head(5))

# ===== 8. Threshold Tuning: نقطتا تشغيل =====
# الموديل عند threshold=0.5 بيدي Precision عالية جداً لكن Recall أقل (بيفوّت جزء من الشذوذ الحقيقي).
# هنا بنوري إن الـ threshold قرار تشغيلي: ممكن نخفّضه عشان نمسك شذوذ أكتر (High Recall)
# على حساب زيادة الإنذارات الكاذبة، أو نسيبه زي ما هو (High Precision).
precisions, recalls, thresholds = precision_recall_curve(actual, y_proba)
# precision_recall_curve بيرجع len(thresholds) = len(precisions) - 1، فبنشيل آخر قيمة من precisions/recalls
precisions_t = precisions[:-1]
recalls_t = recalls[:-1]


def metrics_at_threshold(threshold):
    """يحسب كل المقاييس (شاملة FPR, FNR, Balanced Accuracy) عند threshold معيّن."""
    pred_t = (y_proba >= threshold).astype(bool)
    tp = np.sum((actual == True) & (pred_t == True))
    tn = np.sum((actual == False) & (pred_t == False))
    fp = np.sum((actual == False) & (pred_t == True))
    fn = np.sum((actual == True) & (pred_t == False))
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0
    spec = tn / (tn + fp) if (tn + fp) > 0 else 0
    fpr_t = fp / (fp + tn) if (fp + tn) > 0 else 0
    fnr_t = fn / (fn + tp) if (fn + tp) > 0 else 0
    bal_acc = (rec + spec) / 2
    f1 = 2 * (prec * rec) / (prec + rec) if (prec + rec) > 0 else 0
    f2 = fbeta_score(actual, pred_t, beta=2) if (tp + fn) > 0 else 0
    return {
        "threshold": round(float(threshold), 4),
        "confusion_matrix": {
            "true_positive": int(tp), "true_negative": int(tn),
            "false_positive": int(fp), "false_negative": int(fn)
        },
        "precision": round(prec * 100, 2),
        "recall": round(rec * 100, 2),
        "specificity": round(spec * 100, 2),
        "false_positive_rate": round(fpr_t * 100, 2),
        "false_negative_rate": round(fnr_t * 100, 2),
        "balanced_accuracy": round(bal_acc * 100, 2),
        "f1_score": round(f1 * 100, 2),
        "f2_score": round(f2 * 100, 2),
    }


# نقطة High Precision: أعلى threshold بيحافظ على precision قريب من الأقصى مع recall معقول
high_precision_idx = np.argmax(precisions_t)
high_precision_point = metrics_at_threshold(thresholds[high_precision_idx])

# نقطة High Recall: أقل threshold يحقق recall >= 90%، مع أفضل precision ممكنة عند النقطة دي
target_recall = 0.90
candidates = np.where(recalls_t >= target_recall)[0]
if len(candidates) > 0:
    best_candidate_idx = candidates[np.argmax(precisions_t[candidates])]
    high_recall_point = metrics_at_threshold(thresholds[best_candidate_idx])
else:
    best_candidate_idx = np.argmax(recalls_t)
    high_recall_point = metrics_at_threshold(thresholds[best_candidate_idx])

print("\n===== نقطة تشغيل High Precision =====")
print(high_precision_point)
print("\n===== نقطة تشغيل High Recall (target recall >= 90%) =====")
print(high_recall_point)

# ===== 9. حفظ كل النتائج =====
results = {
    "model": "Random Forest Classifier (Supervised)",
    "data_source": "Vaccine Distribution with Temperature Logging (Kaggle)",
    "total_readings": int(len(df)),
    "default_threshold_0.5": {
        "confusion_matrix": {
            "true_positive": int(true_positive),
            "true_negative": int(true_negative),
            "false_positive": int(false_positive),
            "false_negative": int(false_negative)
        },
        "accuracy": round(accuracy * 100, 2),
        "balanced_accuracy": round(balanced_accuracy * 100, 2),
        "precision": round(precision * 100, 2),
        "recall": round(recall * 100, 2),
        "specificity": round(specificity * 100, 2),
        "false_positive_rate": round(fpr * 100, 2),
        "false_negative_rate": round(fnr * 100, 2),
        "f1_score": round(f1_score * 100, 2),
        "f2_score": round(f2_score * 100, 2),
    },
    "roc_auc": round(float(roc_auc), 4),
    "pr_auc": round(float(pr_auc), 4),
    "threshold_tuning": {
        "note": "high_precision و high_recall بيوضحوا إن الـ threshold قرار تشغيلي، مش قيمة ثابتة",
        "high_precision_point": high_precision_point,
        "high_recall_point": high_recall_point,
        "target_recall_used_for_high_recall_point": target_recall,
    },
    "top_features": importance.head(5).to_dict()
}

with open("anomaly_evaluation_supervised.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print("\nتم حفظ النتائج في anomaly_evaluation_supervised.json")