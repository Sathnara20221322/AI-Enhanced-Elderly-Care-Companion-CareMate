# CareMate: AI-Enhanced Elderly Care Companion

CareMate is a full-stack, AI-enhanced companion system designed to support elderly care through conversational assistance, health and safety monitoring, and reminder management. The project combines a React-based patient interface with Python backend services (Flask + FastAPI), and integrates retrieval-augmented generation (RAG), emotion detection, and optional speech interfaces to deliver empathetic, context-aware responses.

This repository reflects a final-year project implementation with practical care workflows such as patient registration, profile editing, health/safety monitoring, and automated reminders backed by CSV datasets with SQLite synchronization.

## Motivation
Older adults and caregivers often need a simple, reliable way to manage daily health routines and receive timely assistance. CareMate was developed to:
- Reduce missed medication and appointment reminders.
- Provide an accessible conversational companion for daily engagement.
- Surface health and safety signals in a clear, non-clinical interface.
- Demonstrate how RAG and emotion-aware dialogue can improve care interactions.

## Key Features
- Patient registration and login workflow with automatic ID creation.
- Health vitals tracking with threshold-based alerts.
- Safety monitoring (movement, fall detection status, location).
- Reminder scheduling, due checks, acknowledgement, and daily summaries.
- AI chat with RAG context and emotion-aware tone control.
- Optional speech-to-text and text-to-speech (OpenAI Whisper + TTS).
- CSV and SQLite sync/backup pipeline for durability.

## Architecture Summary
CareMate is organized as a three-tier system:
- **Frontend (React)**: Patient-facing UI for onboarding, chat, reminders, and profile editing.
- **API Gateway (Flask, port 5000)**: Handles authentication, CRUD on CSV datasets, reminder logic, and voice endpoints. Proxies AI-specific requests to the FastAPI service.
- **AI Service (FastAPI, port 8000)**: Runs RAG, emotion detection, and the Cara response engine. Also serves audio responses when voice mode is enabled.

## Module Breakdown
### Frontend
- App shell and routing: `App.jsx`
- Auth and onboarding: `LoginScreen.jsx`, `RegisterScreen.jsx`
- Main experience: `ChatScreen.jsx` with voice input, TTS playback, and quick actions
- Reminder alerts: `ReminderModal.jsx`
- Patient editing: `PatientEditor.jsx` (health, safety, reminders, delete)
- Sidebar summaries: `Sidebar.jsx`

### Backend
- **FastAPI service**: `main.py`
  - AI chat (`/api/chat/`), voice chat (`/api/voice/`), patient summaries, and media serving
  - Loads RAG index, emotion model, and response policy in `cara_backend.py`
- **Flask service**: `server.py`
  - Auth, patient CRUD, reminders, and voice endpoints
  - Proxies AI requests to the FastAPI service
- **Data sync**: `sync.py`
  - Restores CSVs from SQLite at startup and backs up on shutdown

## Folder Structure
```
backend/
  main.py
  server.py
  cara_backend.py
  sync.py
  requirements.txt
  requirements_server.txt
  data/
    health_monitoring.csv
    safety_monitoring.csv
    daily_reminder.csv
    elderly_care_vectorstore.index
frontend/
  package.json
  public/
  src/
    App.jsx
    components/
model/
  llm_models_(1).ipynb
  llm_voice_text.ipynb
  ragllm.ipynb
```

## Setup Instructions
### Prerequisites
- Python 3.9+ recommended
- Node.js 18+ and npm
- (Optional) GPU for faster model inference

### Backend Setup
From the repository root:
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements_server.txt
```

### Frontend Setup
```bash
cd frontend
npm install
```

## Environment Variables
Create `.env` files in both backend and frontend directories. Do not commit real keys.

### backend/.env
```env
HF_TOKEN=your_huggingface_token
OPENAI_API_KEY=your_openai_key
CARA_API_URL=http://localhost:8000
```
- `HF_TOKEN` is required for Hugging Face router access.
- `OPENAI_API_KEY` enables speech-to-text and text-to-speech features.
- If `OPENAI_API_KEY` is missing, voice mode is disabled.

### frontend/.env
```env
REACT_APP_API_URL=http://localhost:5000
```

## Run Instructions
### Start AI Service (FastAPI)
```bash
cd backend
.venv\Scripts\activate
uvicorn main:app --reload --port 8000
```

### Start API Gateway (Flask)
```bash
cd backend
.venv\Scripts\activate
python server.py
```

### Start Frontend (React)
```bash
cd frontend
npm start
```

The React app proxies API requests to the Flask service on port 5000 (see `frontend/package.json`).

## API Overview
### Flask (port 5000)
- `POST /api/login` - patient login by ID
- `POST /api/register` - create patient with vitals, safety, and reminders
- `GET /api/patient/{id}` - full patient record
- `GET /api/patient/{id}/vitals` - normalized vitals for editor
- `PUT /api/patient/{id}/health` - update health record
- `PUT /api/patient/{id}/safety` - update safety record
- `PUT /api/patient/{id}/reminders` - update reminders
- `DELETE /api/patient/{id}` - delete patient across CSVs
- `GET /api/reminders/{id}` - pending reminders
- `GET /api/reminders/{id}/due` - due reminders
- `POST /api/reminders/{id}/acknowledge` - acknowledge reminder
- `POST /api/chat` - chat proxy to AI service
- `POST /api/speech-to-text` - Whisper transcription
- `POST /api/text-to-speech` - OpenAI TTS

### FastAPI (port 8000)
- `POST /api/chat/` - core Cara AI response
- `POST /api/voice/` - voice chat (STT + TTS)
- `GET /api/reminders/{id}` - aggregated reminders
- `GET /api/health/{id}` - health summary
- `GET /api/safety/{id}` - safety summary
- `GET /api/summary/{id}` - daily summary
- `GET /api/patients/` - all patients
- `GET /media/{filename}` - serve generated audio

Interactive API docs are available at `http://localhost:8000/docs`.

## Data and Sync Model
- CSV files in `backend/data/` serve as primary datasets.
- `sync.py` restores CSVs from SQLite at startup and backs them up on shutdown.
- The SQLite file is created at `backend/data/caremate.db`.

## AI and NLP Stack
- RAG with FAISS index and SentenceTransformers embeddings.
- Emotion detection using a DistilRoBERTa-based classifier.
- Mistral (via Hugging Face router) for response generation.
- OpenAI Whisper + TTS for optional voice interaction.

Note: The AI service expects the following artifacts in `backend/data/`:
- `elderly_care_vectorstore.index`
- `elderly_care_chunks.pkl`
- `elderly_care_metadata.pkl`

## Future Improvements
- Replace CSV persistence with a relational database API and migrations.
- Add role-based caregiver accounts and multi-patient dashboards.
- Expand multilingual speech and accessibility support.
- Integrate real sensor streams for live safety alerts.
- Add unit tests and CI for backend and frontend components.

## Author
- Name: (add your full name)
- Program: Final Year Project, AI-Enhanced Elderly Care Companion
- Institution: (add university/department)

## License
No LICENSE file is included in this repository. Add a license file to define usage and distribution terms.
