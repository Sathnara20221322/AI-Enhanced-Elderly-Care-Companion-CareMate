import os
import io
import re
import json
import atexit
import signal
import sys
import requests
import pandas as pd
from datetime import datetime, date
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

from sync import restore_csvs_from_db, backup_csvs_to_db
restore_csvs_from_db()

app = Flask(__name__)
CORS(app)

OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
CARA_API_URL   = os.getenv('CARA_API_URL', 'http://localhost:8000')

DATA_DIR     = os.path.join(os.path.dirname(__file__), 'data')
HEALTH_CSV   = os.path.join(DATA_DIR, 'health_monitoring.csv')
SAFETY_CSV   = os.path.join(DATA_DIR, 'safety_monitoring.csv')
REMINDER_CSV = os.path.join(DATA_DIR, 'daily_reminder.csv')

openai_client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

TODAY = lambda: date.today().strftime('%Y-%m-%d')


_backed_up = False   

def _do_backup():
    global _backed_up
    if _backed_up:
        return
    _backed_up = True
    print('\n[server] Shutting down — backing up data to database...')
    backup_csvs_to_db()

def _signal_handler(signum, frame):
    _do_backup()
    sys.exit(0)

atexit.register(_do_backup)
signal.signal(signal.SIGINT,  _signal_handler)
signal.signal(signal.SIGTERM, _signal_handler)

# CSV HELPERS

def _clean(df):
    return df.loc[:, ~df.columns.str.contains('Unnamed')]

def read_health():
    return _clean(pd.read_csv(HEALTH_CSV))

def read_safety():
    return _clean(pd.read_csv(SAFETY_CSV))

def read_reminder():
    df = _clean(pd.read_csv(REMINDER_CSV, dtype=str).fillna(''))
    for col in ['Frequency', 'Last_Alerted_Date', 'Last_Acknowledged_Date']:
        if col not in df.columns:
            df[col] = ''
        else:
            df[col] = df[col].astype(str).replace({'nan': '', 'NaN': ''})
    return df

def save_health(df):   df.to_csv(HEALTH_CSV,   index=False)
def save_safety(df):   df.to_csv(SAFETY_CSV,   index=False)
def save_reminder(df): df.to_csv(REMINDER_CSV, index=False)

def next_patient_id():
    ids, nums = set(), []
    for df in [read_health(), read_safety(), read_reminder()]:
        col = 'Device-ID/User-ID'
        if col in df.columns:
            ids.update(df[col].dropna().tolist())
    for pid in ids:
        m = re.match(r'D(\d+)', str(pid))
        if m:
            nums.append(int(m.group(1)))
    return f'D{max(nums) + 1}' if nums else 'D11000'

def now_str():
    n = datetime.now()
    return f'{n.month}/{n.day}/{n.year} {n.hour}:{n.minute:02d}'

def yes_no(val): return 'Yes' if val else 'No'

def calc_thresholds(hr, systolic, diastolic, glucose, spo2):
    hr_alert  = not (60  <= int(hr)        <= 100)
    bp_alert  = not (90  <= int(systolic)  <= 140) or not (60 <= int(diastolic) <= 90)
    gl_alert  = not (70  <= int(glucose)   <= 140)
    sp_alert  = int(spo2) < 95
    any_alert = hr_alert or bp_alert or gl_alert or sp_alert
    return hr_alert, bp_alert, gl_alert, sp_alert, any_alert

def _reminder_is_pending(row):
    freq    = str(row.get('Frequency', 'daily')).strip().lower()
    last_ak = str(row.get('Last_Acknowledged_Date', '')).strip()
    if freq == 'once':
        return last_ak in ('', 'nan', 'None', 'NaN')
    return last_ak != TODAY()

def _reminder_is_due(row):
    if not _reminder_is_pending(row):
        return False
    last_alrt = str(row.get('Last_Alerted_Date', '')).strip()
    if last_alrt == TODAY():
        return False
    try:
        parts = str(row['Scheduled Time']).split(':')
        h, m  = int(parts[0]), int(parts[1])
    except Exception:
        return False
    now     = datetime.now()
    now_min = now.hour * 60 + now.minute
    rem_min = h * 60 + m
    elapsed = now_min - rem_min
    return 0 <= elapsed <= 5

