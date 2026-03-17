import React from 'react';

function formatTime(t) {
  if (!t) return '';
  const parts = (t || '').split(':');
  const h = parseInt(parts[0]); const m = parts[1] || '00';
  return `${h % 12 || 12}:${m} ${h >= 12 ? 'PM' : 'AM'}`;
}

const TYPE_ICON = {
  Medication: '💊', Hydration: '💧', Exercise: '🚶', Appointment: '📅',
};

function ReminderItem({ reminder }) {
  return (
    <li className="side-item">
      <span className="rem-type-icon">{TYPE_ICON[reminder.type] || '⏰'}</span>
      <div className="side-item-info">
        <strong>{reminder.type}</strong>
        <span className="side-meta">⏰ {formatTime(reminder.time)}</span>
      </div>
      <span className={`badge ${reminder.frequency === 'once' ? 'badge-once' : 'badge-daily'}`}>
        {reminder.frequency === 'once' ? 'Once' : 'Daily'}
      </span>
    </li>
  );
}

function HealthRow({ label, value, alert }) {
  return (
    <li className={`side-item ${alert ? 'alert-row' : ''}`}>
      <div className="side-item-info">
        <span className="side-meta">{label}</span>
        <strong>
          {value}
          {alert && <span className="badge badge-alert"> ⚠ Alert</span>}
        </strong>
      </div>
    </li>
  );
}

export default function Sidebar({ reminders, health, safety }) {
  const reminderList = reminders?.reminders || [];

  return (
    <aside className="sidebar">

      {/* REMINDERS */}
      <section className="sidebar-section">
        <h3 className="sidebar-heading">
          📅 Today's Reminders
          {reminderList.length > 0 &&
            <span className="rem-count">{reminderList.length}</span>
          }
        </h3>

        {reminderList.length === 0
          ? <p className="empty-state">
              No pending reminders.<br />
              <small>Say <em>"Set a reminder at 8am to take medicine"</em></small>
            </p>
          : <ul className="side-list">
              {reminderList.map((r, i) => (
                <ReminderItem key={i} reminder={r} />
              ))}
            </ul>
        }
      </section>

      {/* HEALTH */}
      <section className="sidebar-section">
        <h3 className="sidebar-heading">❤️ Health Monitor</h3>
        {!health || !health.heart_rate
          ? <p className="empty-state">No health data on file.</p>
          : <ul className="side-list">
              <HealthRow label="Heart Rate"     value={`${health.heart_rate} bpm`}       alert={health.heart_rate_alert} />
              <HealthRow label="Blood Pressure" value={health.blood_pressure}             alert={health.bp_alert} />
              <HealthRow label="Glucose"        value={`${health.glucose_level} mg/dL`}  alert={health.glucose_alert} />
              <HealthRow label="SpO₂"           value={`${health.oxygen_saturation}%`}   alert={health.spo2_alert} />
            </ul>
        }
      </section>

      {/* SAFETY */}
      {safety && safety.movement_activity && (
        <section className="sidebar-section">
          <h3 className="sidebar-heading">🛡️ Safety</h3>
          <ul className="side-list">
            <li className="side-item">
              <div className="side-item-info">
                <span className="side-meta">Movement</span>
                <strong>{safety.movement_activity}</strong>
              </div>
            </li>
            <li className={`side-item ${safety.fall_detected ? 'alert-row' : ''}`}>
              <div className="side-item-info">
                <span className="side-meta">Fall Detected</span>
                <strong>
                  {safety.fall_detected
                    ? <span className="badge badge-alert">⚠ Yes</span>
                    : 'No'}
                </strong>
              </div>
            </li>
            <li className="side-item">
              <div className="side-item-info">
                <span className="side-meta">Location</span>
                <strong>{safety.location}</strong>
              </div>
            </li>
          </ul>
        </section>
      )}

    </aside>
  );
}