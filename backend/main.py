# main.py — FastAPI Server  (Port 8000)

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from contextlib import asynccontextmanager
from pydantic import BaseModel
from datetime import datetime
import os

from sync import restore_csvs_from_db, backup_csvs_to_db
restore_csvs_from_db()

from cara_backend import (
    cara_agent,
    detect_emotion,
    get_patient_health,
    get_patient_safety,
    get_todays_reminders,
    generate_daily_summary,
    speech_to_text,
    text_to_speech,
    get_all_patients,
    VOICE_MODE
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    print('[main] FastAPI started — CSV files are ready.')
    yield
    print('[main] FastAPI stopping — backing up data...')
    backup_csvs_to_db()


# APP SETUP
app = FastAPI(
    title='Cara AI Companion API',
    description='AI-Enhanced Elderly Care Companion — Backend API',
    version='1.0.0',
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_methods=['*'],
    allow_headers=['*']
)


# REQUEST MODELS
class ChatRequest(BaseModel):
    patient_id: str
    message   : str

class AcknowledgeRequest(BaseModel):
    patient_id    : str
    reminder_type : str
    scheduled_time: str


# HEALTH CHECK
@app.get('/')
def root():
    return {
        'status'    : 'Cara AI Companion API is running',
        'voice_mode': VOICE_MODE,
        'docs'      : 'Visit /docs for interactive API documentation'
    }


# ENDPOINT 1: TEXT CHAT
@app.post('/api/chat/')
def chat(request: ChatRequest):
    if not request.patient_id or not request.message:
        raise HTTPException(status_code=400, detail='patient_id and message are required')
    result = cara_agent(text_input=request.message, patient_id=request.patient_id)
    return result


# ENDPOINT 2: VOICE CHAT
@app.post('/api/voice/')
async def voice_chat(patient_id: str, audio_file: UploadFile = File(...)):
    if not VOICE_MODE:
        raise HTTPException(status_code=503,
            detail='Voice mode disabled. Add OPENAI_API_KEY to .env file.')
    audio_bytes      = await audio_file.read()
    transcribed_text = speech_to_text(audio_bytes)
    if not transcribed_text:
        raise HTTPException(status_code=400, detail='Could not transcribe audio')
    result         = cara_agent(text_input=transcribed_text, patient_id=patient_id)
    audio_response = text_to_speech(result['cara_response'])

    audio_filename = f'cara_{patient_id}_{datetime.now().strftime("%H%M%S")}.mp3'
    audio_path     = os.path.join('media', audio_filename)
    os.makedirs('media', exist_ok=True)
    if audio_response:
        with open(audio_path, 'wb') as f:
            f.write(audio_response)

    return {
        'patient_id'        : patient_id,
        'transcribed_text'  : transcribed_text,
        'emotion'           : result['emotion'],
        'emotion_confidence': result['emotion_confidence'],
        'cara_response'     : result['cara_response'],
        'audio_url'         : f'/media/{audio_filename}' if audio_response else None,
        'timestamp'         : result['timestamp']
    }


# ENDPOINT 3: GET REMINDERS
@app.get('/api/reminders/{patient_id}')
def get_reminders(patient_id: str):
    reminders    = get_todays_reminders(patient_id)
    acknowledged = sum(1 for r in reminders if r['acknowledged'] == 'Yes')
    return {
        'patient_id'  : patient_id,
        'date'        : datetime.now().strftime('%Y-%m-%d'),
        'total'       : len(reminders),
        'pending'     : len(reminders) - acknowledged,
        'acknowledged': acknowledged,
        'reminders'   : reminders
    }


# ENDPOINT 4: ACKNOWLEDGE REMINDER
@app.post('/api/reminders/acknowledge/')
def acknowledge_reminder(request: AcknowledgeRequest):
    return {
        'status'        : 'success',
        'message'       : f'Well done! {request.reminder_type} reminder marked as complete.',
        'patient_id'    : request.patient_id,
        'reminder_type' : request.reminder_type,
        'acknowledged_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }


# ENDPOINT 5: HEALTH DATA
@app.get('/api/health/{patient_id}')
def get_health(patient_id: str):
    health = get_patient_health(patient_id)
    if not health:
        return {'patient_id': patient_id,
                'message': 'No health records found for this patient.', 'data': None}
    return health


# ENDPOINT 6: SAFETY DATA 
@app.get('/api/safety/{patient_id}')
def get_safety(patient_id: str):
    safety = get_patient_safety(patient_id)
    if not safety:
        return {'patient_id': patient_id,
                'message': 'No safety records found for this patient.', 'data': None}
    return safety


# ENDPOINT 7: DAILY SUMMARY
@app.get('/api/summary/{patient_id}')
def get_summary(patient_id: str):
    return generate_daily_summary(patient_id)


# ENDPOINT 8: ALL PATIENTS
@app.get('/api/patients/')
def get_patients():
    patients = get_all_patients()
    return {'total': len(patients), 'patients': patients}


# ENDPOINT 9: SERVE AUDIO FILES
@app.get('/media/{filename}')
def serve_audio(filename: str):
    audio_path = os.path.join('media', filename)
    if not os.path.exists(audio_path):
        raise HTTPException(status_code=404, detail='Audio file not found')
    with open(audio_path, 'rb') as f:
        audio_bytes = f.read()
    return Response(content=audio_bytes, media_type='audio/mpeg')