# REMINDER INTENT PARSER  (OpenAI)

def _parse_reminder_intent(message):
    if not openai_client:
        return None
    set_words = ['set', 'remind', 'add', 'create', 'schedule', 'put']
    if not any(w in message.lower() for w in set_words):
        return None

    prompt = f"""Extract reminder details from this message. Return ONLY valid JSON, no markdown.
Message: "{message}"
JSON schema:
{{
  "is_setting_reminder": true/false,
  "type": "Medication|Hydration|Exercise|Appointment",
  "time": "HH:MM in 24-hour format",
  "frequency": "once|daily"
}}
Rules:
- If no reminder is being set return {{"is_setting_reminder": false}}
- frequency is "once" when: user says "today", "just today", "one time", "for today", "this time", "tonight" without saying daily/every
- frequency is "daily" ONLY when user says "daily", "every day", "each day", "every morning", "every night"
- If ambiguous, default to "once"
- Convert times: "3pm"->"15:00", "8am"->"08:00", "noon"->"12:00", "midnight"->"00:00"
- type mapping: medicine/pill/tablet -> Medication, water/drink/hydration -> Hydration, walk/exercise/workout -> Exercise, appointment/doctor -> Appointment"""

    try:
        resp = openai_client.chat.completions.create(
            model='gpt-4o-mini',
            messages=[{'role': 'user', 'content': prompt}],
            max_tokens=150, temperature=0
        )
        raw  = resp.choices[0].message.content.strip()
        raw  = re.sub(r'```[a-z]*|```', '', raw).strip()
        data = json.loads(raw)
        if data.get('is_setting_reminder') and data.get('time'):
            return {
                'type'     : data.get('type', 'Medication'),
                'time'     : data.get('time', '08:00'),
                'frequency': data.get('frequency', 'once')
            }
    except Exception as e:
        print(f'Reminder parse error: {e}')
    return None

def _write_reminder_to_csv(patient_id, rem_type, time_str, frequency):
    rdf = read_reminder()
    if len(time_str) == 5:
        time_str += ':00'
    new_row = {
        'Device-ID/User-ID'     : patient_id,
        'Timestamp'             : now_str(),
        'Reminder Type'         : rem_type,
        'Scheduled Time'        : time_str,
        'Reminder Sent (Yes/No)': 'No',
        'Acknowledged (Yes/No)' : 'No',
        'Frequency'             : frequency,
        'Last_Alerted_Date'     : '',
        'Last_Acknowledged_Date': '',
    }
    rdf = pd.concat([rdf, pd.DataFrame([new_row])], ignore_index=True)
    save_reminder(rdf)

# AUTH

@app.route('/api/login', methods=['POST'])
def login():
    data       = request.get_json()
    patient_id = (data.get('patient_id') or '').strip().upper()
    if not patient_id:
        return jsonify({'error': 'Patient ID is required'}), 400
    col = 'Device-ID/User-ID'
    try:
        exists = (
            patient_id in read_health()[col].values or
            patient_id in read_safety()[col].values or
            patient_id in read_reminder()[col].values
        )
    except Exception as e:
        return jsonify({'error': f'Cannot read dataset: {e}'}), 500
    if not exists:
        return jsonify({'error': 'Patient ID not found. Please check your ID or register first.'}), 404
    return jsonify({'patient_id': patient_id, 'name': patient_id})

# REGISTER

