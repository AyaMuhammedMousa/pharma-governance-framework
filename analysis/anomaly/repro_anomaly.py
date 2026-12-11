import sys, pandas as pd, numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score, average_precision_score, confusion_matrix
df = pd.read_csv(sys.argv[1]); df['timestamp']=pd.to_datetime(df['timestamp'])
df=df.sort_values(['batch_id','timestamp']).reset_index(drop=True)
g=df.groupby('batch_id')
df['temp_rolling_mean_3']=g['temperature_celsius'].transform(lambda x:x.rolling(3,min_periods=1).mean())
df['temp_change_rate']=g['temperature_celsius'].transform(lambda x:x.diff().fillna(0))
df['humidity_rolling_mean_3']=g['humidity_percent'].transform(lambda x:x.rolling(3,min_periods=1).mean())
X=pd.concat([df[['temperature_celsius','humidity_percent','temp_rolling_mean_3','temp_change_rate','humidity_rolling_mean_3']],pd.get_dummies(df['current_hop'],prefix='hop')],axis=1)
y=df['is_anomaly']
Xtr,Xte,ytr,yte=train_test_split(X,y,test_size=0.3,random_state=42,stratify=y)
m=RandomForestClassifier(n_estimators=200,max_depth=10,class_weight='balanced',random_state=42).fit(Xtr,ytr)
p=m.predict_proba(Xte)[:,1]
print(confusion_matrix(yte,p>=0.5).ravel(), round(roc_auc_score(yte,p),4), round(average_precision_score(yte,p),4))
pd.DataFrame({'y':yte.values.astype(int),'p':p}).to_csv(sys.argv[2],index=False)
pd.Series(m.feature_importances_,index=X.columns).sort_values(ascending=False).to_csv(sys.argv[3])
