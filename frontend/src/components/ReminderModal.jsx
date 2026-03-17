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

export default function ReminderModal({ reminders, onDismiss }) {
  if (!reminders || reminders.length === 0) return null;

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-label="Reminder Alert">
      <div className="modal-card reminder-modal">
        <div className="modal-bell">🔔</div>
        <h2>Reminder Alert!</h2>

        <div className="modal-list">
          {reminders.map((r, i) => (
            <div key={i} className="modal-reminder-item">
              <span className="modal-type-icon">{TYPE_ICON[r.type] || '⏰'}</span>
              <div className="modal-reminder-info">
                <span className="modal-reminder-title">{r.type}</span>
                <span className="modal-reminder-time">⏰ {formatTime(r.time)}</span>
                <span className={`badge ${r.frequency === 'once' ? 'badge-pending' : 'badge-done'}`}>
                  {r.frequency === 'once' ? 'Once' : 'Daily'}
                </span>
              </div>
            </div>
          ))}
        </div>

        <button className="btn-dismiss" onClick={onDismiss}>
          Got It! ✓
        </button>

        <p className="modal-note">
          {reminders.some(r => r.frequency === 'once')
            ? 'One-time reminders will be removed after dismissal.'
            : 'Daily reminders will return tomorrow.'}
        </p>
      </div>
    </div>
  );
}