@app.route('/api/register', methods=['POST'])
def register():
    d          = request.get_json()
    patient_id = next_patient_id()
    ts         = now_str()

    try:
        hr        = int(d['heart_rate'])
        systolic  = int(d['systolic'])
        diastolic = int(d['diastolic'])
        glucose   = int(d['glucose'])
        spo2      = int(d['spo2'])
    except (KeyError, ValueError) as e:
        return jsonify({'error': f'Invalid vitals: {e}'}), 400

    hr_alert, bp_alert, gl_alert, sp_alert, any_alert = calc_thresholds(
        hr, systolic, diastolic, glucose, spo2
    )

    hdf = read_health()
    hdf = pd.concat([hdf, pd.DataFrame([{
        'Device-ID/User-ID'                             : patient_id,
        'Timestamp'                                     : ts,
        'Heart Rate'                                    : hr,
        'Heart Rate Below/Above Threshold (Yes/No)'     : yes_no(hr_alert),
        'Blood Pressure'                                : f'{systolic}/{diastolic} mmHg',
        'Blood Pressure Below/Above Threshold (Yes/No)' : yes_no(bp_alert),
        'Glucose Levels'                                : glucose,
        'Glucose Levels Below/Above Threshold (Yes/No)' : yes_no(gl_alert),
        'Oxygen Saturation (SpO\u2082%)'                : spo2,
        'SpO\u2082 Below Threshold (Yes/No)'            : yes_no(sp_alert),
        'Alert Triggered (Yes/No)'                      : yes_no(any_alert),
        'Caregiver Notified (Yes/No)'                   : yes_no(any_alert),
    }])], ignore_index=True)
    save_health(hdf)

    sdf = read_safety()
    sdf = pd.concat([sdf, pd.DataFrame([{
        'Device-ID/User-ID'                      : patient_id,
        'Timestamp'                              : ts,
        'Movement Activity'                      : d.get('movement_activity', 'No Movement'),
        'Fall Detected (Yes/No)'                 : 'No',
        'Impact Force Level'                     : '-',
        'Post-Fall Inactivity Duration (Seconds)': 0,
        'Location'                               : d.get('location', 'Unknown'),
        'Alert Triggered (Yes/No)'               : 'No',
        'Caregiver Notified (Yes/No)'            : 'No',
    }])], ignore_index=True)
    save_safety(sdf)

    rdf       = read_reminder()
    reminders = d.get('reminders', [{'type': 'Medication', 'time': '08:00', 'frequency': 'daily'}])
    new_rows  = []
    for rem in reminders:
        t = rem.get('time', '08:00')
        if len(t) == 5: t += ':00'
        new_rows.append({
            'Device-ID/User-ID'     : patient_id,
            'Timestamp'             : ts,
            'Reminder Type'         : rem.get('type', 'Medication'),
            'Scheduled Time'        : t,
            'Reminder Sent (Yes/No)': 'No',
            'Acknowledged (Yes/No)' : 'No',
            'Frequency'             : rem.get('frequency', 'daily'),
            'Last_Alerted_Date'     : '',
            'Last_Acknowledged_Date': '',
        })
    rdf = pd.concat([rdf, pd.DataFrame(new_rows)], ignore_index=True)
    save_reminder(rdf)

    return jsonify({'patient_id': patient_id, 'message': 'Patient registered successfully.'})

# PATIENT CRUD

@app.route('/api/patient/<patient_id>', methods=['GET'])
def get_patient(patient_id):
    pid = patient_id.upper()
    col = 'Device-ID/User-ID'
    hdf, sdf, rdf = read_health(), read_safety(), read_reminder()
    health   = hdf[hdf[col] == pid].to_dict(orient='records')
    safety   = sdf[sdf[col] == pid].to_dict(orient='records')
    reminder = rdf[rdf[col] == pid].to_dict(orient='records')
    if not health and not safety and not reminder:
        return jsonify({'error': 'Patient not found'}), 404
    return jsonify({
        'patient_id': pid,
        'health'    : health[0] if health else None,
        'safety'    : safety[0] if safety else None,
        'reminders' : reminder,
    })


@app.route('/api/patient/<patient_id>/vitals', methods=['GET'])
def get_vitals(patient_id):
    """Pre-parsed safe values for the editor form — no NaN, BP already split."""
    import math
    pid = patient_id.upper()
    col = 'Device-ID/User-ID'
    hdf = read_health()
    sdf = read_safety()

    def safe(val, default=''):
        if val is None: return default
        try:
            if math.isnan(float(val)): return default
        except (TypeError, ValueError): pass
        return str(val).strip()

    result = {'patient_id': pid, 'health': {}, 'safety': {}}

    hrow = hdf[hdf[col] == pid]
    if not hrow.empty:
        r  = hrow.iloc[0]
        bp = safe(r.get('Blood Pressure', ''))
        systolic = diastolic = ''
        if '/' in bp:
            parts     = bp.replace(' mmHg', '').replace('mmHg', '').split('/')
            systolic  = parts[0].strip()
            diastolic = parts[1].strip() if len(parts) > 1 else ''
        spo2_val = ''
        for col_try in ['Oxygen Saturation (SpO\u2082%)', 'Oxygen Saturation (SpO2%)',
                         'Oxygen Saturation (SpO₂%)']:
            if col_try in r.index:
                spo2_val = safe(r[col_try])
                if spo2_val: break
        result['health'] = {
            'heart_rate': safe(r.get('Heart Rate', '')),
            'systolic'  : systolic,
            'diastolic' : diastolic,
            'glucose'   : safe(r.get('Glucose Levels', '')),
            'spo2'      : spo2_val,
        }

    srow = sdf[sdf[col] == pid]
    if not srow.empty:
        r = srow.iloc[0]
        result['safety'] = {
            'movement_activity': safe(r.get('Movement Activity', ''), 'No Movement'),
            'location'         : safe(r.get('Location', ''), 'Bedroom'),
        }

    return jsonify(result)


