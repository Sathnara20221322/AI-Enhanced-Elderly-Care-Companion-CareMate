import React, { useState } from 'react';
import axios from 'axios';

const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:5000';

export default function LoginScreen({ onLogin, onRegister }) {
  const [error,   setError]   = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    const patient_id = new FormData(e.target).get('patient_id').trim().toUpperCase();
    try {
      const res = await axios.post(`${API_URL}/api/login`, { patient_id });
      onLogin({ patient_id: res.data.patient_id });
    } catch (err) {
      setError(err.response?.data?.error || 'Patient ID not found.');
    } finally { setLoading(false); }
  };

  return (
    <div className="screen auth-screen">
      <div className="auth-card">
        <div className="auth-header">
          <span className="auth-icon">🌸</span>
          <h1>CareMate</h1>
          <p>Your warm daily companion</p>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit} className="auth-form">
          <div className="field">
            <label>Patient ID</label>
            <input type="text" name="patient_id" required placeholder="e.g. D1000" autoComplete="off" autoFocus />
            <small>Your ID is on your health profile card.</small>
          </div>
          <button type="submit" className="btn-submit" disabled={loading}>
            {loading ? 'Signing in…' : 'Sign In'}
          </button>
        </form>

        <div className="auth-divider">or</div>
        <button className="btn-register-link" onClick={onRegister}>
          New patient? Create your profile →
        </button>
      </div>
    </div>
  );
}
