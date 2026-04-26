import React, { useState, useEffect, useRef } from 'react';
import './DhvaniUI.css';

const DhvaniUI = () => {
  const [journeyState, setJourneyState] = useState(null);
  const [messages, setMessages] = useState([]);
  const [inputValue, setInputValue] = useState('');
  const [journeyId, setJourneyId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [currentPhase, setCurrentPhase] = useState('welcome');
  const [tollDecision, setTollDecision] = useState(null);
  const [restaurantSelection, setRestaurantSelection] = useState(null);
  const [isListening, setIsListening] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const wsRef = useRef(null);
  const messagesEndRef = useRef(null);
  const recognitionRef = useRef(null);
  const synthRef = useRef(null);

  // Auto-scroll to latest message
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  // Initialize voice capabilities
  useEffect(() => {
    // Check if browser supports speech recognition
    if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
      const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
      recognitionRef.current = new SpeechRecognition();
      recognitionRef.current.continuous = false;
      recognitionRef.current.interimResults = false;
      recognitionRef.current.lang = 'en-US';

      recognitionRef.current.onstart = () => {
        setIsListening(true);
      };

      recognitionRef.current.onresult = (event) => {
        const transcript = event.results[0][0].transcript;
        setInputValue(transcript);
        handleSendMessage(transcript);
      };

      recognitionRef.current.onend = () => {
        setIsListening(false);
      };

      recognitionRef.current.onerror = (error) => {
        console.error('Speech recognition error:', error);
        setIsListening(false);
      };

      setVoiceEnabled(true);
    }

    // Initialize speech synthesis
    if ('speechSynthesis' in window) {
      synthRef.current = window.speechSynthesis;
    }

    return () => {
      if (recognitionRef.current) {
        recognitionRef.current.stop();
      }
      if (synthRef.current) {
        synthRef.current.cancel();
      }
    };
  }, []);

  // Connect to WebSocket
  useEffect(() => {
    if (journeyId) {
      const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const wsUrl = `${wsProtocol}//localhost:8000/ws/${journeyId}`;
      
      wsRef.current = new WebSocket(wsUrl);
      
      wsRef.current.onmessage = (event) => {
        const data = JSON.parse(event.data);
        setMessages(prev => [...prev, {
          type: 'assistant',
          text: data.message,
          timestamp: new Date()
        }]);
      };

      wsRef.current.onerror = (error) => {
        console.error('WebSocket error:', error);
      };

      return () => {
        if (wsRef.current) {
          wsRef.current.close();
        }
      };
    }
  }, [journeyId]);

  // Start a new journey
  const startJourney = async () => {
    setLoading(true);
    try {
      console.log('Starting journey...');
      const response = await fetch('http://localhost:8000/api/dhvani/journey/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          family_name: 'Kumar',
          number_of_passengers: 4,
          vehicle_type: 'SUV'
        })
      });
      
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }
      
      const data = await response.json();
      console.log('Journey started:', data);
      
      setJourneyId(data.journey_id);
      setJourneyState(data.state);
      setCurrentPhase('destination');
      setMessages([{
        type: 'assistant',
        text: `Hello! I'm Dhvani, your AI companion. I see you're planning a trip from Chennai to Bangalore with 4 passengers in an SUV. Where would you like to start?`,
        timestamp: new Date()
      }]);
    } catch (error) {
      console.error('Error starting journey:', error);
      setMessages(prev => [...prev, {
        type: 'system',
        text: `Error starting journey: ${error.message}. Make sure backend is running on port 8000.`,
        timestamp: new Date()
      }]);
    } finally {
      setLoading(false);
    }
  };

  // Voice functions
  const startListening = () => {
    if (recognitionRef.current && !isListening) {
      recognitionRef.current.start();
    }
  };

  const stopListening = () => {
    if (recognitionRef.current && isListening) {
      recognitionRef.current.stop();
    }
  };

  const speakText = (text) => {
    if (synthRef.current && text) {
      setIsSpeaking(true);
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.rate = 0.9;
      utterance.pitch = 1;
      utterance.volume = 0.8;

      utterance.onend = () => {
        setIsSpeaking(false);
      };

      utterance.onerror = () => {
        setIsSpeaking(false);
      };

      synthRef.current.speak(utterance);
    }
  };

  // Send message
  const handleSendMessage = async (messageText = null) => {
    const textToSend = messageText || inputValue.trim();
    if (!textToSend || !journeyId) return;

    setInputValue('');
    setMessages(prev => [...prev, {
      type: 'user',
      text: textToSend,
      timestamp: new Date()
    }]);
    setLoading(true);

    try {
      const endpoint = currentPhase === 'destination' 
        ? `/journey/${journeyId}/destination`
        : `/journey/${journeyId}/conversation`;

      const response = await fetch(`http://localhost:8000/api/dhvani${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          destination: textToSend,
          message: textToSend
        })
      });

      const data = await response.json();
      setJourneyState(data.state);
      setCurrentPhase(data.current_phase);

      setMessages(prev => [...prev, {
        type: 'assistant',
        text: data.response || data.message,
        timestamp: new Date()
      }]);

      // Speak the response if voice is enabled
      if (voiceEnabled && (data.response || data.message)) {
        speakText(data.response || data.message);
      }
    } catch (error) {
      console.error('Error sending message:', error);
    } finally {
      setLoading(false);
    }
  };

  // Handle toll decision
  const handleTollDecision = async (decision) => {
    if (!journeyId) return;
    
    try {
      const response = await fetch(`http://localhost:8000/api/dhvani/journey/${journeyId}/toll-check`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision })
      });

      const data = await response.json();
      setJourneyState(data.state);
      setMessages(prev => [...prev, {
        type: 'assistant',
        text: data.response,
        timestamp: new Date()
      }]);
      setTollDecision(null);
    } catch (error) {
      console.error('Error handling toll:', error);
    }
  };

  // Handle restaurant selection
  const handleRestaurantSelection = async (restaurantName) => {
    if (!journeyId) return;

    try {
      const response = await fetch(`http://localhost:8000/api/dhvani/journey/${journeyId}/lunch-suggestion`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ restaurant: restaurantName })
      });

      const data = await response.json();
      setJourneyState(data.state);
      setMessages(prev => [...prev, {
        type: 'assistant',
        text: data.response,
        timestamp: new Date()
      }]);
      setRestaurantSelection(null);
    } catch (error) {
      console.error('Error selecting restaurant:', error);
    }
  };

  if (!journeyId) {
    return (
      <div className="dhvani-container welcome-screen">
        <div className="welcome-content">
          <h1>🚗 Dhvani</h1>
          <p className="subtitle">Your AI Driver Companion</p>
          <p className="description">Experience an intelligent journey from Chennai to Bangalore</p>
          <button 
            className="start-button" 
            onClick={startJourney}
            disabled={loading}
          >
            {loading ? 'Starting...' : 'Start Your Journey'}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="dhvani-container active">
      <div className="dhvani-header">
        <h2>🚗 Dhvani Journey</h2>
        <div className="phase-indicator" style={{
          backgroundColor: currentPhase === 'welcome' ? '#9333ea' :
                          currentPhase === 'destination' ? '#0ea5e9' :
                          currentPhase === 'vehicle_check' ? '#f59e0b' :
                          currentPhase === 'toll' ? '#ef4444' :
                          currentPhase === 'lunch' ? '#8b5cf6' :
                          currentPhase === 'weather' ? '#06b6d4' :
                          '#10b981'
        }}>
          {currentPhase.replace(/_/g, ' ').toUpperCase()}
        </div>
      </div>

      {journeyState && (
        <div className="journey-stats">
          <div className="stat">
            <span className="stat-label">Distance</span>
            <span className="stat-value">{journeyState.distance_traveled_km.toFixed(1)} km</span>
          </div>
          <div className="stat">
            <span className="stat-label">Battery</span>
            <div className="battery-bar">
              <div className="battery-fill" style={{
                width: `${journeyState.battery_level}%`,
                backgroundColor: journeyState.battery_level > 50 ? '#10b981' : 
                                journeyState.battery_level > 20 ? '#f59e0b' : '#ef4444'
              }}></div>
            </div>
            <span className="stat-value">{journeyState.battery_level.toFixed(0)}%</span>
          </div>
          <div className="stat">
            <span className="stat-label">Wallet</span>
            <span className="stat-value">₹{journeyState.toll_wallet_balance.toFixed(0)}</span>
          </div>
          <div className="stat">
            <span className="stat-label">Temp</span>
            <span className="stat-value">{journeyState.vehicle_state.temperature}°C</span>
          </div>
        </div>
      )}

      {journeyState?.vehicle_state?.issues?.length > 0 && (
        <div className="vehicle-alerts">
          <h4>⚠️ Vehicle Issues</h4>
          <ul>
            {journeyState.vehicle_state.issues.map((issue, idx) => (
              <li key={idx}>{issue}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="messages-container">
        {messages.map((msg, idx) => (
          <div key={idx} className={`message message-${msg.type}`}>
            <div className="message-content">{msg.text}</div>
            <div className="message-time">
              {msg.timestamp.toLocaleTimeString()}
            </div>
          </div>
        ))}
        <div ref={messagesEndRef} />
      </div>

      {tollDecision === null && currentPhase === 'toll' && (
        <div className="action-buttons">
          <button onClick={() => handleTollDecision('pay')}>Pay Toll</button>
          <button onClick={() => handleTollDecision('skip')}>Skip Toll</button>
        </div>
      )}

      {restaurantSelection === null && currentPhase === 'lunch' && (
        <div className="action-buttons">
          <button onClick={() => handleRestaurantSelection('Indigo Restaurant')}>Indigo Restaurant</button>
          <button onClick={() => handleRestaurantSelection('Taj Cafe')}>Taj Cafe</button>
          <button onClick={() => handleRestaurantSelection('South Indian Kitchen')}>South Indian Kitchen</button>
        </div>
      )}

      <div className="input-area">
        <input
          type="text"
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
          onKeyPress={(e) => e.key === 'Enter' && handleSendMessage()}
          placeholder="Type your response..."
          disabled={loading}
        />
        <div className="input-controls">
          <button 
            className={`voice-toggle ${voiceEnabled ? 'active' : ''}`}
            onClick={() => setVoiceEnabled(!voiceEnabled)}
            title={voiceEnabled ? 'Disable Voice' : 'Enable Voice'}
          >
            {voiceEnabled ? '🔊' : '🔇'}
          </button>
          <button 
            className={`voice-input ${isListening ? 'listening' : ''}`}
            onClick={isListening ? stopListening : startListening}
            disabled={!voiceEnabled || loading}
            title={isListening ? 'Stop Listening' : 'Start Voice Input'}
          >
            {isListening ? '🎤' : '🎙️'}
          </button>
          <button 
            onClick={handleSendMessage} 
            disabled={loading || !inputValue.trim()}
          >
            {loading ? '...' : 'Send'}
          </button>
        </div>
      </div>
    </div>
  );
};

export default DhvaniUI;
