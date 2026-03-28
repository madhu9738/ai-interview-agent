import React, { useEffect, useRef, useState } from "react";
import {
  createLocalAudioTrack,
  Room,
  RoomEvent,
  Track,
} from "livekit-client";
import "./App.css";

const TOKEN_SERVER_URL =
  process.env.REACT_APP_TOKEN_SERVER_URL || "http://localhost:8000";
const TRANSCRIPT_POLL_INTERVAL_MS = 1500;
const WAVE_BARS = Array.from({ length: 12 }, (_, index) => index);

function App() {
  const [connected, setConnected] = useState(false);
  const [isConnecting, setIsConnecting] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("Ready to start the voice session");
  const [remoteParticipantCount, setRemoteParticipantCount] = useState(0);
  const [room, setRoom] = useState(null);
  const [transcriptEntries, setTranscriptEntries] = useState([]);
  const [agentAudioEnabled, setAgentAudioEnabled] = useState(true);
  const [agentSpeaking, setAgentSpeaking] = useState(false);
  const [candidateListening, setCandidateListening] = useState(false);
  const [candidateSpeaking, setCandidateSpeaking] = useState(false);
  const audioContainerRef = useRef(null);
  const conversationBodyRef = useRef(null);
  const candidateSpeakingTimeoutRef = useRef(null);
  const agentJoined = remoteParticipantCount > 0;
  const agentJoining = connected && !agentJoined;

  useEffect(() => {
    return () => {
      if (room) {
        room.disconnect();
      }
      if (candidateSpeakingTimeoutRef.current) {
        clearTimeout(candidateSpeakingTimeoutRef.current);
      }
    };
  }, [room]);

  useEffect(() => {
    if (conversationBodyRef.current) {
      conversationBodyRef.current.scrollTop = conversationBodyRef.current.scrollHeight;
    }
  }, [transcriptEntries]);

  useEffect(() => {
    let intervalId;
    let isCancelled = false;

    async function fetchTranscript() {
      try {
        const res = await fetch(`${TOKEN_SERVER_URL}/conversation/latest`);
        if (!res.ok) {
          return;
        }

        const data = await res.json();
        if (isCancelled) {
          return;
        }

        setTranscriptEntries(data.entries || []);

        const latestEntry = (data.entries || [])[data.entries.length - 1];
        if (latestEntry?.speaker === "Candidate") {
          setCandidateSpeaking(true);
          if (candidateSpeakingTimeoutRef.current) {
            clearTimeout(candidateSpeakingTimeoutRef.current);
          }
          candidateSpeakingTimeoutRef.current = setTimeout(() => {
            setCandidateSpeaking(false);
          }, 2200);
        }
      } catch (fetchError) {
        if (!isCancelled) {
          console.error("Transcript polling failed:", fetchError);
        }
      }
    }

    fetchTranscript();
    intervalId = setInterval(fetchTranscript, TRANSCRIPT_POLL_INTERVAL_MS);

    return () => {
      isCancelled = true;
      clearInterval(intervalId);
    };
  }, []);

  async function startCandidate() {
    setIsConnecting(true);
    setError("");
    setStatus("Preparing secure voice session...");

    let nextRoom = null;

    try {
      const res = await fetch(`${TOKEN_SERVER_URL}/get-token`);
      if (!res.ok) {
        throw new Error(`Token request failed with ${res.status}`);
      }

      const data = await res.json();
      nextRoom = new Room();

      nextRoom.on(RoomEvent.ParticipantConnected, () => {
        setRemoteParticipantCount(nextRoom.remoteParticipants.size);
        setStatus(
          nextRoom.remoteParticipants.size
            ? `Voice session live. Alex is preparing a greeting (${nextRoom.remoteParticipants.size} remote participant(s))`
            : "Voice session live. Waiting for Alex to join..."
        );
      });

      nextRoom.on(RoomEvent.ParticipantDisconnected, () => {
        setRemoteParticipantCount(nextRoom.remoteParticipants.size);
        setStatus(
          nextRoom.remoteParticipants.size
            ? `Voice session live. Agent channel available (${nextRoom.remoteParticipants.size} remote participant(s))`
            : "Voice session live. Waiting for Alex to join..."
        );
      });

      nextRoom.on(RoomEvent.TrackSubscribed, (track, publication, participant) => {
        if (track.kind !== Track.Kind.Audio || !audioContainerRef.current) {
          return;
        }

        const audioElement = track.attach();
        audioElement.autoplay = true;
        audioElement.dataset.trackSid = publication.trackSid;
        audioElement.setAttribute("playsinline", "true");
        audioElement.muted = !agentAudioEnabled;
        audioElement.onplaying = () => {
          setAgentSpeaking(true);
          setStatus(`Listening to ${participant.identity}`);
        };
        audioElement.onpause = () => setAgentSpeaking(false);
        audioElement.onended = () => setAgentSpeaking(false);
        audioElement.onemptied = () => setAgentSpeaking(false);
        audioContainerRef.current.appendChild(audioElement);
      });

      nextRoom.on(RoomEvent.TrackUnsubscribed, (track) => {
        track.detach().forEach((element) => element.remove());
      });

      nextRoom.on(RoomEvent.Disconnected, () => {
        setConnected(false);
        setCandidateListening(false);
        setCandidateSpeaking(false);
        setAgentSpeaking(false);
        setRemoteParticipantCount(0);
        setRoom(null);
        setStatus("Candidate disconnected from the voice session");
      });

      setStatus("Connecting candidate to LiveKit...");
      await nextRoom.connect(data.livekit_url || "ws://localhost:7880", data.token);

      setStatus("Enabling candidate microphone...");
      const audioTrack = await createLocalAudioTrack();
      await nextRoom.localParticipant.publishTrack(audioTrack);
      await nextRoom.startAudio();

      setRoom(nextRoom);
      setConnected(true);
      setCandidateListening(true);
      setRemoteParticipantCount(nextRoom.remoteParticipants.size);
      setStatus(
        nextRoom.remoteParticipants.size
          ? `Candidate live. Alex is getting ready to greet you (${nextRoom.remoteParticipants.size} remote participant(s))`
          : "Candidate live. Waiting for Alex to join..."
      );
    } catch (err) {
      if (nextRoom) {
        nextRoom.disconnect();
      }

      console.error("Interview connection failed:", err);
      setConnected(false);
      setCandidateListening(false);
      setCandidateSpeaking(false);
      setStatus("Unable to start the voice session");
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setIsConnecting(false);
    }
  }

  function stopCandidate() {
    if (!room) {
      return;
    }
    room.disconnect();
  }

  function toggleAgentAudio() {
    const nextValue = !agentAudioEnabled;
    setAgentAudioEnabled(nextValue);

    if (!audioContainerRef.current) {
      return;
    }

    audioContainerRef.current.querySelectorAll("audio").forEach((element) => {
      element.muted = !nextValue;
    });
  }

  return (
    <div className="app-shell">
      <main className="console">
        <section className="topbar">
          <div className="brand-block">
            <h1>Voice Agent</h1>
            <p>Simple call view with transcript and room for video later.</p>
          </div>
          <div className="status-badges">
            <span className={`status-chip ${connected ? "live" : ""}`}>
              {connected ? "Session Live" : isConnecting ? "Connecting" : "Standby"}
            </span>
            <span className={`status-chip ${agentJoining ? "pending" : agentJoined ? "live" : ""}`}>
              {agentJoining ? "Alex joining" : agentJoined ? "Alex joined" : "Agent idle"}
            </span>
            <span className="status-chip">Remote: {remoteParticipantCount}</span>
          </div>
        </section>

        <section className="toolbar">
              <div className="button-stack">
                <button
                  className="primary-button"
                  onClick={startCandidate}
                  disabled={connected || isConnecting}
                >
                  {isConnecting ? "Starting..." : "Start Conversation"}
                </button>
                <button
                  className="secondary-button"
                  onClick={stopCandidate}
                  disabled={!connected}
                >
                  Stop Conversation
                </button>
                <button className="secondary-button" onClick={toggleAgentAudio}>
                  {agentAudioEnabled ? "Mute Agent" : "Enable Agent"}
                </button>
              </div>
          <div className="toolbar-status">{status}</div>
        </section>

        <section className="call-layout">
          <div className="stage-column">
            <article className={`stage-card agent ${agentSpeaking ? "active-speaker" : ""}`}>
              <div className="stage-header">
                <div className="participant-profile">
                  <div className="avatar avatar-agent" aria-label="Agent avatar">
                    <span className="avatar-head" />
                    <span className="avatar-body" />
                  </div>
                  <div>
                  <div className="participant-title">Agent</div>
                  <div className="participant-subtitle">
                      {agentSpeaking
                        ? "Speaking"
                        : agentJoining
                          ? "Joining..."
                        : agentJoined
                          ? agentAudioEnabled
                            ? "Joined"
                            : "Muted"
                        : agentAudioEnabled
                          ? "Ready"
                          : "Muted"}
                  </div>
                </div>
              </div>
                <span className={`presence-dot ${agentSpeaking ? "live" : ""}`} />
              </div>

              <div className="stage-placeholder">
                {agentJoining ? (
                  <div className="loader-badge" aria-live="polite">
                    <span className="loader-dot" />
                    <span>Alex is joining the conversation</span>
                  </div>
                ) : null}
                <div className="stage-avatar agent-stage-avatar" aria-label="Agent conversational avatar">
                  <span className="stage-avatar-head" />
                  <span className="stage-avatar-body" />
                  <span className="stage-avatar-ring" />
                </div>
                <div className="wave-row">
                  {WAVE_BARS.map((bar) => (
                    <span
                      key={`agent-${bar}`}
                      className={`wave-line ${agentSpeaking ? "active" : ""}`}
                      style={{ animationDelay: `${bar * 0.06}s` }}
                    />
                  ))}
                </div>
              </div>
            </article>

            <article className={`stage-card candidate ${candidateSpeaking ? "active-speaker" : ""}`}>
              <div className="stage-header">
                <div className="participant-profile">
                  <div className="avatar avatar-candidate">CA</div>
                  <div>
                    <div className="participant-title">Candidate</div>
                    <div className="participant-subtitle">
                      {candidateSpeaking
                        ? "Speaking"
                        : candidateListening
                          ? "Microphone live"
                          : "Awaiting join"}
                    </div>
                  </div>
                </div>
                <span
                  className={`presence-dot ${candidateSpeaking || candidateListening ? "live" : ""}`}
                />
              </div>

              <div className="stage-placeholder">
                <div className="stage-avatar candidate-stage-avatar">CA</div>
                <div className="wave-row">
                  {WAVE_BARS.map((bar) => (
                    <span
                      key={`candidate-${bar}`}
                      className={`wave-line ${candidateSpeaking ? "active" : ""}`}
                      style={{ animationDelay: `${bar * 0.08}s` }}
                    />
                  ))}
                </div>
              </div>
            </article>
          </div>

          <section className="conversation-panel">
            <div className="conversation-header">
              <div>
                <h2>Conversation</h2>
                <p>Live transcript between candidate and agent.</p>
              </div>
            </div>

            <div className="conversation-body" ref={conversationBodyRef}>
              {transcriptEntries.length ? (
                transcriptEntries.slice(-16).map((entry, index) => (
                  <div
                    key={`${entry.timestamp}-${index}`}
                    className={`message ${entry.speaker === "Agent" ? "agent" : "candidate"}`}
                  >
                    <div className="message-meta">
                      <span>{entry.speaker}</span>
                      <span>{entry.timestamp}</span>
                    </div>
                    <div className="message-bubble">{entry.message}</div>
                  </div>
                ))
              ) : (
                <div className="empty-state">
                  Start the candidate channel to begin the conversation.
                </div>
              )}
            </div>
            {error ? (
              <div className="conversation-footer">
                <p className="error-text">Error: {error}</p>
              </div>
            ) : null}
          </section>
        </section>

        <div ref={audioContainerRef} className="hidden-audio" />
      </main>
    </div>
  );
}

export default App;
