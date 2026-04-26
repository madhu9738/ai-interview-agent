import React from 'react';
import App from './App';
import DhvaniUI from './components/DhvaniUI';

export default function AppRouter() {
  // Check if path includes dhvani
  const isDhvaniPath = window.location.pathname.includes('dhvani');
  
  if (isDhvaniPath) {
    return <DhvaniUI />;
  }
  
  return <App />;
}
