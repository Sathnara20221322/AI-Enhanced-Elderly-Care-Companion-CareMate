import React, { useState } from 'react';
import axios from 'axios';

const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:5000';

const REMINDER_TYPES = ['Medication', 'Hydration', 'Exercise', 'Appointment'];
const MOVEMENTS      = ['Walking', 'Sitting', 'Standing', 'Lying', 'No Movement'];
const LOCATIONS      = ['Bedroom', 'Living Room', 'Kitchen', 'Bathroom', 'Garden', 'Other'];

const STEPS = ['Vitals', 'Safety', 'Reminders', 'Review'];

function StepBar({ current }) {
  return (
    <div className="step-bar">
      {STEPS.map((s, i) => (
        <div key={s} className={`step-item ${i === current ? 'active' : i < current ? 'done' : ''}`}>
          <div className="step-circle">{i < current ? '✓' : i + 1}</div>
          <span>{s}</span>
        </div>
      ))}
    </div>
  );
}

export default function RegisterScreen({ onLogin, onBack }) {
  const [step,   setStep]   = useState(0);
  const [error,  setError]  = useState('');
  const [loading,setLoading]= useState(false);

  // Form data
  const [vitals, setVitals] = useState({
    heart_rate: '', systolic: '', diastolic: '', glucose: '', spo2: ''
  });
  const [safety, setSafety] = useState({ movement_activity: 'No Movement', location: 'Bedroom' });
  const [reminders, setReminders] = useState([{ type: 'Medication', time: '08:00' }]);

  // Reminder helpers
  const addReminder = () => {
    if (reminders.length >= 6) return;
    setReminders(prev => [...prev, { type: 'Medication', time: '08:00' }]);
  };
  const removeReminder = (i) => setReminders(prev => prev.filter((_, idx) => idx !== i));
  const updateReminder = (i, field, val) =>
    setReminders(prev => prev.map((r, idx) => idx === i ? { ...r, [field]: val } : r));

  // Step validation
  const validateStep = () => {
    setError('');
    if (step === 0) {
      const { heart_rate, systolic, diastolic, glucose, spo2 } = vitals;
      if (!heart_rate || !systolic || !diastolic || !glucose || !spo2)
        return setError('Please fill in all vitals.'), false;
      if (heart_rate < 20 || heart_rate > 250) return setError('Heart rate seems unrealistic.'), false;
      if (spo2 < 50 || spo2 > 100) return setError('SpO₂ must be between 50–100%.'), false;
    }
    return true;
  };

  const next = () => { if (validateStep()) setStep(s => s + 1); };
  const back = () => { setError(''); setStep(s => s - 1); };

  // Submit
  const handleSubmit = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await axios.post(`${API_URL}/api/register`, {
        ...vitals,
        heart_rate: parseInt(vitals.heart_rate),
        systolic:   parseInt(vitals.systolic),
        diastolic:  parseInt(vitals.diastolic),
        glucose:    parseInt(vitals.glucose),
        spo2:       parseInt(vitals.spo2),
        movement_activity: safety.movement_activity,
        location:          safety.location,
        reminders:  reminders.map(r => ({ type: r.type, time: r.time })),
      });
      onLogin({ patient_id: res.data.patient_id });
    } catch (err) {
      setError(err.response?.data?.error || 'Registration failed. Please try again.');
    } finally { setLoading(false); }
  };

  return (
    <div className="screen auth-screen">
      <div className="auth-card register-card">
        <button className="btn-back" onClick={onBack}>← Back to Sign In</button>

        <div className="auth-header">
          <span className="auth-icon">📋</span>
          <h1>Create Patient Profile</h1>
          <p>Your details will be saved to the health dataset</p>
        </div>

        <StepBar current={step} />

        {error && <div className="alert alert-error">{error}</div>}

        {/* Step 0: Vitals */}
        {step === 0 && (
          <div className="form-step">
            <h3 className="step-title">🫀 Health Vitals</h3>
            <p className="step-desc">Enter your current health readings.</p>

            <div className="field-grid">
              <div className="field">
                <label>Heart Rate <span className="unit">bpm</span></label>
                <input type="number" min="20" max="250" placeholder="e.g. 72"
                  value={vitals.heart_rate}
                  onChange={e => setVitals(v => ({...v, heart_rate: e.target.value}))} />
                <small>Normal: 60–100 bpm</small>
              </div>

              <div className="field">
                <label>SpO₂ <span className="unit">%</span></label>
                <input type="number" min="50" max="100" placeholder="e.g. 98"
                  value={vitals.spo2}
                  onChange={e => setVitals(v => ({...v, spo2: e.target.value}))} />
                <small>Normal: 95–100%</small>
              </div>

              <div className="field">
                <label>Systolic BP <span className="unit">mmHg</span></label>
                <input type="number" min="50" max="250" placeholder="e.g. 120"
                  value={vitals.systolic}
                  onChange={e => setVitals(v => ({...v, systolic: e.target.value}))} />
              </div>

              <div className="field">
                <label>Diastolic BP <span className="unit">mmHg</span></label>
                <input type="number" min="30" max="150" placeholder="e.g. 80"
                  value={vitals.diastolic}
                  onChange={e => setVitals(v => ({...v, diastolic: e.target.value}))} />
                <small>Normal: 90/60 – 140/90 mmHg</small>
              </div>

              <div className="field full-width">
                <label>Glucose Level <span className="unit">mg/dL</span></label>
                <input type="number" min="20" max="600" placeholder="e.g. 95"
                  value={vitals.glucose}
                  onChange={e => setVitals(v => ({...v, glucose: e.target.value}))} />
                <small>Normal: 70–140 mg/dL</small>
              </div>
            </div>
          </div>
        )}

        {/* Step 1: Safety */}
        {step === 1 && (
          <div className="form-step">
            <h3 className="step-title">🛡️ Safety Information</h3>
            <p className="step-desc">Current movement status and location.</p>

            <div className="field">
              <label>Movement Activity</label>
              <select value={safety.movement_activity}
                onChange={e => setSafety(s => ({...s, movement_activity: e.target.value}))}>
                {MOVEMENTS.map(m => <option key={m}>{m}</option>)}
              </select>
            </div>

            <div className="field">
              <label>Current Location</label>
              <select value={safety.location}
                onChange={e => setSafety(s => ({...s, location: e.target.value}))}>
                {LOCATIONS.map(l => <option key={l}>{l}</option>)}
              </select>
            </div>
          </div>
        )}

        {/* Step 2: Reminders */}
        {step === 2 && (
          <div className="form-step">
            <h3 className="step-title">⏰ Daily Reminders</h3>
            <p className="step-desc">Set up to 6 reminders. You can edit these later.</p>

            <div className="reminders-form-list">
              {reminders.map((r, i) => (
                <div className="reminder-form-row" key={i}>
                  <select value={r.type} onChange={e => updateReminder(i, 'type', e.target.value)}>
                    {REMINDER_TYPES.map(t => <option key={t}>{t}</option>)}
                  </select>
                  <input type="time" value={r.time} onChange={e => updateReminder(i, 'time', e.target.value)} />
                  {reminders.length > 1 &&
                    <button type="button" className="btn-remove-rem" onClick={() => removeReminder(i)}>✕</button>
                  }
                </div>
              ))}
            </div>

            {reminders.length < 6 && (
              <button type="button" className="btn-add-rem" onClick={addReminder}>
                + Add Another Reminder
              </button>
            )}
          </div>
        )}

        {/* Step 3: Review */}
        {step === 3 && (
          <div className="form-step">
            <h3 className="step-title">✅ Review Your Profile</h3>
            <p className="step-desc">Check everything before saving to the dataset.</p>

            <div className="review-grid">
              <div className="review-section">
                <h4>🫀 Vitals</h4>
                <p><strong>Heart Rate:</strong> {vitals.heart_rate} bpm</p>
                <p><strong>Blood Pressure:</strong> {vitals.systolic}/{vitals.diastolic} mmHg</p>
                <p><strong>Glucose:</strong> {vitals.glucose} mg/dL</p>
                <p><strong>SpO₂:</strong> {vitals.spo2}%</p>
              </div>
              <div className="review-section">
                <h4>🛡️ Safety</h4>
                <p><strong>Movement:</strong> {safety.movement_activity}</p>
                <p><strong>Location:</strong> {safety.location}</p>
              </div>
              <div className="review-section full-width">
                <h4>⏰ Reminders</h4>
                {reminders.map((r, i) => (
                  <p key={i}><strong>{r.type}</strong> at {r.time}</p>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Navigation */}
        <div className="step-nav">
          {step > 0 && <button className="btn-nav btn-prev" onClick={back}>← Back</button>}
          {step < 3 && <button className="btn-nav btn-next" onClick={next}>Next →</button>}
          {step === 3 && (
            <button className="btn-submit" onClick={handleSubmit} disabled={loading}>
              {loading ? 'Saving to dataset…' : '✓ Create Patient Profile'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
