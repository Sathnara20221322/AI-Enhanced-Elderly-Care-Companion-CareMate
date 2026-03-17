import os
import io
import pickle
import numpy as np
import pandas as pd
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# CONFIGURATION
HF_TOKEN       = os.getenv('HF_TOKEN')
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')

MISTRAL_MODEL = 'mistralai/Mistral-7B-Instruct-v0.2:featherless-ai'
ROUTER_URL    = 'https://router.huggingface.co/v1'
VOICE_MODE    = bool(OPENAI_API_KEY)

DATA_DIR         = os.path.join(os.path.dirname(__file__), 'data')
VECTORSTORE_PATH = os.path.join(DATA_DIR, 'elderly_care_vectorstore.index')
CHUNKS_PATH      = os.path.join(DATA_DIR, 'elderly_care_chunks.pkl')
METADATA_PATH    = os.path.join(DATA_DIR, 'elderly_care_metadata.pkl')
HEALTH_CSV       = os.path.join(DATA_DIR, 'health_monitoring.csv')
SAFETY_CSV       = os.path.join(DATA_DIR, 'safety_monitoring.csv')
REMINDER_CSV     = os.path.join(DATA_DIR, 'daily_reminder.csv')

# STARTUP: LOAD MODELS ONLY
print('Loading Cara AI backend...')

import faiss
from sentence_transformers import SentenceTransformer

index    = faiss.read_index(VECTORSTORE_PATH)
embedder = SentenceTransformer('all-MiniLM-L6-v2')

with open(CHUNKS_PATH, 'rb') as f:
    chunks = pickle.load(f)
with open(METADATA_PATH, 'rb') as f:
    metadata = pickle.load(f)

print(f'RAG loaded: {index.ntotal:,} vectors  |  {len(chunks):,} chunks')

from transformers import pipeline as hf_pipeline
print('Loading emotion model...')
emotion_pipeline = hf_pipeline(
    'text-classification',
    model='j-hartmann/emotion-english-distilroberta-base',
    top_k=None,
    device=-1
)
print('Emotion model loaded!')

from openai import OpenAI
mistral_client = OpenAI(base_url=ROUTER_URL, api_key=HF_TOKEN)
print('Mistral client ready!')

import openai
openai_client = openai.OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None
print(f'Voice: {"ON (OpenAI Whisper + TTS nova)" if VOICE_MODE else "OFF"}')
print('Cara backend ready!\n')



def _clean(df):
    return df.loc[:, ~df.columns.str.contains('Unnamed')]

def load_health():
    return _clean(pd.read_csv(HEALTH_CSV))

def load_safety():
    return _clean(pd.read_csv(SAFETY_CSV))

def load_reminder():
    return _clean(pd.read_csv(REMINDER_CSV))

# EMOTION DETECTION

EMOTION_TONE = {
    'sadness' : 'The elder feels sad. Be extra gentle, warm and comforting.',
    'fear'    : 'The elder feels scared. Be calm, reassuring and supportive.',
    'anger'   : 'The elder feels angry. Be very calm, patient and understanding.',
    'joy'     : 'The elder feels happy. Match their positive energy warmly.',
    'disgust' : 'The elder feels uncomfortable. Acknowledge and be understanding.',
    'surprise': 'The elder feels surprised. Be warm and gently reassuring.',
    'neutral' : 'The elder is calm. Be friendly and helpful.'
}

def detect_emotion(text):
    try:
        results = emotion_pipeline(text)[0]
        top     = max(results, key=lambda x: x['score'])
        emotion = top['label'].lower()
        return {
            'emotion'   : emotion,
            'confidence': round(top['score'], 3),
            'tone_hint' : EMOTION_TONE.get(emotion, EMOTION_TONE['neutral'])
        }
    except Exception as e:
        print(f'Emotion error: {e}')
        return {'emotion': 'neutral', 'confidence': 0.5,
                'tone_hint': EMOTION_TONE['neutral']}



