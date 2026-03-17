import React from 'react';

export default function HomeScreen({ onNavigate }) {
  return (
    <div className="screen home-screen">
      <div className="home-glow" />

      <div className="home-container">
        <div className="home-header">
          <div className="logo-wrap">
            <span className="logo-icon">🌸</span>
            <h1 className="logo-title">CareMate</h1>
          </div>
          <p className="logo-sub">Your warm daily companion</p>
        </div>

        <div className="home-cta">
          <button className="btn-cta btn-primary" onClick={() => onNavigate('login')}>
            Sign In
          </button>
          <button className="btn-cta btn-secondary" onClick={() => onNavigate('register')}>
            Create Account
          </button>
        </div>

        <div className="feature-grid">
          {[
            { icon: '💬', title: 'Friendly Conversations', desc: 'Chat anytime about anything that matters to you' },
            { icon: '⏰', title: 'Smart Reminders',        desc: 'Medication, water, appointments — never forget' },
            { icon: '❤️', title: 'Knows Your Favourites',  desc: 'Remembers your preferences and routines' },
          ].map(f => (
            <div className="feature-card" key={f.title}>
              <span className="feature-icon">{f.icon}</span>
              <h3>{f.title}</h3>
              <p>{f.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
