import pandas as pd

# ===== 1. تحميل البيانات الخام =====
df = pd.read_csv("vaccine_temp_logging.csv")
df['date'] = pd.to_datetime(df['date'], format='mixed')
print(f"عدد القراءات قبل التجهيز: {len(df)}")

# ===== 2. اختيار الأعمدة المطلوبة وإعادة تسميتها لتطابق بنية النظام الحالي =====
# room_temp_reading + room_humidity_reading = أقرب تمثيل لبيئة التخزين
# (بدل thermal_shipper_temp_reading التي تمثل تبريد فائق خاص بلقاحات الـ mRNA تحديداً)
clean_df = df[[
    'batch_id',
    'date',
    'room_temp_reading',
    'room_humidity_reading',
    'out_of_bound_temperature_hours',
    'current_hop'
]].copy()

clean_df = clean_df.rename(columns={
    'date': 'timestamp',
    'room_temp_reading': 'temperature_celsius',
    'room_humidity_reading': 'humidity_percent'
})

# ===== 3. تحويل عمود الشذوذ لصيغة Binary (زي النظام الحالي) =====
# is_anomaly = True لو فيه أي عدد ساعات خروج عن النطاق المسموح، حتى لو ساعة واحدة
clean_df['is_anomaly'] = clean_df['out_of_bound_temperature_hours'] > 0
clean_df = clean_df.drop(columns=['out_of_bound_temperature_hours'])

print(f"\nنسبة القراءات الشاذة: {clean_df['is_anomaly'].mean() * 100:.2f}%")

# ===== 4. ترتيب البيانات زمنياً (مهم جداً لأي تحليل Time Series لاحق) =====
clean_df = clean_df.sort_values('timestamp').reset_index(drop=True)

# ===== 5. تنسيق التاريخ كنص عشان يتوافق مع باقي ملفات JSON في النظام =====
clean_df['timestamp'] = clean_df['timestamp'].dt.strftime('%Y-%m-%dT%H:%M:%S')

print("\n===== عينة من البيانات النهائية =====")
print(clean_df.head())

# ===== 6. حفظ النسخة النظيفة =====
clean_df.to_csv("vaccine_sensor_cleaned.csv", index=False)
print(f"\nتم حفظ البيانات المُجهّزة: {len(clean_df)} قراءة → vaccine_sensor_cleaned.csv")