@app.route('/api/patient/<patient_id>/health', methods=['PUT'])
def update_health(patient_id):
    pid  = patient_id.upper()
    d    = request.get_json()
    col  = 'Device-ID/User-ID'
    hdf  = read_health()
    mask = hdf[col] == pid
    if not mask.any():
        return jsonify({'error': 'Patient not found'}), 404
    missing = [f for f in ['heart_rate','systolic','diastolic','glucose','spo2']
               if not str(d.get(f, '')).strip()]
    if missing:
        return jsonify({'error': f'Missing fields: {", ".join(missing)}'}), 400
    try:
        hr        = int(float(d['heart_rate']))
        systolic  = int(float(d['systolic']))
        diastolic = int(float(d['diastolic']))
        glucose   = int(float(d['glucose']))
        spo2      = int(float(d['spo2']))
    except (ValueError, TypeError) as e:
        return jsonify({'error': f'Invalid number: {e}'}), 400
    hr_alert, bp_alert, gl_alert, sp_alert, any_alert = calc_thresholds(
        hr, systolic, diastolic, glucose, spo2
    )
    hdf.loc[mask, 'Heart Rate']                                     = hr
    hdf.loc[mask, 'Heart Rate Below/Above Threshold (Yes/No)']      = yes_no(hr_alert)
    hdf.loc[mask, 'Blood Pressure']                                 = f'{systolic}/{diastolic} mmHg'
    hdf.loc[mask, 'Blood Pressure Below/Above Threshold (Yes/No)']  = yes_no(bp_alert)
    hdf.loc[mask, 'Glucose Levels']                                 = glucose
    hdf.loc[mask, 'Glucose Levels Below/Above Threshold (Yes/No)']  = yes_no(gl_alert)
    hdf.loc[mask, 'Oxygen Saturation (SpO\u2082%)']                 = spo2
    hdf.loc[mask, 'SpO\u2082 Below Threshold (Yes/No)']             = yes_no(sp_alert)
    hdf.loc[mask, 'Alert Triggered (Yes/No)']                       = yes_no(any_alert)
    hdf.loc[mask, 'Caregiver Notified (Yes/No)']                    = yes_no(any_alert)
    hdf.loc[mask, 'Timestamp']                                      = now_str()
    save_health(hdf)
    return jsonify({'status': 'Health record updated.'})


@app.route('/api/patient/<patient_id>/safety', methods=['PUT'])
def update_safety(patient_id):
    pid  = patient_id.upper()
    d    = request.get_json()
    sdf  = read_safety()
    mask = sdf['Device-ID/User-ID'] == pid
    if not mask.any():
        return jsonify({'error': 'Patient not found'}), 404
    sdf.loc[mask, 'Movement Activity'] = d.get('movement_activity', 'No Movement')
    sdf.loc[mask, 'Location']          = d.get('location', 'Unknown')
    sdf.loc[mask, 'Timestamp']         = now_str()
    save_safety(sdf)
    return jsonify({'status': 'Safety record updated.'})


