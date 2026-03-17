import React, { useState } from 'react';
import './App.css';
import LoginScreen    from './components/LoginScreen';
import RegisterScreen from './components/RegisterScreen';
import ChatScreen     from './components/ChatScreen';

export default function App() {
  const [screen, setScreen] = useState('login'); 
  const [user,   setUser]   = useState(null);

  const handleLogin = (u)  => { setUser(u); setScreen('chat'); };
  const handleLogout = ()  => { setUser(null); setScreen('login'); };

  if (screen === 'login')    return <LoginScreen    onLogin={handleLogin} onRegister={() => setScreen('register')} />;
  if (screen === 'register') return <RegisterScreen onLogin={handleLogin} onBack={() => setScreen('login')} />;
  if (screen === 'chat' && user) return <ChatScreen user={user} onLogout={handleLogout} />;
  return <LoginScreen onLogin={handleLogin} onRegister={() => setScreen('register')} />;
}
