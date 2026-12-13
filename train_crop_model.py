"""Train and evaluate the crop Random Forest on the included labelled dataset."""
import json
from pathlib import Path
import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'crop_recommendation.csv'
OUT=ROOT/'models'
OUT.mkdir(exist_ok=True)
df=pd.read_csv(DATA).dropna()
features=['N','P','K','temperature','humidity','ph','rainfall']
train_x,test_x,train_y,test_y=train_test_split(df[features],df['label'].str.lower(),test_size=.2,random_state=42,stratify=df['label'])
model=RandomForestClassifier(n_estimators=300,min_samples_leaf=1,class_weight='balanced',random_state=42,n_jobs=-1)
model.fit(train_x,train_y)
pred=model.predict(test_x)
metrics={'dataset_rows':int(len(df)),'missing_rows_removed':int(pd.read_csv(DATA).isna().any(axis=1).sum()),'crop_classes':int(df['label'].nunique()),'test_rows':int(len(test_y)),'test_accuracy':round(float(accuracy_score(test_y,pred)),4),'classification_report':classification_report(test_y,pred,output_dict=True,zero_division=0)}
joblib.dump(model,OUT/'crop_model.joblib')
(OUT/'crop_metrics.json').write_text(json.dumps(metrics,indent=2))
print(json.dumps({k:v for k,v in metrics.items() if k!='classification_report'},indent=2))