@app.route('/api/patient/<patient_id>/reminders', methods=['PUT'])
def update_reminders(patient_id):
    pid  = patient_id.upper()
    d    = request.get_json()
    rdf  = read_reminder()
    ts   = now_str()
    rdf  = rdf[rdf['Device-ID/User-ID'] != pid].copy()
    new_rows = []
    for rem in d.get('reminders', []):
        t = rem.get('time', '08:00')
        if len(t) == 5: t += ':00'
        new_rows.append({
            'Device-ID/User-ID'     : pid,
            'Timestamp'             : ts,
            'Reminder Type'         : rem.get('type', 'Medication'),
            'Scheduled Time'        : t,
            'Reminder Sent (Yes/No)': 'No',
            'Acknowledged (Yes/No)' : 'No',
            'Frequency'             : rem.get('frequency', 'daily'),
            'Last_Alerted_Date'     : '',
            'Last_Acknowledged_Date': '',
        })
    if new_rows:
        rdf = pd.concat([rdf, pd.DataFrame(new_rows)], ignore_index=True)
    save_reminder(rdf)
    return jsonify({'status': 'Reminders updated.'})


@app.route('/api/patient/<patient_id>', methods=['DELETE'])
def delete_patient(patient_id):
    pid = patient_id.upper()
    col = 'Device-ID/User-ID'
    hdf, sdf, rdf = read_health(), read_safety(), read_reminder()
    if (pid not in hdf[col].values and
        pid not in sdf[col].values and
        pid not in rdf[col].values):
        return jsonify({'error': 'Patient not found'}), 404
    save_health(hdf[hdf[col] != pid].copy())
    save_safety(sdf[sdf[col] != pid].copy())
    save_reminder(rdf[rdf[col] != pid].copy())
    return jsonify({'status': f'Patient {pid} deleted from all records.'})

# REMINDERS  —  get / due / acknowledge

@app.route('/api/reminders/<patient_id>', methods=['GET'])
def get_reminders(patient_id):
    pid  = patient_id.upper()
    rdf  = read_reminder()
    rows = rdf[rdf['Device-ID/User-ID'] == pid]
    result = []
    for _, row in rows.iterrows():
        if _reminder_is_pending(row):
            result.append({
                'type'        : row['Reminder Type'],
                'time'        : str(row['Scheduled Time']),
                'frequency'   : str(row.get('Frequency', 'daily')).lower(),
                'sent'        : row['Reminder Sent (Yes/No)'],
                'acknowledged': row['Acknowledged (Yes/No)'],
            })
    result.sort(key=lambda r: r['time'])
    return jsonify({'patient_id': pid, 'reminders': result, 'total': len(result)})


@app.route('/api/reminders/<patient_id>/due', methods=['GET'])
def get_due_reminders(patient_id):
    pid     = patient_id.upper()
    rdf     = read_reminder()
    mask    = rdf['Device-ID/User-ID'] == pid
    rows    = rdf[mask]
    due     = []
    changed = False

    for idx, row in rows.iterrows():
        if not _reminder_is_due(row):
            continue
        due.append({
            'type'     : row['Reminder Type'],
            'time'     : str(row['Scheduled Time']),
            'frequency': str(row.get('Frequency', 'daily')).lower(),
        })
        rdf.at[idx, 'Last_Alerted_Date']      = TODAY()
        rdf.at[idx, 'Reminder Sent (Yes/No)'] = 'Yes'
        changed = True

    if changed:
        save_reminder(rdf)

    return jsonify(due)


@app.route('/api/reminders/<patient_id>/acknowledge', methods=['POST'])
def acknowledge_reminder(patient_id):
    pid   = patient_id.upper()
    d     = request.get_json()
    rtype = d.get('type', '')
    ttime = d.get('time', '')
    rdf   = read_reminder()
    col   = 'Device-ID/User-ID'
    mask  = (
        (rdf[col] == pid) &
        (rdf['Reminder Type'] == rtype) &
        (rdf['Scheduled Time'].str.startswith(ttime[:5]))
    )
    if not mask.any():
        return jsonify({'error': 'Reminder not found'}), 404

    freq = str(rdf.loc[mask, 'Frequency'].iloc[0]).strip().lower()
    if freq == 'once':
        rdf = rdf[~mask].copy()
    else:
        rdf.loc[mask, 'Last_Acknowledged_Date'] = TODAY()
        rdf.loc[mask, 'Acknowledged (Yes/No)']  = 'Yes'

    save_reminder(rdf)
    return jsonify({'status': 'acknowledged', 'frequency': freq})

# CHAT proxy

