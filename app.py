import json, os, sqlite3
from datetime import datetime
from contextlib import contextmanager
from functools import wraps
from pathlib import Path
from uuid import uuid4

import requests
from flask import Flask, flash, jsonify, redirect, render_template, request, send_file, send_from_directory, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / 'fieldwise.db'
UPLOAD_DIR = ROOT / 'uploads'
MODEL_PATH = ROOT / 'models' / 'crop_model.joblib'
app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'change-this-development-secret-before-deploying')
app.config.update(MAX_CONTENT_LENGTH=8 * 1024 * 1024, UPLOAD_FOLDER=str(UPLOAD_DIR))
FEATURES = ['N', 'P', 'K', 'temperature', 'humidity', 'ph', 'rainfall']
NUTRIENT_THRESHOLDS = {'N': (40, 120), 'P': (20, 100), 'K': (20, 120)}
_disease_model = None
_disease_labels = None

DISEASE_GUIDANCE = {
 'healthy': 'Keep monitoring the crop, water at the root, and maintain good airflow.',
 'bacterial': 'Remove affected leaves, avoid overhead watering, sanitize tools, and seek local extension advice before treatment.',
 'fungal': 'Improve airflow, avoid wetting leaves, remove badly affected material, and ask a local agronomist about suitable controls.',
 'virus': 'Remove symptomatic plants where advised, control insect vectors, and clean tools between plants.',
}


