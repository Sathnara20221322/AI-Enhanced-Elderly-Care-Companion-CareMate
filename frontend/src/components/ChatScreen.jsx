import React, { useState, useEffect, useRef, useCallback } from 'react';
import axios from 'axios';
import Sidebar       from './Sidebar';
import ReminderModal from './ReminderModal';
import PatientEditor from './PatientEditor';

const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:5000';

function playBeep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const g   = ctx.createGain();
    osc.connect(g); g.connect(ctx.destination);
    osc.frequency.value = 880; osc.type = 'sine';
    g.gain.setValueAtTime(0, ctx.currentTime);
    g.gain.linearRampToValueAtTime(0.4, ctx.currentTime + 0.05);
    g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 1.5);
    osc.start(ctx.currentTime); osc.stop(ctx.currentTime + 1.5);
  } catch (_) {}
}

const QUICK_ACTIONS = [
  'How are you today?',
  'What are my reminders?',
  "What's my heart rate?",
  'Tell me something cheerful',
];

const EMOTION_EMOJI = {
  joy:'😊', sadness:'😔', anger:'😠',
  fear:'😰', surprise:'😲', disgust:'😣', neutral:'😌',
};

function formatTimeLabel(timeStr) {
  const parts = (timeStr || '').split(':');
  const h = parseInt(parts[0]); const m = parts[1] || '00';
  return `${h % 12 || 12}:${m} ${h >= 12 ? 'PM' : 'AM'}`;
}