def get_patient_records(patient_id):
    """FAISS lookup for original dataset patients."""
    if not patient_id:
        return []
    return [
        chunks[i] for i, m in enumerate(metadata)
        if m['patient_id'] == patient_id
    ]

def get_patient_health(patient_id):
    """Fresh CSV read every call."""
    health_df = load_health()
    row = health_df[health_df['Device-ID/User-ID'] == patient_id]
    if row.empty:
        return None
    row = row.iloc[0]
    return {
        'patient_id'        : patient_id,
        'last_updated'      : str(row['Timestamp']),
        'heart_rate'        : int(row['Heart Rate']),
        'heart_rate_alert'  : str(row['Heart Rate Below/Above Threshold (Yes/No)']) == 'Yes',
        'blood_pressure'    : str(row['Blood Pressure']),
        'bp_alert'          : str(row['Blood Pressure Below/Above Threshold (Yes/No)']) == 'Yes',
        'glucose_level'     : int(row['Glucose Levels']),
        'glucose_alert'     : str(row['Glucose Levels Below/Above Threshold (Yes/No)']) == 'Yes',
        'oxygen_saturation' : int(row['Oxygen Saturation (SpO\u2082%)']),
        'spo2_alert'        : str(row['SpO\u2082 Below Threshold (Yes/No)']) == 'Yes',
        'caregiver_notified': str(row['Caregiver Notified (Yes/No)']) == 'Yes'
    }

def get_patient_safety(patient_id):
    """Fresh CSV read every call."""
    safety_df = load_safety()
    row = safety_df[safety_df['Device-ID/User-ID'] == patient_id]
    if row.empty:
        return None
    row = row.iloc[0]
    return {
        'patient_id'        : patient_id,
        'last_updated'      : str(row['Timestamp']),
        'movement_activity' : str(row['Movement Activity']),
        'fall_detected'     : str(row['Fall Detected (Yes/No)']) == 'Yes',
        'location'          : str(row['Location']),
        'alert_triggered'   : str(row['Alert Triggered (Yes/No)']) == 'Yes',
        'caregiver_notified': str(row['Caregiver Notified (Yes/No)']) == 'Yes'
    }

def _build_csv_context(patient_id):
    """Build a plain-text health summary from CSV for new patients
    who are not yet in the FAISS vectorstore."""
    h = get_patient_health(patient_id)
    s = get_patient_safety(patient_id)
    if not h and not s:
        return None
    lines = [f'Health records for patient {patient_id}:']
    if h:
        lines.append(f'Heart Rate: {h["heart_rate"]} bpm'
                     + (' [ALERT]' if h['heart_rate_alert'] else ''))
        lines.append(f'Blood Pressure: {h["blood_pressure"]}'
                     + (' [ALERT]' if h['bp_alert'] else ''))
        lines.append(f'Glucose: {h["glucose_level"]} mg/dL'
                     + (' [ALERT]' if h['glucose_alert'] else ''))
        lines.append(f'SpO2: {h["oxygen_saturation"]}%'
                     + (' [ALERT]' if h['spo2_alert'] else ''))
        if h['caregiver_notified']:
            lines.append('Caregiver has been notified of alerts.')
    if s:
        lines.append(f'Movement: {s["movement_activity"]}, Location: {s["location"]}')
        if s['fall_detected']:
            lines.append('Fall detected. Alert triggered.')
    return '\n'.join(lines)

# CARA CONVERSATION ENGINE

CARA_BASE_PROMPT = (
    'You are Cara, a warm and compassionate AI companion for elderly people. '
    'STRICT rules — every response must follow ALL of these: '
    'Rule 1: Write EXACTLY 2 sentences. Stop after 2 sentences. Never write 3. '
    'Rule 2: First sentence acknowledges the elder feeling warmly. '
    'Rule 3: Second sentence states ONLY what is in the health records provided. '
    '        Do not add information that is not in the records. '
    '        Do not make up medication names or dosages. '
    'Rule 4: If records show alert triggered say caregiver has been notified. '
    'Rule 5: If no medication info in records say caregiver will check schedule. '
    'Rule 6: Never give medical advice. Never add extra sentences. '
    'Rule 7: Be warm and gentle always. '
    'STOP writing after exactly 2 sentences.'
)

