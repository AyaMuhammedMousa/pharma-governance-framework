import pandas as pd
import numpy as np
import json
from prophet import Prophet

# ===== 1. تحميل بيانات المبيعات الحقيقية =====
df = pd.read_csv("archive/salesdaily.csv")

# ===== 2. اختيار فئة N02BE (الأعلى مبيعاً والأكثر استقراراً، زي ما قررنا سابقاً) =====
prophet_df = df[['datum', 'N02BE']].rename(columns={'datum': 'ds', 'N02BE': 'y'})
prophet_df['ds'] = pd.to_datetime(prophet_df['ds'], format='mixed')
prophet_df = prophet_df.sort_values('ds').reset_index(drop=True)

print(f"عدد الأيام الكلي: {len(prophet_df)}")
print(f"أول تاريخ: {prophet_df['ds'].min()}")
print(f"آخر تاريخ: {prophet_df['ds'].max()}")

TEST_DAYS = 30
SEASONAL_PERIOD = 7  # نمط أسبوعي، شائع في بيانات المبيعات اليومية


# ===================================================================
# دوال المقاييس (تُستخدم في التقسيم الأساسي وفي كل نافذة Rolling-origin)
# ===================================================================

def calculate_core_metrics(actual, predicted):
    """MAE, RMSE, MAPE, SMAPE, WAPE, Bias, Bias% — بدون MASE (محتاجة scale منفصل)."""
    actual = np.array(actual, dtype=float)
    predicted = np.array(predicted, dtype=float)

    mae = np.mean(np.abs(actual - predicted))
    rmse = np.sqrt(np.mean((actual - predicted) ** 2))
    mape = np.mean(np.abs((actual - predicted) / actual)) * 100

    denominator = (np.abs(actual) + np.abs(predicted)) / 2
    smape_terms = np.where(denominator == 0, 0, np.abs(actual - predicted) / denominator)
    smape = np.mean(smape_terms) * 100

    # WAPE: بيجمع كل الأخطاء وكل القيم الفعلية الأول، وبعدين يقسم — أكتر استقراراً من MAPE
    wape = np.sum(np.abs(actual - predicted)) / np.sum(np.abs(actual)) * 100

    # Bias: موجب = الموديل بيبالغ في التوقع (Overforecasting)، سالب = بيقلل (Underforecasting)
    bias = np.mean(predicted - actual)
    bias_pct = (np.mean(predicted - actual) / np.mean(actual)) * 100

    return {
        "MAE": mae, "RMSE": rmse, "MAPE": mape, "SMAPE": smape,
        "WAPE": wape, "Bias": bias, "Bias_pct": bias_pct
    }


def naive_in_sample_scale(train_series):
    """
    Scale الخاص بـ MASE: متوسط خطأ توقع Naive بسيط (يوم = يوم قبله) داخل بيانات التدريب نفسها.
    مرجع: Hyndman & Koehler (2006) — نفس المرجع المستخدم في قائمة References.
    """
    train_series = np.array(train_series, dtype=float)
    return np.mean(np.abs(np.diff(train_series)))


def naive_forecast(train_series, horizon):
    """Naive Baseline: توقع كل أيام الأفق = آخر قيمة معروفة في التدريب (ثابتة)."""
    last_value = train_series[-1]
    return np.full(horizon, last_value)


def seasonal_naive_forecast(train_series, horizon, period=SEASONAL_PERIOD):
    """Seasonal Naive Baseline: بيكرر آخر دورة أسبوعية كاملة معروفة في التدريب."""
    last_cycle = train_series[-period:]
    n_repeats = int(np.ceil(horizon / period))
    return np.tile(last_cycle, n_repeats)[:horizon]


def evaluate_all_metrics(actual, predicted, train_series_for_scale):
    """يحسب كل المقاييس شاملة MASE لموديل واحد."""
    core = calculate_core_metrics(actual, predicted)
    scale = naive_in_sample_scale(train_series_for_scale)
    core["MASE"] = core["MAE"] / scale if scale > 0 else np.nan
    return core


def print_metrics(name, m):
    print(f"\n--- {name} ---")
    print(f"MAE:     {m['MAE']:.2f}")
    print(f"RMSE:    {m['RMSE']:.2f}")
    print(f"MAPE:    {m['MAPE']:.2f}%")
    print(f"SMAPE:   {m['SMAPE']:.2f}%")
    print(f"WAPE:    {m['WAPE']:.2f}%")
    print(f"MASE:    {m['MASE']:.3f}")
    print(f"Bias:    {m['Bias']:+.2f}  ({m['Bias_pct']:+.2f}%)")


# ===================================================================
# القسم الأول: التقسيم الأساسي (آخر 30 يوم اختبار) — Naive, Seasonal Naive, Prophet
# ===================================================================

train_df = prophet_df.iloc[:-TEST_DAYS].copy()
test_df = prophet_df.iloc[-TEST_DAYS:].copy()

print(f"\nعدد أيام التدريب: {len(train_df)}")
print(f"عدد أيام الاختبار: {len(test_df)}")

actual_values = test_df['y'].values
train_values = train_df['y'].values