export default function ChatScreen({ user, onLogout }) {
  const [messages,     setMessages]     = useState([]);
  const [input,        setInput]        = useState('');
  const [isListening,  setIsListening]  = useState(false);
  const [isSpeaking,   setIsSpeaking]   = useState(false);
  const [isBusy,       setIsBusy]       = useState(false);
  const [reminders,    setReminders]    = useState(null);
  const [health,       setHealth]       = useState(null);
  const [safety,       setSafety]       = useState(null);
  const [dueReminders, setDueReminders] = useState([]);
  const [showModal,    setShowModal]    = useState(false);
  const [lastEmotion,  setLastEmotion]  = useState('neutral');
  const [showEditor,   setShowEditor]   = useState(false);

  const endRef        = useRef(null);
  const mediaRecRef   = useRef(null);
  const chunksRef     = useRef([]);
  const audioRef      = useRef(new Audio());
  const checkRef      = useRef(null);

  // Load sidebar data
  const loadSidebar = useCallback(async () => {
    try {
      const [rr, hr, sr] = await Promise.all([
        axios.get(`${API_URL}/api/reminders/${user.patient_id}`),
        axios.get(`${API_URL}/api/health/${user.patient_id}`),
        axios.get(`${API_URL}/api/safety/${user.patient_id}`),
      ]);
      setReminders(rr.data);
      setHealth(hr.data?.data ?? hr.data);
      setSafety(sr.data?.data ?? sr.data);
    } catch (err) { console.error('Sidebar error:', err); }
  }, [user.patient_id]);

  // Check for due reminders
  const checkDue = useCallback(async () => {
    try {
      const res = await axios.get(`${API_URL}/api/reminders/${user.patient_id}/due`);
      const due = res.data;
      if (due && due.length > 0) {
        setDueReminders(due);
        setShowModal(true);
        playBeep();
        const announcement = due.map(r =>
          `Reminder: It is time for your ${r.type} at ${formatTimeLabel(r.time)}.`
        ).join(' ');
        await speakText(announcement);
        loadSidebar();
      }
    } catch (err) { console.error('Due check error:', err); }
  }, [user.patient_id, loadSidebar]);

  useEffect(() => {
    loadSidebar();
    checkDue();                                         
    checkRef.current = setInterval(checkDue, 30_000);  
    return () => clearInterval(checkRef.current);
  }, [loadSidebar, checkDue]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // Dismiss all due reminders
  const handleDismissAll = async () => {
    for (const r of dueReminders) {
      try {
        await axios.post(`${API_URL}/api/reminders/${user.patient_id}/acknowledge`, {
          type: r.type,
          time: r.time,
        });
      } catch (err) { console.error('Acknowledge error:', err); }
    }
    setShowModal(false);
    setDueReminders([]);
    loadSidebar(); 
  };

  // Send chat message
  const sendMessage = async (text) => {
    const msg = (text || input).trim();
    if (!msg) return;
    setInput(''); setIsBusy(true);
    setMessages(prev => [...prev, { role: 'user', content: msg }]);

    try {
      const res = await axios.post(`${API_URL}/api/chat`, {
        patient_id: user.patient_id,
        message:    msg,
      });
      setLastEmotion(res.data.emotion || 'neutral');
      setMessages(prev => [...prev, { role: 'assistant', content: res.data.response }]);

      if (res.data.new_reminder) {
        loadSidebar();
      }

      await speakText(res.data.response);
    } catch (_) {
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: "I'm sorry, I had a little trouble. Could you try again?",
      }]);
    } finally { setIsBusy(false); }
  };

  // Voice recording
  const startRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec    = new MediaRecorder(stream, { mimeType: 'audio/webm' });
      mediaRecRef.current = rec; chunksRef.current = [];
      rec.ondataavailable = e => chunksRef.current.push(e.data);
      rec.onstop = async () => {
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' });
        stream.getTracks().forEach(t => t.stop());
        const fd = new FormData(); fd.append('audio', blob, 'audio.webm');
        try {
          const res = await axios.post(`${API_URL}/api/speech-to-text`, fd);
          if (res.data.text) sendMessage(res.data.text);
        } catch (_) { alert('Could not transcribe. Please type instead.'); }
      };
      rec.start(); setIsListening(true);
    } catch (_) { alert('Microphone access denied.'); }
  };

  const stopRecording = () => {
    if (mediaRecRef.current && isListening) {
      mediaRecRef.current.stop(); setIsListening(false);
    }
  };

  // TTS
  const speakText = async (text) => {
    if (!text) return;
    try {
      setIsSpeaking(true);
      const res = await axios.post(
        `${API_URL}/api/text-to-speech`, { text }, { responseType: 'blob' }
      );
      const url = URL.createObjectURL(res.data);
      audioRef.current.src = url;
      await new Promise((resolve) => {
        audioRef.current.onended = () => { setIsSpeaking(false); URL.revokeObjectURL(url); resolve(); };
        audioRef.current.onerror = () => { setIsSpeaking(false); resolve(); };
        audioRef.current.play().catch(() => { setIsSpeaking(false); resolve(); });
      });
    } catch (_) { setIsSpeaking(false); }
  };

  return (
    <div className="screen chat-screen">

      {/* Reminder alert modal */}
      {showModal && (
        <ReminderModal
          reminders={dueReminders}
          onDismiss={handleDismissAll}
        />
      )}

      {/* Patient editor slide-over */}
      {showEditor && (
        <PatientEditor
          patientId={user.patient_id}
          onClose={() => { setShowEditor(false); loadSidebar(); }}
          onDeleted={onLogout}
        />
      )}

      {/* Header */}
      <header className="chat-header">
        <div className="chat-header-left">
          <span className="header-logo">🌸</span>
          <div>
            <h1 className="header-title">CareMate</h1>
            <p className="header-sub">
              Hello, <strong>{user.patient_id}</strong>!
              {' '}<span className="emotion-badge">{EMOTION_EMOJI[lastEmotion] || '😌'}</span>
            </p>
          </div>
        </div>
        <div className="header-actions">
          <button className="btn-edit-profile" onClick={() => setShowEditor(true)}>
            ✏️ My Profile
          </button>
          <button className="btn-logout" onClick={onLogout}>Sign Out</button>
        </div>
      </header>

      <div className="chat-body">
        {/* Messages */}
        <main className="chat-main">
          <div className="messages">
            {messages.length === 0 && (
              <div className="welcome-card">
                <p className="welcome-emoji">👋</p>
                <h2>I'm here to chat with you!</h2>
                <p>Tap the microphone to talk, or type below.</p>
                <p className="welcome-tip">
                  💡 Try saying <em>"Set a daily reminder at 8am to take my medicine"</em>
                </p>
              </div>
            )}
            {messages.map((m, i) => (
              <div key={i} className={`bubble ${m.role}`}>
                <span className="bubble-who">{m.role === 'user' ? 'You' : 'CareMate'}</span>
                <p>{m.content}</p>
              </div>
            ))}
            {isBusy && (
              <div className="bubble assistant typing">
                <span className="bubble-who">CareMate</span>
                <span className="dots"><span /><span /><span /></span>
              </div>
            )}
            {isSpeaking && <div className="speaking-bar">🔊 Speaking…</div>}
            <div ref={endRef} />
          </div>

          {/* Quick actions */}
          <div className="quick-actions">
            {QUICK_ACTIONS.map(q => (
              <button key={q} className="btn-quick"
                onClick={() => sendMessage(q)}
                disabled={isBusy || isListening || isSpeaking}>
                {q}
              </button>
            ))}
          </div>

          {/* Mic + text input */}
          <div className="input-row">
            <button
              className={`btn-mic ${isListening ? 'listening' : ''}`}
              onClick={isListening ? stopRecording : startRecording}
              disabled={isBusy || isSpeaking}
              title={isListening ? 'Stop recording' : 'Start talking'}>
              {isListening ? '⏹' : '🎤'}
            </button>
            <form className="text-form" onSubmit={e => { e.preventDefault(); sendMessage(); }}>
              <input
                type="text"
                value={input}
                onChange={e => setInput(e.target.value)}
                placeholder={isListening ? 'Listening…' : 'Or type here…'}
                disabled={isListening || isBusy || isSpeaking}
              />
              <button type="submit"
                disabled={!input.trim() || isListening || isBusy || isSpeaking}>
                Send
              </button>
            </form>
          </div>
          {isListening && (
            <p className="listening-hint">🔴 Recording — tap ⏹ when done</p>
          )}
        </main>

        {/* Sidebar */}
        <Sidebar reminders={reminders} health={health} safety={safety} />
      </div>
    </div>
  );
}
