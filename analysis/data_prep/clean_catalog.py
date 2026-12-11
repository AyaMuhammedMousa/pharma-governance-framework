import pandas as pd
import numpy as np
import random

random.seed(42)  # عشان النتيجة تتكرر بنفس الشكل كل مرة نشغل السكريبت

# ===== 1. تحميل البيانات الخام =====
df = pd.read_csv("indian_pharmaceutical_products_clean.csv")
print(f"عدد المنتجات قبل التنظيف: {len(df)}")

# ===== 2. استبعاد الفئة "other" =====
df = df[df['therapeutic_class'] != 'other'].copy()
print(f"بعد استبعاد فئة 'other': {len(df)}")

# ===== 3. استبعاد الأسعار الشاذة باستخدام IQR (أسلوب إحصائي معياري) =====
Q1 = df['price_inr'].quantile(0.25)
Q3 = df['price_inr'].quantile(0.75)
IQR = Q3 - Q1
upper_bound = Q3 + 1.5 * IQR

before = len(df)
df = df[df['price_inr'] <= upper_bound].copy()
print(f"بعد استبعاد الأسعار الشاذة (حد أعلى: {upper_bound:.2f} روبية): {len(df)}")
print(f"عدد المنتجات المستبعدة: {before - len(df)} ({(before - len(df)) / before * 100:.2f}%)")

# ===== 4. معالجة القيم الناقصة البسيطة =====
df['pack_size'] = df['pack_size'].fillna(1)
df['pack_unit'] = df['pack_unit'].fillna("غير محدد")
df['primary_strength'] = df['primary_strength'].fillna("غير محدد")

# ===== 5. توليد تقييم مُشتق (Derived Rating) من معايير حقيقية موجودة =====
# المعادلة: تقييم أساسي 3.0، يتأثر بـ:
#   - استمرارية الإنتاج (مصداقية السوق)
#   - وضوح التركيبة (مكوّن فعال واحد بيبقى أوضح للمستخدم)
#   - السعر النسبي داخل نفس الفئة العلاجية (مفهوم Price-Quality Perception الاقتصادي)
#   - تباين طبيعي صغير (±0.2) يحاكي التفاوت الواقعي بين المنتجات المتشابهة
def calculate_derived_rating(row, price_percentile):
    rating = 3.0

    if not row['is_discontinued']:
        rating += 0.8

    if row['num_active_ingredients'] == 1:
        rating += 0.3
    else:
        rating += 0.1

    # كل ما السعر النسبي داخل الفئة أعلى، كل ما التقييم يزيد بنسبة بسيطة
    rating += price_percentile * 0.7

    # تباين طبيعي صغير
    rating += random.uniform(-0.2, 0.2)

    return round(min(max(rating, 1.0), 5.0), 1)

# حساب الترتيب النسبي للسعر داخل كل فئة علاجية (0 = الأرخص، 1 = الأغلى في نفس الفئة)
df['price_percentile'] = df.groupby('therapeutic_class')['price_inr'].rank(pct=True)

df['derived_rating'] = df.apply(
    lambda row: calculate_derived_rating(row, row['price_percentile']),
    axis=1
)

df = df.drop(columns=['price_percentile'])  # عمود مساعد بس، مش محتاجينه في النتيجة النهائية

print("\n===== توزيع التقييم المُشتق الجديد =====")
print(df['derived_rating'].describe())

# ===== 6. حفظ النسخة الكاملة المنظّفة (للتحليل والتدريب) =====
df.to_csv("catalog_cleaned_full.csv", index=False)
print(f"\nتم حفظ النسخة الكاملة المنظّفة: {len(df)} منتج → catalog_cleaned_full.csv")

# ===== 7. توليد عينة ممثلة للداشبورد (موزّعة بالتساوي على الفئات) =====
sample = pd.concat([
    group.sample(min(len(group), 15), random_state=42)
    for _, group in df.groupby('therapeutic_class')
])
sample = sample.sample(frac=1, random_state=42).reset_index(drop=True)  # خلط الترتيب

sample_for_dashboard = sample[['product_id', 'brand_name', 'manufacturer', 'price_inr', 'therapeutic_class', 'derived_rating']].head(100)
sample_for_dashboard.to_csv("catalog_dashboard_sample.csv", index=False)
print(f"تم حفظ عينة الداشبورد: {len(sample_for_dashboard)} منتج → catalog_dashboard_sample.csv")