# --- Naive ---
naive_pred = naive_forecast(train_values, TEST_DAYS)
naive_metrics = evaluate_all_metrics(actual_values, naive_pred, train_values)

# --- Seasonal Naive ---
seasonal_pred = seasonal_naive_forecast(train_values, TEST_DAYS)
seasonal_metrics = evaluate_all_metrics(actual_values, seasonal_pred, train_values)

# --- Prophet ---
model = Prophet(
    yearly_seasonality=True,
    weekly_seasonality=True,
    daily_seasonality=False
)
model.fit(train_df)
future = model.make_future_dataframe(periods=TEST_DAYS)
forecast = model.predict(future)
prophet_pred = forecast.tail(TEST_DAYS)['yhat'].values
prophet_metrics = evaluate_all_metrics(actual_values, prophet_pred, train_values)

print("\n===== مقارنة Prophet مع الـ Baselines (تقسيم أساسي: آخر 30 يوم) =====")
print_metrics("Naive Baseline", naive_metrics)
print_metrics("Seasonal Naive Baseline (weekly)", seasonal_metrics)
print_metrics("Prophet", prophet_metrics)


# ===================================================================
# القسم الثاني: Rolling-origin (Walk-forward) Validation — 4 نوافذ متوسّعة
# ===================================================================

N_WINDOWS = 4
full_series = prophet_df['y'].values
n_total = len(prophet_df)

# offsets بترتيب من الأقدم للأحدث: أول نافذة عندها أقل بيانات تدريب، آخر نافذة = نفس التقسيم الأساسي
offsets = [TEST_DAYS * k for k in range(N_WINDOWS, 0, -1)]

rolling_results = []
print(f"\n===== Rolling-origin Validation ({N_WINDOWS} نوافذ، أفق كل نافذة = {TEST_DAYS} يوم) =====")

for window_idx, offset in enumerate(offsets, start=1):
    train_end = n_total - offset
    test_start = train_end
    test_end = train_end + TEST_DAYS

    window_train_df = prophet_df.iloc[:train_end].copy()
    window_test_df = prophet_df.iloc[test_start:test_end].copy()

    window_train_values = window_train_df['y'].values
    window_actual = window_test_df['y'].values

    window_model = Prophet(
        yearly_seasonality=True,
        weekly_seasonality=True,
        daily_seasonality=False
    )
    window_model.fit(window_train_df)
    window_future = window_model.make_future_dataframe(periods=TEST_DAYS)
    window_forecast = window_model.predict(window_future)
    window_pred = window_forecast.tail(TEST_DAYS)['yhat'].values

    window_metrics = evaluate_all_metrics(window_actual, window_pred, window_train_values)
    window_metrics["train_days"] = int(len(window_train_df))
    window_metrics["test_start_date"] = str(window_test_df['ds'].min().date())
    window_metrics["test_end_date"] = str(window_test_df['ds'].max().date())
    rolling_results.append(window_metrics)

    print(f"\nنافذة {window_idx}: تدريب حتى {window_metrics['test_start_date']} "
          f"({window_metrics['train_days']} يوم) → اختبار {window_metrics['test_start_date']} "
          f"إلى {window_metrics['test_end_date']}")
    print(f"  MAE={window_metrics['MAE']:.2f}  RMSE={window_metrics['RMSE']:.2f}  "
          f"SMAPE={window_metrics['SMAPE']:.2f}%  WAPE={window_metrics['WAPE']:.2f}%  "
          f"MASE={window_metrics['MASE']:.3f}  Bias={window_metrics['Bias']:+.2f}")

# المتوسط عبر النوافذ الأربعة
rolling_avg = {
    key: float(np.mean([w[key] for w in rolling_results]))
    for key in ["MAE", "RMSE", "MAPE", "SMAPE", "WAPE", "MASE", "Bias", "Bias_pct"]
}

print("\n===== متوسط الأداء عبر كل نوافذ Rolling-origin =====")
print_metrics("Prophet (متوسط 4 نوافذ)", rolling_avg)


# ===================================================================
# حفظ كل النتائج
# ===================================================================

def clean(m):
    """يحوّل كل القيم لـ float عادي عشان تتحفظ في JSON بدون مشاكل numpy types."""
    return {k: (round(float(v), 3) if isinstance(v, (int, float, np.floating)) else v)
            for k, v in m.items()}


results = {
    "data_source": "Pharma Sales Data (Kaggle) - N02BE category",
    "base_split": {
        "train_days": len(train_df),
        "test_days": TEST_DAYS,
        "naive_baseline": clean(naive_metrics),
        "seasonal_naive_baseline": clean(seasonal_metrics),
        "prophet": clean(prophet_metrics),
        "note": "MAPE معتمد بس كملاحظة تكميلية بسبب عدم استقراره مع أيام الطلب المنخفض جداً؛ "
                "SMAPE وWAPE وMASE هي المقاييس الأساسية للمقارنة"
    },
    "rolling_origin_validation": {
        "n_windows": N_WINDOWS,
        "horizon_per_window": TEST_DAYS,
        "windows": [clean(w) for w in rolling_results],
        "average_across_windows": clean(rolling_avg)
    }
}

with open("forecast_evaluation_real_data.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print("\nتم حفظ كل النتائج في forecast_evaluation_real_data.json")