@app.route('/api/chat', methods=['POST'])
def chat():
    data       = request.get_json()
    patient_id = (data.get('patient_id') or '').strip()
    message    = (data.get('message')    or '').strip()
    if not patient_id or not message:
        return jsonify({'error': 'patient_id and message are required'}), 400

    new_reminder         = None
    reminder_confirm_ctx = ''
    parsed = _parse_reminder_intent(message)
    if parsed:
        _write_reminder_to_csv(patient_id, parsed['type'], parsed['time'], parsed['frequency'])
        new_reminder = parsed
        h, m  = parsed['time'].split(':')
        hour  = int(h)
        ampm  = 'PM' if hour >= 12 else 'AM'
        h12   = hour % 12 or 12
        reminder_confirm_ctx = (
            f"A {parsed['frequency']} {parsed['type']} reminder has just been set "
            f"for {h12}:{m} {ampm}. Confirm this warmly to the elder."
        )

    cara_message = f"[Context: {reminder_confirm_ctx}]\n{message}" if reminder_confirm_ctx else message

    try:
        resp = requests.post(
            f'{CARA_API_URL}/api/chat/',
            json={'patient_id': patient_id, 'message': cara_message},
            timeout=30
        )
        cara = resp.json()
    except Exception as e:
        print(f'Cara API error: {e}')
        if new_reminder:
            h, m  = new_reminder['time'].split(':')
            hour  = int(h); h12 = hour % 12 or 12
            ampm  = 'PM' if hour >= 12 else 'AM'
            fb    = (f"I've set your {new_reminder['type']} reminder "
                     f"for {h12}:{m} {ampm} ({new_reminder['frequency']}). "
                     f"I'll alert you when it's time!")
        else:
            fb = "I'm here with you. Please try again in a moment."
        return jsonify({'response': fb, 'emotion': 'neutral',
                        'emotion_confidence': 0, 'new_reminder': new_reminder}), 200

    return jsonify({
        'response'          : cara.get('cara_response', ''),
        'emotion'           : cara.get('emotion', 'neutral'),
        'emotion_confidence': cara.get('emotion_confidence', 0),
        'timestamp'         : cara.get('timestamp', ''),
        'new_reminder'      : new_reminder,
    })

# HEALTH / SAFETY / SUMMARY proxies

@app.route('/api/health/<patient_id>', methods=['GET'])
def get_health(patient_id):
    try:
        resp = requests.get(f'{CARA_API_URL}/api/health/{patient_id}', timeout=10)
        return jsonify(resp.json())
    except Exception as e:
        return jsonify({'error': str(e)}), 503

@app.route('/api/safety/<patient_id>', methods=['GET'])
def get_safety(patient_id):
    try:
        resp = requests.get(f'{CARA_API_URL}/api/safety/{patient_id}', timeout=10)
        return jsonify(resp.json())
    except Exception as e:
        return jsonify({'error': str(e)}), 503

@app.route('/api/summary/<patient_id>', methods=['GET'])
def get_summary(patient_id):
    try:
        resp = requests.get(f'{CARA_API_URL}/api/summary/{patient_id}', timeout=10)
        return jsonify(resp.json())
    except Exception as e:
        return jsonify({'error': str(e)}), 503

# VOICE

@app.route('/api/speech-to-text', methods=['POST'])
def speech_to_text():
    if not openai_client:
        return jsonify({'error': 'OPENAI_API_KEY not set'}), 503
    audio_file = request.files.get('audio')
    if not audio_file:
        return jsonify({'error': 'No audio file'}), 400
    buf = io.BytesIO(audio_file.read()); buf.name = 'audio.webm'
    try:
        t = openai_client.audio.transcriptions.create(model='whisper-1', file=buf, language='en')
        return jsonify({'text': t.text})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/text-to-speech', methods=['POST'])
def text_to_speech():
    if not openai_client:
        return jsonify({'error': 'OPENAI_API_KEY not set'}), 503
    text = (request.get_json() or {}).get('text', '').strip()
    if not text: return jsonify({'error': 'No text'}), 400
    try:
        r = openai_client.audio.speech.create(model='tts-1', voice='nova', input=text, speed=0.85)
        return send_file(io.BytesIO(r.content), mimetype='audio/mpeg', as_attachment=False)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    app.run(port=5000, debug=False)