conversation_histories = {}

def generate_cara_response(user_text, patient_id, emotion_info, extra_context=''):
    global conversation_histories

    if patient_id not in conversation_histories:
        conversation_histories[patient_id] = []

    records = get_patient_records(patient_id)
    if records:
        context = '\n'.join(records)
    else:
        csv_ctx = _build_csv_context(patient_id)
        context = csv_ctx if csv_ctx else (
            f'No health records found for patient {patient_id}. '
            'Respond warmly and suggest elder ask caregiver to set up health profile.'
        )

    if extra_context:
        context = extra_context + '\n' + context

    system_prompt = CARA_BASE_PROMPT + ' ' + emotion_info['tone_hint']

    conversation_histories[patient_id].append({
        'role'   : 'user',
        'content': (
            f'Elder says: {user_text}\n'
            f'Detected emotion: {emotion_info["emotion"]}\n'
            f'Patient health records:\n{context}\n'
            f'Reply as Cara in exactly 2 sentences.'
        )
    })

    messages  = [{'role': 'system', 'content': system_prompt}]
    messages += conversation_histories[patient_id][-6:]

    try:
        completion = mistral_client.chat.completions.create(
            model=MISTRAL_MODEL,
            messages=messages,
            max_tokens=80,
            temperature=0.5
        )
        reply = completion.choices[0].message.content.strip()
        conversation_histories[patient_id].append(
            {'role': 'assistant', 'content': reply}
        )
        return reply
    except Exception as e:
        print(f'Mistral error: {e}')
        return 'I am here with you. Please try again in a moment.'

# REMINDER SYSTEM

def get_patient_reminders(patient_id):
    reminder_df = load_reminder()
    return reminder_df[reminder_df['Device-ID/User-ID'] == patient_id].copy()

def get_todays_reminders(patient_id):
    reminders = get_patient_reminders(patient_id)
    if reminders.empty:
        return []

    reminders['time_sort'] = pd.to_datetime(
        reminders['Scheduled Time'], format='%H:%M:%S', errors='coerce'
    )
    reminders = reminders.sort_values('time_sort')

    today = datetime.now().strftime('%Y-%m-%d')
    result = []
    for _, row in reminders.iterrows():
        freq = str(row.get('Frequency', 'daily')).lower()
        last_ack = str(row.get('Last_Acknowledged_Date', '')).strip()

        # For 'once': skip if already acknowledged
        if freq == 'once' and last_ack not in ('', 'nan', 'None'):
            continue

        # For 'daily': skip if acknowledged today
        if freq == 'daily' and last_ack == today:
            continue

        result.append({
            'patient_id'  : row['Device-ID/User-ID'],
            'type'        : row['Reminder Type'],
            'time'        : row['Scheduled Time'],
            'frequency'   : freq,
            'sent'        : row['Reminder Sent (Yes/No)'],
            'acknowledged': row['Acknowledged (Yes/No)']
        })
    return result

def generate_reminder_message(reminder):
    time_str = reminder['time'][:5]  # HH:MM
    messages = {
        'Medication' : f"Good day! It is time for your medication at {time_str}. Please take your medication.",
        'Hydration'  : f"Hello! It is {time_str} — time to drink some water. Stay hydrated!",
        'Exercise'   : f"Hello! It is {time_str} — time for your exercise. A short gentle walk will help!",
        'Appointment': f"Hello! You have an appointment at {time_str}. Let your caregiver know if you need help.",
    }
    return messages.get(
        reminder['type'],
        f"Hello! You have a {reminder['type']} reminder at {time_str}."
    )

