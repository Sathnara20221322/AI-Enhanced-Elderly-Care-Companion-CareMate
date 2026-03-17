import React, { useState, useEffect } from 'react';
import axios from 'axios';

const API_URL        = process.env.REACT_APP_API_URL || 'http://localhost:5000';
const REMINDER_TYPES = ['Medication', 'Hydration', 'Exercise', 'Appointment'];
const FREQUENCIES    = ['once', 'daily'];
const MOVEMENTS      = ['Walking', 'Sitting', 'Standing', 'Lying', 'No Movement'];
const LOCATIONS      = ['Bedroom', 'Living Room', 'Kitchen', 'Bathroom', 'Garden', 'Other'];

export default function PatientEditor({ patientId, onDeleted, onClose }) {
  const [loading,   setLoading]   = useState(true);
  const [saving,    setSaving]    = useState(false);
  const [tab,       setTab]       = useState('health');
  const [msg,       setMsg]       = useState('');
  const [err,       setErr]       = useState('');
  const [health,    setHealth]    = useState({});
  const [safety,    setSafety]    = useState({});
  const [reminders, setReminders] = useState([]);

  useEffect(() => { load(); }, []); 

  /* Load data via /vitals endpoint which pre-parses BP/SpO2 */
  const load = async () => {
    setLoading(true); setErr('');
    try {
      const [vr, rr] = await Promise.all([
        axios.get(`${API_URL}/api/patient/${patientId}/vitals`),
        axios.get(`${API_URL}/api/patient/${patientId}`),
      ]);

      const v = vr.data;
      setHealth(v.health  || {});
      setSafety(v.safety  || { movement_activity: 'No Movement', location: 'Bedroom' });

      setReminders((rr.data.reminders || []).map(r => ({
        type     : r['Reminder Type']   || 'Medication',
        time     : (r['Scheduled Time'] || '08:00:00').slice(0, 5),
        frequency: (r['Frequency']      || 'daily').toLowerCase(),
      })));
    } catch (e) {
      setErr('Could not load patient record. Is the backend running?');
    } finally { setLoading(false); }
  };

  const flash    = m => { setMsg(m); setErr(''); setTimeout(() => setMsg(''), 3000); };
  const flashErr = m => { setErr(m); setMsg(''); };

  /* Validate all health fields are filled */
  const validateHealth = () => {
    const required = ['heart_rate','systolic','diastolic','glucose','spo2'];
    const empty    = required.filter(k => !String(health[k] ?? '').trim());
    if (empty.length) {
      flashErr(`Please fill in: ${empty.map(k => k.replace('_',' ')).join(', ')}`);
      return false;
    }
    return true;
  };

  const saveHealth = async () => {
    if (!validateHealth()) return;
    setSaving(true);
    try {
      await axios.put(`${API_URL}/api/patient/${patientId}/health`, {
        heart_rate: Number(health.heart_rate),
        systolic  : Number(health.systolic),
        diastolic : Number(health.diastolic),
        glucose   : Number(health.glucose),
        spo2      : Number(health.spo2),
      });
      flash('✓ Health record saved to CSV.');
      load();
    } catch (e) { flashErr(e.response?.data?.error || 'Update failed. Check all fields are filled.'); }
    finally { setSaving(false); }
  };

  const saveSafety = async () => {
    setSaving(true);
    try {
      await axios.put(`${API_URL}/api/patient/${patientId}/safety`, safety);
      flash('✓ Safety record saved to CSV.');
    } catch (e) { flashErr(e.response?.data?.error || 'Update failed.'); }
    finally { setSaving(false); }
  };

  const saveReminders = async () => {
    setSaving(true);
    try {
      await axios.put(`${API_URL}/api/patient/${patientId}/reminders`, { reminders });
      flash('✓ Reminders saved to CSV.');
      load();
    } catch (e) { flashErr(e.response?.data?.error || 'Update failed.'); }
    finally { setSaving(false); }
  };

  const deletePatient = async () => {
    if (!window.confirm(
      `Permanently delete ${patientId} from ALL CSV files?\n\nThis cannot be undone.`
    )) return;
    try {
      await axios.delete(`${API_URL}/api/patient/${patientId}`);
      onDeleted();
    } catch (e) { flashErr(e.response?.data?.error || 'Delete failed.'); }
  };

  const addReminder    = () => {
    if (reminders.length >= 8) return;
    setReminders(p => [...p, { type: 'Medication', time: '08:00', frequency: 'daily' }]);
  };
  const removeReminder = i => setReminders(p => p.filter((_, idx) => idx !== i));
  const updateRem      = (i, field, val) =>
    setReminders(p => p.map((r, idx) => idx === i ? { ...r, [field]: val } : r));

  if (loading) return (
    <div className="editor-overlay">
      <div className="editor-panel" style={{ justifyContent: 'center', alignItems: 'center' }}>
        <p style={{ padding: '2rem', color: 'var(--text-muted)' }}>Loading patient record…</p>
      </div>
    </div>
  );

  return (
    <div className="editor-overlay" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="editor-panel">

        {/* Header */}
        <div className="editor-header">
          <div>
            <h2>📋 Patient {patientId}</h2>
            <p>Edit records — changes save directly to CSV files</p>
          </div>
          <button className="editor-close" onClick={onClose}>✕</button>
        </div>

        {msg && <div className="alert alert-success">{msg}</div>}
        {err && <div className="alert alert-error">{err}</div>}

        {/* Tabs */}
        <div className="editor-tabs">
          {[
            { key: 'health',    label: '🫀 Health'     },
            { key: 'safety',    label: '🛡️ Safety'     },
            { key: 'reminders', label: '⏰ Reminders'  },
            { key: 'danger',    label: '🗑️ Delete'     },
          ].map(t => (
            <button key={t.key}
              className={`editor-tab ${tab === t.key ? 'active' : ''} ${t.key === 'danger' ? 'danger-tab' : ''}`}
              onClick={() => { setTab(t.key); setErr(''); setMsg(''); }}>
              {t.label}
            </button>
          ))}
        </div>

        {/* HEALTH TAB */}
        {tab === 'health' && (
          <div className="editor-body">
            <div className="field-grid">
              {[
                { label: 'Heart Rate',   unit: 'bpm',   key: 'heart_rate', min: 20,  max: 250, hint: 'Normal: 60–100' },
                { label: 'SpO₂',         unit: '%',     key: 'spo2',       min: 50,  max: 100, hint: 'Normal: 95–100%' },
                { label: 'Systolic BP',  unit: 'mmHg',  key: 'systolic',   min: 50,  max: 250, hint: 'Normal: 90–140' },
                { label: 'Diastolic BP', unit: 'mmHg',  key: 'diastolic',  min: 30,  max: 150, hint: 'Normal: 60–90' },
                { label: 'Glucose',      unit: 'mg/dL', key: 'glucose',    min: 20,  max: 600, hint: 'Normal: 70–140', full: true },
              ].map(f => (
                <div className={`field ${f.full ? 'full-width' : ''}`} key={f.key}>
                  <label>{f.label} <span className="unit">{f.unit}</span></label>
                  <input
                    type="number" min={f.min} max={f.max}
                    value={health[f.key] ?? ''}
                    placeholder={`Enter ${f.label.toLowerCase()}`}
                    onChange={e => setHealth(h => ({ ...h, [f.key]: e.target.value }))}
                  />
                  <small>{f.hint}</small>
                </div>
              ))}
            </div>
            <button className="btn-save-section" onClick={saveHealth} disabled={saving}>
              {saving ? 'Saving…' : 'Save Health Record'}
            </button>
          </div>
        )}

        {/* SAFETY TAB */}
        {tab === 'safety' && (
          <div className="editor-body">
            <div className="field">
              <label>Movement Activity</label>
              <select value={safety.movement_activity || 'No Movement'}
                onChange={e => setSafety(s => ({ ...s, movement_activity: e.target.value }))}>
                {MOVEMENTS.map(m => <option key={m}>{m}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Current Location</label>
              <select value={safety.location || 'Bedroom'}
                onChange={e => setSafety(s => ({ ...s, location: e.target.value }))}>
                {LOCATIONS.map(l => <option key={l}>{l}</option>)}
              </select>
            </div>
            <button className="btn-save-section" onClick={saveSafety} disabled={saving}>
              {saving ? 'Saving…' : 'Save Safety Record'}
            </button>
          </div>
        )}

        {/* REMINDERS TAB */}
        {tab === 'reminders' && (
          <div className="editor-body">
            <p className="rem-editor-tip">
              💡 <strong>Once</strong> = fires one time then disappears. &nbsp;
              <strong>Daily</strong> = repeats every day.
            </p>
            <div className="reminders-form-list">
              {reminders.length === 0 && (
                <p className="empty-state">No reminders yet. Add one below.</p>
              )}
              {reminders.map((r, i) => (
                <div className="reminder-form-row" key={i}>
                  {/* Type */}
                  <select value={r.type}
                    onChange={e => updateRem(i, 'type', e.target.value)}>
                    {REMINDER_TYPES.map(t => <option key={t}>{t}</option>)}
                  </select>

                  {/* Time */}
                  <input type="time" value={r.time}
                    onChange={e => updateRem(i, 'time', e.target.value)} />

                  {/* Frequency toggle */}
                  <div className="freq-toggle">
                    {FREQUENCIES.map(f => (
                      <button
                        key={f}
                        type="button"
                        className={`freq-btn ${r.frequency === f ? 'active' : ''}`}
                        onClick={() => updateRem(i, 'frequency', f)}>
                        {f === 'once' ? '1× Once' : '🔁 Daily'}
                      </button>
                    ))}
                  </div>

                  <button type="button" className="btn-remove-rem"
                    onClick={() => removeReminder(i)}>✕</button>
                </div>
              ))}
            </div>

            {reminders.length < 8 && (
              <button type="button" className="btn-add-rem" onClick={addReminder}>
                + Add Reminder
              </button>
            )}

            <button className="btn-save-section" onClick={saveReminders} disabled={saving}>
              {saving ? 'Saving…' : 'Save Reminders'}
            </button>
          </div>
        )}

        {/* DANGER TAB */}
        {tab === 'danger' && (
          <div className="editor-body danger-zone">
            <div className="danger-warning">
              <p>⚠️ <strong>Danger Zone</strong></p>
              <p>Deleting this patient permanently removes their rows from:</p>
              <ul>
                <li>health_monitoring.csv</li>
                <li>safety_monitoring.csv</li>
                <li>daily_reminder.csv</li>
              </ul>
              <p>Cara AI will lose all records for <strong>{patientId}</strong>.</p>
            </div>
            <button className="btn-delete-patient" onClick={deletePatient}>
              🗑️ Delete Patient {patientId}
            </button>
          </div>
        )}

      </div>
    </div>
  );
}