@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, created_at TEXT NOT NULL, title TEXT NOT NULL, data TEXT NOT NULL, FOREIGN KEY(user_id) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS costs(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, date TEXT NOT NULL, category TEXT NOT NULL, amount REAL NOT NULL, note TEXT, FOREIGN KEY(user_id) REFERENCES users(id));
        ''')


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get('user_id'):
            flash('Please sign in to open your farm dashboard.', 'info')
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapped


def current_user():
    if not session.get('user_id'):
        return None
    with db() as con:
        row = con.execute('SELECT id,name,email FROM users WHERE id=?', (session['user_id'],)).fetchone()
    return dict(row) if row else None


def valid_number(form, key, label, low, high):
    try:
        value = float(form.get(key, ''))
    except (TypeError, ValueError):
        raise ValueError(f'{label} must be a number.')
    if not low <= value <= high:
        raise ValueError(f'{label} must be between {low:g} and {high:g}.')
    return value


def soil_analysis(values):
    deficits=[]
    for nutrient, (low, high) in NUTRIENT_THRESHOLDS.items():
        v=values[nutrient]
        if v < low: deficits.append({'nutrient': nutrient, 'value': v, 'status': 'low', 'advice': f'{nutrient} is below the general screening range ({low}–{high} mg/kg). Consider a local soil test and crop-specific advice.'})
        elif v > high: deficits.append({'nutrient': nutrient, 'value': v, 'status': 'high', 'advice': f'{nutrient} is above the general screening range ({low}–{high} mg/kg). Avoid adding more without local soil-test guidance.'})
        else: deficits.append({'nutrient': nutrient, 'value': v, 'status': 'balanced', 'advice': f'{nutrient} is within the general screening range.'})
    ph=values['ph']
    ph_status='acidic' if ph < 5.5 else 'alkaline' if ph > 7.5 else 'near-neutral'
    score=sum(x['status']=='balanced' for x in deficits) + int(5.5 <= ph <= 7.5)
    return {'nutrients': deficits, 'ph': ph, 'ph_status': ph_status, 'score': round(score/4*100), 'summary': 'These broad screening bands are not a fertilizer prescription. Confirm with a locally calibrated soil test.'}


def load_crop_model():
    if not MODEL_PATH.exists():
        return None
    try:
        import joblib
        return joblib.load(MODEL_PATH)
    except Exception:
        return None



def load_disease_model(model_file, labels_file):
    global _disease_model, _disease_labels
    if not model_file.exists() or not labels_file.exists():
        return None, None
    if _disease_model is None:
        import tensorflow as tf
        _disease_model = tf.keras.models.load_model(model_file, compile=False)
        _disease_labels = json.loads(labels_file.read_text())
    return _disease_model, _disease_labels

def save_report(user_id, title, data):
    with db() as con:
        con.execute('INSERT INTO reports(user_id,created_at,title,data) VALUES(?,?,?,?)', (user_id, datetime.now().isoformat(timespec='minutes'), title, json.dumps(data)))
        return con.execute('SELECT last_insert_rowid()').fetchone()[0]

@app.context_processor
def inject_user():
    return {'user': current_user(), 'language': session.get('language','en'), 'today': datetime.now().strftime('%Y-%m-%d'), 'config': {'crop_ready': MODEL_PATH.exists(), 'openai_ready': bool(os.getenv('OPENAI_API_KEY'))}}

@app.get('/')
def home():
    return render_template('dashboard.html', landing=True, metrics=None, reports=[], costs=[], report_data=None)

@app.get('/set-language/<code>')
def set_language(code):
    if code in ('en','ta','hi'):
        session['language']=code
    return redirect(request.referrer or url_for('home'))

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method=='POST':
        name=request.form.get('name','').strip(); email=request.form.get('email','').strip().lower(); password=request.form.get('password','')
        if len(name)<2 or '@' not in email or len(password)<8:
            flash('Enter your name, a valid email, and a password of at least 8 characters.', 'error')
        else:
            try:
                with db() as con:
                    cur=con.execute('INSERT INTO users(name,email,password,created_at) VALUES(?,?,?,?)', (name,email,generate_password_hash(password),datetime.now().isoformat(timespec='minutes')))
                    session['user_id']=cur.lastrowid
                return redirect(url_for('dashboard'))
            except sqlite3.IntegrityError:
                flash('An account with this email already exists.', 'error')
    return render_template('auth.html', mode='register')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method=='POST':
        with db() as con: row=con.execute('SELECT * FROM users WHERE email=?',(request.form.get('email','').strip().lower(),)).fetchone()
        if row and check_password_hash(row['password'],request.form.get('password','')):
            session.clear(); session['user_id']=row['id']; return redirect(url_for('dashboard'))
        flash('Email or password did not match.', 'error')
    return render_template('auth.html', mode='login')

@app.post('/logout')
def logout():
    session.clear(); return redirect(url_for('home'))

@app.get('/dashboard')
@login_required
def dashboard():
    with db() as con:
        reports=[dict(x) for x in con.execute('SELECT id,created_at,title,data FROM reports WHERE user_id=? ORDER BY id DESC LIMIT 8',(session['user_id'],))]
        costs=[dict(x) for x in con.execute('SELECT * FROM costs WHERE user_id=? ORDER BY date DESC,id DESC LIMIT 20',(session['user_id'],))]
        total=con.execute('SELECT COALESCE(SUM(amount),0) FROM costs WHERE user_id=?',(session['user_id'],)).fetchone()[0]
    for r in reports: r['summary']=json.loads(r['data'])
    months={}
    for c in costs: months[c['category']]=months.get(c['category'],0)+c['amount']
    return render_template('dashboard.html',landing=False,reports=reports,costs=costs,metrics={'report_count':len(reports),'total_cost':total,'cost_labels':list(months),'cost_values':list(months.values())},report_data=None)

@app.route('/soil', methods=['GET','POST'])
@login_required
def soil():
    analysis=None; values=None
    if request.method=='POST':
        try:
            values={'N':valid_number(request.form,'N','Nitrogen',0,2000),'P':valid_number(request.form,'P','Phosphorus',0,2000),'K':valid_number(request.form,'K','Potassium',0,2000),'ph':valid_number(request.form,'ph','pH',0,14)}
            analysis=soil_analysis(values)
            rid=save_report(session['user_id'],'Soil health analysis',{'kind':'soil','values':values,'analysis':analysis})
            flash(f'Soil analysis saved as report #{rid}.','success')
        except ValueError as e: flash(str(e),'error')
    return render_template('soil.html',analysis=analysis,values=values or {})

@app.route('/crops', methods=['GET','POST'])
@login_required
def crops():
    recommendations=None; explanation=None; accuracy=None; explanation_type='SHAP contributions'
    if request.method=='POST':
        try:
            values={k:valid_number(request.form,k,k,low,high) for k,low,high in [('N',0,140),('P',5,145),('K',5,205),('temperature',8,44),('humidity',14,100),('ph',3.5,10),('rainfall',20,300)]}
            model=load_crop_model()
            if not model: raise ValueError('Crop model is not trained yet. Run: python train_crop_model.py')
            import pandas as pd
            row=pd.DataFrame([[values[k] for k in FEATURES]],columns=FEATURES)
            probs=model.predict_proba(row)[0]; indices=probs.argsort()[::-1][:3]
            recommendations=[{'crop':str(model.classes_[i]).title(),'confidence':round(float(probs[i])*100,1)} for i in indices]
            try:
                import shap
                raw=shap.TreeExplainer(model).shap_values(row)
                class_index=int(indices[0])
                if isinstance(raw, list): contribution=raw[class_index][0]
                else:
                    import numpy as np
                    arr=np.asarray(raw)
                    contribution=arr[0,:,class_index] if arr.ndim==3 else arr[0]
                explanation=sorted(zip(FEATURES,contribution),key=lambda x:abs(float(x[1])),reverse=True)[:4]
            except Exception:
                explanation_type='Model feature importance'
                explanation=sorted(zip(FEATURES,model.feature_importances_),key=lambda x:x[1],reverse=True)[:4]
            accuracy=json.loads((ROOT/'models'/'crop_metrics.json').read_text()).get('test_accuracy')
            save_report(session['user_id'],'Crop recommendations',{'kind':'crop','values':values,'recommendations':recommendations,'accuracy':accuracy})
        except ValueError as e: flash(str(e),'error')
    return render_template('crops.html',recommendations=recommendations,explanation=explanation,explanation_type=explanation_type,accuracy=accuracy)

@app.route('/weather', methods=['GET','POST'])
@login_required
def weather():
    forecast=None
    if request.method=='POST':
        place=request.form.get('place','').strip()
        try:
            geo=requests.get('https://geocoding-api.open-meteo.com/v1/search',params={'name':place,'count':1,'language':'en','format':'json'},timeout=12).json()
            if not geo.get('results'): raise ValueError('Location not found. Try a nearby town or city name.')
            loc=geo['results'][0]
            data=requests.get('https://api.open-meteo.com/v1/forecast',params={'latitude':loc['latitude'],'longitude':loc['longitude'],'daily':'temperature_2m_max,temperature_2m_min,relative_humidity_2m_mean,precipitation_sum,precipitation_probability_max','timezone':'auto','forecast_days':5},timeout=12).json().get('daily',{})
            forecast={'place':f"{loc['name']}, {loc.get('country','')}",'days':[]}
            for i,date in enumerate(data.get('time',[])):
                rain=data['precipitation_sum'][i]; prob=data['precipitation_probability_max'][i]; temp=data['temperature_2m_max'][i]; humid=data['relative_humidity_2m_mean'][i]
                tips=[]
                if prob>=60 or rain>=8: tips.append('Rain likely: postpone spraying and check field drainage.')
                if temp>=35: tips.append('Hot day: avoid midday field work and check crop water needs.')
                if humid>=80: tips.append('High humidity: inspect crops for fungal disease and improve airflow.')
                if not tips: tips.append('Conditions look moderate; continue routine scouting and irrigation checks.')
                forecast['days'].append({'date':date,'max':temp,'min':data['temperature_2m_min'][i],'humidity':humid,'rain':rain,'prob':prob,'tips':tips})
            save_report(session['user_id'],'5-day weather outlook',{'kind':'weather','forecast':forecast})
        except (requests.RequestException,KeyError,ValueError) as e:
            flash(str(e) if isinstance(e,ValueError) else 'Could not reach the weather service. Check your connection and try again.','error')
    return render_template('weather.html',forecast=forecast)

@app.get('/leaf-image/<path:filename>')
@login_required
def leaf_image(filename):
    return send_from_directory(UPLOAD_DIR, filename)

@app.route('/disease', methods=['GET','POST'])
@login_required
def disease():
    prediction=None
    if request.method=='POST':
        f=request.files.get('leaf')
        if not f or not f.filename: flash('Choose a leaf image first.','error')
        elif Path(f.filename).suffix.lower() not in {'.jpg','.jpeg','.png','.webp'}: flash('Upload a JPG, PNG, or WebP leaf image.','error')
        else:
            try:
                from PIL import Image
                im=Image.open(f.stream).convert('RGB'); im.thumbnail((1200,1200)); safe=Path(secure_filename(f.filename) or 'leaf').stem or 'leaf'; safe=f'{datetime.now().strftime("%Y%m%d%H%M%S")}_{uuid4().hex[:8]}_{safe}.jpg'; path=UPLOAD_DIR/safe; UPLOAD_DIR.mkdir(parents=True,exist_ok=True); im.save(path,'JPEG',quality=88)
                model_file=ROOT/'models'/'plant_disease.keras'; labels_file=ROOT/'models'/'plant_disease_labels.json'
                model,labels=load_disease_model(model_file,labels_file)
                if model is None:
                    prediction={'image':url_for('leaf_image',filename=safe),'available':False,'message':'Leaf photo saved. Disease model is not installed yet. Follow the PlantVillage training steps in README to create the MobileNetV2 model.'}
                else:
                    import numpy as np
                    import tensorflow as tf
                    input_size=(int(model.input_shape[2]),int(model.input_shape[1]))
                    arr=np.asarray(im.resize(input_size),dtype='float32')[None,...]
                    arr=tf.keras.applications.mobilenet_v2.preprocess_input(arr)
                    prob=model.predict(arr,verbose=0)[0]; idx=int(np.argmax(prob)); label=labels[idx]; key='healthy' if 'healthy' in label.lower() else 'bacterial' if 'bacterial' in label.lower() else 'virus' if 'virus' in label.lower() or 'mosaic' in label.lower() else 'fungal'; prediction={'image':url_for('leaf_image',filename=safe),'available':True,'label':label.replace('___',' — ').replace('_',' '),'confidence':round(float(prob[idx])*100,1),'guidance':DISEASE_GUIDANCE[key]}
                    save_report(session['user_id'],'Leaf disease screening',{'kind':'disease','prediction':prediction})
            except Exception as e:
                app.logger.exception('Leaf image processing failed')
                flash('Could not process that image. Try a clear JPG or PNG leaf photo.','error')
    return render_template('disease.html',prediction=prediction)

@app.route('/chat', methods=['GET','POST'])
@login_required
def chat():
    answer=None
    if request.method=='POST':
        question=request.form.get('question','').strip(); lang=request.form.get('language',session.get('language','en'))
        if not question: flash('Type a farming question first.','error')
        else:
            key=os.getenv('OPENAI_API_KEY')
            if key:
                try:
                    from openai import OpenAI
                    client=OpenAI(api_key=key); response=client.responses.create(model=os.getenv('OPENAI_MODEL','gpt-4.1-mini'),input=f"You are a careful farming assistant. Answer in {'Tamil' if lang=='ta' else 'Hindi' if lang=='hi' else 'English'}. Give practical, concise, region-aware guidance; do not invent pesticide dosage. Encourage local extension advice when needed. Question: {question}")
                    answer=response.output_text
                except Exception:
                    app.logger.exception('OpenAI response failed'); flash('AI service is unavailable right now. Check OPENAI_API_KEY and try again.','error')
            else:
                answer={'en':'I can help with soil, crop choice, weather, and plant health. Add an OPENAI_API_KEY to enable tailored AI answers. For now, use the Soil, Crops, Weather, and Leaf tools for structured guidance.','ta':'மண், பயிர் தேர்வு, வானிலை, தாவர ஆரோக்கியம் குறித்து உதவ முடியும். தனிப்பயன் AI பதில்களுக்கு OPENAI_API_KEY அமைக்கவும். இப்போது மண், பயிர், வானிலை, இலை கருவிகளைப் பயன்படுத்துங்கள்.','hi':'मैं मिट्टी, फसल चयन, मौसम और पौधों के स्वास्थ्य में मदद कर सकता हूँ। व्यक्तिगत AI जवाबों के लिए OPENAI_API_KEY सेट करें। अभी मिट्टी, फसल, मौसम और पत्ती टूल देखें.'}.get(lang,'')
            if answer: session['last_question']=question; session['last_answer']=answer
    return render_template('chat.html',answer=answer or session.pop('last_answer',None),question=session.pop('last_question',''))

@app.post('/costs')
@login_required
def add_cost():
    try:
        date=request.form.get('date') or datetime.now().strftime('%Y-%m-%d'); category=request.form.get('category','').strip(); amount=float(request.form.get('amount','')); note=request.form.get('note','').strip()
        if not category or len(category)>50 or not 0<amount<=100000000: raise ValueError
        with db() as con: con.execute('INSERT INTO costs(user_id,date,category,amount,note) VALUES(?,?,?,?,?)',(session['user_id'],date,category,amount,note))
        flash('Farm cost saved.','success')
    except (ValueError,TypeError): flash('Enter a category and a valid positive cost amount.','error')
    return redirect(url_for('dashboard'))

@app.get('/reports/<int:report_id>/pdf')
@login_required
def report_pdf(report_id):
    with db() as con: row=con.execute('SELECT * FROM reports WHERE id=? AND user_id=?',(report_id,session['user_id'])).fetchone()
    if not row: flash('Report not found.','error'); return redirect(url_for('dashboard'))
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    from io import BytesIO
    payload=json.loads(row['data']); buf=BytesIO(); pdf=canvas.Canvas(buf,pagesize=letter); y=750
    pdf.setFont('Helvetica-Bold',18); pdf.drawString(52,y,'Fieldwise farm report'); y-=32
    pdf.setFont('Helvetica',11); pdf.drawString(52,y,row['title']); y-=18; pdf.drawString(52,y,row['created_at']); y-=30
    def line(s):
        nonlocal y
        for part in [s[i:i+90] for i in range(0,len(s),90)]:
            if y<60: pdf.showPage(); y=750; pdf.setFont('Helvetica',10)
            pdf.drawString(52,y,part); y-=16
    for k,v in payload.items():
        line(f'{k.replace("_"," ").title()}: {json.dumps(v,ensure_ascii=False)}')
    pdf.setFont('Helvetica-Oblique',9); line('For guidance only. Confirm decisions with a locally calibrated soil test or agricultural extension service.')
    pdf.save(); buf.seek(0); return send_file(buf,as_attachment=True,download_name=f'fieldwise-report-{report_id}.pdf',mimetype='application/pdf')

@app.get('/api/chart-data')
@login_required
def chart_data():
    with db() as con: rows=con.execute('SELECT date,category,amount FROM costs WHERE user_id=? ORDER BY date',(session['user_id'],)).fetchall()
    return jsonify([dict(r) for r in rows])

init_db()

if __name__ == '__main__':
    app.run(debug=os.getenv('FLASK_DEBUG')=='1')