def generate_daily_summary(patient_id):
    reminders = get_todays_reminders(patient_id)
    health    = get_patient_health(patient_id)
    safety    = get_patient_safety(patient_id)

    total        = len(reminders)
    acknowledged = sum(1 for r in reminders if r['acknowledged'] == 'Yes')
    missed       = sum(1 for r in reminders if r['acknowledged'] == 'No')
    sent         = sum(1 for r in reminders if r['sent'] == 'Yes')

    h_alerts = 0
    if health:
        h_alerts = sum([
            health['heart_rate_alert'], health['bp_alert'],
            health['glucose_alert'],    health['spo2_alert']
        ])

    fall_count = 1 if (safety and safety['fall_detected']) else 0

    return {
        'patient_id'             : patient_id,
        'date'                   : datetime.now().strftime('%Y-%m-%d'),
        'reminders'              : {
            'total': total, 'sent': sent,
            'acknowledged': acknowledged, 'missed': missed,
            'compliance_rate': f'{(acknowledged/total*100):.0f}%' if total > 0 else 'N/A'
        },
        'health_alerts'          : h_alerts,
        'fall_incidents'         : fall_count,
        'caregiver_action_needed': missed > 0 or h_alerts > 0 or fall_count > 0,
        'action_reason'          : (
            f'{missed} missed reminder(s), '
            f'{h_alerts} health alert(s), '
            f'{fall_count} fall incident(s)'
        )
    }

# MAIN CARA AGENT

def cara_agent(text_input=None, patient_id=None):
    if not text_input:
        return {'error': 'Provide text_input'}

    reminder_keywords = [
        'medication', 'medicine', 'tablet', 'pill',
        'reminder', 'appointment', 'exercise',
        'water', 'hydration', 'drink',
        'schedule', 'today', 'take'
    ]
    is_reminder_question = any(kw in text_input.lower() for kw in reminder_keywords)

    emotion_info  = detect_emotion(text_input)
    extra_context = ''

    if is_reminder_question:
        reminders = get_todays_reminders(patient_id)
        pending   = [r for r in reminders if r['acknowledged'] == 'No']
        if pending:
            extra_context = 'Pending reminders for today:\n'
            for r in pending:
                extra_context += f"  - {r['type']} at {r['time'][:5]} ({r['frequency']})\n"
        else:
            extra_context = 'No pending reminders for today.'

    response = generate_cara_response(
        text_input, patient_id, emotion_info, extra_context
    )

    return {
        'patient_id'        : patient_id,
        'user_message'      : text_input,
        'emotion'           : emotion_info['emotion'],
        'emotion_confidence': emotion_info['confidence'],
        'cara_response'     : response,
        'timestamp'         : datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }

# VOICE FUNCTIONS

def speech_to_text(audio_bytes):
    if not VOICE_MODE:
        return None
    try:
        audio_file      = io.BytesIO(audio_bytes)
        audio_file.name = 'speech.wav'
        transcript = openai_client.audio.transcriptions.create(
            model='whisper-1', file=audio_file, language='en'
        )
        return transcript.text
    except Exception as e:
        print(f'STT error: {e}')
        return ''

def text_to_speech(text):
    if not VOICE_MODE:
        return None
    try:
        response = openai_client.audio.speech.create(
            model='tts-1', voice='nova', input=text, speed=0.85
        )
        return response.content
    except Exception as e:
        print(f'TTS error: {e}')
        return None

# CAREGIVER DASHBOARD

def get_all_patients():
    all_ids = set(
        load_health()['Device-ID/User-ID'].tolist() +
        load_safety()['Device-ID/User-ID'].tolist() +
        load_reminder()['Device-ID/User-ID'].tolist()
    )
    patients = []
    for pid in sorted(list(all_ids))[:50]:
        health  = get_patient_health(pid)
        summary = generate_daily_summary(pid)
        h_alerts = 0
        if health:
            h_alerts = sum([
                health['heart_rate_alert'], health['bp_alert'],
                health['glucose_alert'],    health['spo2_alert']
            ])
        patients.append({
            'patient_id'      : pid,
            'alerts'          : h_alerts,
            'missed_reminders': summary['reminders']['missed'],
            'action_needed'   : summary['caregiver_action_needed']
        })
    return patients