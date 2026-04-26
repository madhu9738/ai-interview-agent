import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  createLocalAudioTrack,
  Room,
  RoomEvent,
  Track,
} from "livekit-client";
import "./App.css";

let TOKEN_SERVER_URL =
  process.env.REACT_APP_TOKEN_SERVER_URL || "http://localhost:8000";
const AGENT_MODE = process.env.REACT_APP_AGENT_MODE || "general";
const AGENT_DISPLAY_NAME = process.env.REACT_APP_AGENT_NAME || "Alex";
const IS_TECHNICAL_MODE = AGENT_MODE === "technical" || AGENT_MODE === "coding";
const PAGE_TITLE = AGENT_MODE === "coding" ? "Coding Interview Agent" : IS_TECHNICAL_MODE ? "Technical Interview Agent" : "Voice Agent";
const PAGE_SUBTITLE = AGENT_MODE === "coding"
  ? "Live coding environment and technical discussion with AI."
  : IS_TECHNICAL_MODE
  ? "Structured interviewer-led technical interview with live transcript."
  : "Simple call view with transcript and room for video later.";
const START_BUTTON_LABEL = IS_TECHNICAL_MODE ? "Start Interview" : "Start Conversation";
const STOP_BUTTON_LABEL = IS_TECHNICAL_MODE ? "Stop Interview" : "Stop Conversation";
const CONVERSATION_TITLE = IS_TECHNICAL_MODE ? "Interview Transcript" : "Conversation";
const CONVERSATION_SUBTITLE = IS_TECHNICAL_MODE
  ? "Live transcript between candidate and interviewer."
  : "Live transcript between candidate and agent.";
const AGENT_TILE_TITLE = IS_TECHNICAL_MODE ? "Interviewer" : "Agent";
const TOGGLE_AGENT_AUDIO_LABEL = IS_TECHNICAL_MODE
  ? { on: "Mute Interviewer", off: "Enable Interviewer" }
  : { on: "Mute Agent", off: "Enable Agent" };
const TOGGLE_CANDIDATE_AUDIO_LABEL = { on: "Mute Candidate", off: "Enable Candidate" };
const VIEW_INTERVIEW = "interview";
const VIEW_CODING = "coding";
const VIEW_EVALUATION = "evaluation";
const VIEW_WELCOME = "welcome";
const ENABLE_INTERVIEW_TEST_MODE = false;
const TRANSCRIPT_POLL_INTERVAL_MS = 800;
const PROCTORING_POLL_INTERVAL_MS = 1800;
const MEDIAPIPE_VERSION = "0.10.3";
const FACE_LANDMARKER_MODEL_URL =
  "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";
const OBJECT_DETECTOR_MODEL_URL =
  "https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/float16/1/efficientdet_lite0.tflite";
const INTERVIEW_STAGE_LABELS = {
  opening: "Opening",
  background: "Background",
  technical_depth: "Technical Depth",
  coding_intro: "Coding Intro",
  coding_active: "Coding Active",
  coding_review: "Coding Review",
  post_coding_followup: "Post-Coding Follow-up",
  behavioral: "Behavioral",
  mandatory_handover: "Mandatory Handover",
  closing: "Closing",
};
const CODING_TRIGGER_KEYWORDS = [
  "coding exercise",
  "coding problem",
  "let's move to the coding round",
  "let's move to coding",
  "open the coding lab",
  "first non-repeating character",
];
const INTERVIEW_TEST_PRESETS = [
  { id: "disabled", label: "Full flow", startStage: "", endStage: "" },
  { id: "opening", label: "Opening only", startStage: "opening", endStage: "opening" },
  { id: "background", label: "Background only", startStage: "background", endStage: "background" },
  { id: "technical", label: "Technical only", startStage: "technical_depth", endStage: "technical_depth" },
  { id: "coding", label: "Coding segment", startStage: "coding_intro", endStage: "post_coding_followup" },
  { id: "behavioral", label: "Behavioral only", startStage: "behavioral", endStage: "behavioral" },
  { id: "mandatory", label: "Mandatory layer", startStage: "mandatory_handover", endStage: "mandatory_handover" },
  { id: "closing", label: "Closing only", startStage: "closing", endStage: "closing" },
];
const WAVE_BARS = Array.from({ length: 12 }, (_, index) => index);
const COMPANY_LOGO_URL = process.env.REACT_APP_COMPANY_LOGO_URL || "";

function looksAwayFromCamera(landmarks) {
  if (!landmarks || landmarks.length < 264) {
    return false;
  }

  const leftEye = landmarks[33];
  const rightEye = landmarks[263];
  const noseTip = landmarks[1];

  if (!leftEye || !rightEye || !noseTip) {
    return false;
  }

  const eyeCenterX = (leftEye.x + rightEye.x) / 2;
  const eyeDistance = Math.abs(rightEye.x - leftEye.x);
  if (eyeDistance < 0.01) {
    return false;
  }

  return Math.abs(noseTip.x - eyeCenterX) / eyeDistance > 0.38;
}

function normalizeDetectorLabel(category) {
  return (category?.categoryName || category?.displayName || "").toLowerCase();
}

function extractCandidateName(entries) {
  for (const entry of entries || []) {
    if (entry?.speaker !== "Candidate") {
      continue;
    }
    const text = String(entry.message || "");
    const match = text.match(
      /\b(?:my name is|this is|i am|i'm)\s+([A-Za-z][a-zA-Z'-]{1,})(?:\s+[A-Za-z][a-zA-Z'-]{1,})?/i
    );
    if (match?.[1]) {
      const rawName = match[1].trim();
      return rawName.charAt(0).toUpperCase() + rawName.slice(1).toLowerCase();
    }
  }
  return "Candidate";
}


function loadMediaPipeVisionBundle() {
  if (window.vision?.FilesetResolver) {
    return Promise.resolve(window.vision);
  }

  if (window.__mediapipeVisionPromise) {
    return window.__mediapipeVisionPromise;
  }

  window.__mediapipeVisionPromise = new Promise((resolve, reject) => {
    const existingScript = document.querySelector("script[data-mediapipe-vision='true']");
    if (existingScript) {
      existingScript.addEventListener("load", () => resolve(window.vision));
      existingScript.addEventListener("error", reject);
      return;
    }

    const script = document.createElement("script");
    script.src = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${MEDIAPIPE_VERSION}/vision_bundle.js`;
    script.async = true;
    script.dataset.mediapipeVision = "true";
    script.onload = () => resolve(window.vision);
    script.onerror = () => reject(new Error("Unable to load MediaPipe vision bundle."));
    document.body.appendChild(script);
  });

  return window.__mediapipeVisionPromise;
}

function App() {
  const [userName, setUserName] = useState("");
  const [userRole, setUserRole] = useState("candidate");
  const [participants, setParticipants] = useState([]);
  const [connected, setConnected] = useState(false);
  const [isConnecting, setIsConnecting] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("Ready to start the voice session");
  const [remoteParticipantCount, setRemoteParticipantCount] = useState(0);
  const [room, setRoom] = useState(null);
  const [transcriptEntries, setTranscriptEntries] = useState([]);
  const transcriptEntriesRef = useRef([]);

  useEffect(() => {
      transcriptEntriesRef.current = transcriptEntries;
  }, [transcriptEntries]);
  const [agentAudioEnabled, setAgentAudioEnabled] = useState(true);
  const [agentSpeaking, setAgentSpeaking] = useState(false);
  const [agentThinking, setAgentThinking] = useState(false);
  const [candidateListening, setCandidateListening] = useState(false);
  const [candidateSpeaking, setCandidateSpeaking] = useState(false);
  const [activeView, setActiveView] = useState(VIEW_WELCOME);
  const [codingPrompt, setCodingPrompt] = useState("");
  const [codingLanguage, setCodingLanguage] = useState("python");
  const [codingCode, setCodingCode] = useState("");
  const [codingNotes, setCodingNotes] = useState("");
  const [codingTestInput, setCodingTestInput] = useState("");
  const [codingExpectedOutput, setCodingExpectedOutput] = useState("");
  const [codingEvaluation, setCodingEvaluation] = useState("");
  const [codingFollowUps, setCodingFollowUps] = useState([]);
  const [codingDiscussionDraft, setCodingDiscussionDraft] = useState("");
  const [codingError, setCodingError] = useState("");
  const [showExpectedOutput, setShowExpectedOutput] = useState(false);
  const [codingMuted, setCodingMuted] = useState(false);   // true = agent is muted (Start clicked)
  const [codingSubmitted, setCodingSubmitted] = useState(false); // true = Submit clicked
  const [isEvaluatingCode, setIsEvaluatingCode] = useState(false);
  const [isSendingDiscussion, setIsSendingDiscussion] = useState(false);
  const [codingRoundStarted, setCodingRoundStarted] = useState(false);
  const [evaluationArtifacts, setEvaluationArtifacts] = useState(null);
  const [evaluationReport, setEvaluationReport] = useState(null);
  const [evaluationError, setEvaluationError] = useState("");
  const [isGeneratingEvaluation, setIsGeneratingEvaluation] = useState(false);
  const [candidateSnapshot, setCandidateSnapshot] = useState("");
  const [interviewStatus, setInterviewStatus] = useState({
    available: false,
    started_at: 0,
    elapsed_minutes: 0,
    current_stage: "",
    upcoming_stage: "",
    coding_round_started: false,
    coding_completed: false,
    coding_review_completed: false,
    mandatory_covered: 0,
    mandatory_total: 0,
    mandatory_questions: [],
    mandatory_handover_started: false,
    stage_order: [],
    readiness_score: 0,
    readiness_threshold: 1,
    planner_objective: "",
    planner_reason: "",
    test_mode: {
      enabled: false,
      start_stage: "",
      end_stage: "",
      label: "",
      available: false,
    },
  });
  const [selectedTestPreset, setSelectedTestPreset] = useState("disabled");
  const [isApplyingTestMode, setIsApplyingTestMode] = useState(false);
  const [proctoringState, setProctoringState] = useState({
    enabled: false,
    previewEnabled: false,
    loading: false,
    cameraStatus: "Camera idle",
    faceStatus: "Waiting for session",
    gazeStatus: "Not started",
    phoneStatus: "Not started",
  });
  const audioContainerRef = useRef(null);
  const conversationBodyRef = useRef(null);
  const localAudioTrackRef = useRef(null);
  const candidateSpeakingTimeoutRef = useRef(null);
  const candidateVideoRef = useRef(null);
  const proctoringStreamRef = useRef(null);
  const proctoringIntervalRef = useRef(null);
  const faceLandmarkerRef = useRef(null);
  const objectDetectorRef = useRef(null);
  const latestProctoringEventRef = useRef({});
  const loggingOutRef = useRef(false);
  const abandonConnectionRef = useRef(false);
  const localStartedAtRef = useRef(0);
  const sessionTranscriptOffsetRef = useRef(0);
  const agentJoined = remoteParticipantCount > 0;
  const agentJoining = connected && !agentJoined;
  const currentStageLabel =
    INTERVIEW_STAGE_LABELS[interviewStatus.current_stage] || "Not started";
  const upcomingStageLabel =
    INTERVIEW_STAGE_LABELS[interviewStatus.upcoming_stage] || "Waiting on current stage";
  const codingPhaseStatus = interviewStatus.coding_review_completed
    ? "Review complete"
    : interviewStatus.coding_completed
      ? "Solution submitted"
      : interviewStatus.coding_round_started
        ? activeView === VIEW_CODING
          ? "Candidate coding live"
          : "Coding round active"
        : "Not started";
  const mandatoryStatus = interviewStatus.mandatory_handover_started
    ? `${interviewStatus.mandatory_covered}/${interviewStatus.mandatory_total || 0} covered`
    : interviewStatus.mandatory_total
      ? `${interviewStatus.mandatory_covered}/${interviewStatus.mandatory_total} queued`
      : "No mandatory items";
  const activeTestMode = interviewStatus.test_mode || {
    enabled: false,
    start_stage: "",
    end_stage: "",
    label: "",
    available: false,
  };
  const activeTestModeLabel = activeTestMode.enabled
    ? `${INTERVIEW_STAGE_LABELS[activeTestMode.start_stage] || activeTestMode.start_stage} to ${
        INTERVIEW_STAGE_LABELS[activeTestMode.end_stage] || activeTestMode.end_stage
      }`
    : "Full interview flow";
  const readinessPercent = `${Math.round(Number(interviewStatus.readiness_score || 0) * 100)}%`;
  const readinessThresholdPercent = `${Math.round(Number(interviewStatus.readiness_threshold || 0) * 100)}%`;
  const [elapsedClock, setElapsedClock] = useState("00:00");
  const [localStartedAt, setLocalStartedAt] = useState(0);
  const [candidateAudioEnabled, setCandidateAudioEnabled] = useState(true);
  const [selectedMode, setSelectedMode] = useState("technical"); // "technical" | "coding"

  const updateProctoringEventLog = useCallback((event) => {
    latestProctoringEventRef.current.lastEvent = event;
  }, []);

  const logProctoringEvent = useCallback(async (eventType, message, severity = "info", metadata = {}) => {
    const dedupeKey = `${eventType}:${message}`;
    const lastLoggedAt = latestProctoringEventRef.current[dedupeKey] || 0;
    const now = Date.now();
    if ((now - lastLoggedAt) < 8000) {
      return;
    }
    latestProctoringEventRef.current[dedupeKey] = now;

    const event = {
      timestamp: new Date().toLocaleTimeString(),
      event_type: eventType,
      severity,
      message,
      metadata,
    };
    updateProctoringEventLog(event);

    try {
      await fetch(`${TOKEN_SERVER_URL}/proctoring/events`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          event_type: eventType,
          severity,
          message,
          metadata,
        }),
      });
    } catch (logError) {
      console.error("Proctoring event logging failed:", logError);
    }
  }, [updateProctoringEventLog]);

  const stopProctoring = useCallback(() => {
    if (proctoringIntervalRef.current) {
      clearInterval(proctoringIntervalRef.current);
      proctoringIntervalRef.current = null;
    }
    if (proctoringStreamRef.current) {
      proctoringStreamRef.current.getTracks().forEach((track) => track.stop());
      proctoringStreamRef.current = null;
    }
    if (candidateVideoRef.current) {
      candidateVideoRef.current.srcObject = null;
    }
    faceLandmarkerRef.current = null;
    objectDetectorRef.current = null;
    setProctoringState((previous) => ({
      ...previous,
      enabled: false,
      previewEnabled: false,
      loading: false,
      cameraStatus: "Camera idle",
      faceStatus: "Waiting for session",
      gazeStatus: "Not started",
      phoneStatus: "Not started",
    }));
  }, []);

  const startProctoring = useCallback(async () => {
    if (!IS_TECHNICAL_MODE || proctoringStreamRef.current) {
      return;
    }

    setProctoringState((previous) => ({
      ...previous,
      loading: true,
      cameraStatus: "Starting camera",
      faceStatus: "Loading MediaPipe",
      gazeStatus: "Loading MediaPipe",
      phoneStatus: "Loading MediaPipe",
    }));

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          width: { ideal: 640 },
          height: { ideal: 360 },
          facingMode: "user",
        },
        audio: false,
      });
      proctoringStreamRef.current = stream;

      if (candidateVideoRef.current) {
        candidateVideoRef.current.srcObject = stream;
        await candidateVideoRef.current.play().catch(() => undefined);
      }

      setProctoringState((previous) => ({
        ...previous,
        previewEnabled: true,
        cameraStatus: "Camera live",
      }));

      const vision = await loadMediaPipeVisionBundle();
      const filesetResolver = await vision.FilesetResolver.forVisionTasks(
        `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${MEDIAPIPE_VERSION}/wasm`
      );

      let faceMonitoringAvailable = false;
      let phoneMonitoringAvailable = false;

      try {
        faceLandmarkerRef.current = await vision.FaceLandmarker.createFromOptions(filesetResolver, {
          baseOptions: {
            modelAssetPath: FACE_LANDMARKER_MODEL_URL,
          },
          runningMode: "VIDEO",
          numFaces: 2,
          outputFacialTransformationMatrixes: false,
          minFaceDetectionConfidence: 0.5,
          minFacePresenceConfidence: 0.5,
          minTrackingConfidence: 0.5,
        });
        faceMonitoringAvailable = true;
      } catch (faceError) {
        console.error("Face monitoring setup failed:", faceError);
        faceLandmarkerRef.current = null;
      }

      try {
        objectDetectorRef.current = await vision.ObjectDetector.createFromOptions(filesetResolver, {
          baseOptions: {
            modelAssetPath: OBJECT_DETECTOR_MODEL_URL,
          },
          runningMode: "VIDEO",
          scoreThreshold: 0.35,
          maxResults: 4,
        });
        phoneMonitoringAvailable = true;
      } catch (objectError) {
        console.error("Object detection setup failed:", objectError);
        objectDetectorRef.current = null;
      }

      if (!faceMonitoringAvailable && !phoneMonitoringAvailable) {
        throw new Error("MediaPipe detectors could not be initialized.");
      }

      setProctoringState((previous) => ({
        ...previous,
        enabled: faceMonitoringAvailable || phoneMonitoringAvailable,
        loading: false,
        faceStatus: faceMonitoringAvailable ? "Face monitoring active" : "Face monitoring unavailable",
        gazeStatus: faceMonitoringAvailable ? "Attention monitoring active" : "Attention monitoring unavailable",
        phoneStatus: phoneMonitoringAvailable ? "Object checks active" : "Object checks unavailable",
      }));

      proctoringIntervalRef.current = setInterval(async () => {
        const video = candidateVideoRef.current;
        if (!video || video.readyState < 2) {
          return;
        }

        const now = performance.now();
        try {
          if (faceLandmarkerRef.current) {
            const faceResults = faceLandmarkerRef.current.detectForVideo(video, now);
            const faces = faceResults.faceLandmarks || [];
            const faceCount = faces.length;

            if (faceCount === 0) {
              setProctoringState((previous) => ({
                ...previous,
                faceStatus: "Candidate not visible",
                gazeStatus: "Unknown while face missing",
              }));
              await logProctoringEvent(
                "candidate_missing",
                "Candidate is not visible in the camera frame.",
                "warning"
              );
            } else if (faceCount > 1) {
              setProctoringState((previous) => ({
                ...previous,
                faceStatus: "Multiple faces detected",
              }));
              await logProctoringEvent(
                "multiple_faces",
                "Multiple faces detected in the camera frame.",
                "warning",
                { face_count: faceCount }
              );
            } else {
              const away = looksAwayFromCamera(faces[0]);
              setProctoringState((previous) => ({
                ...previous,
                faceStatus: "Single face detected",
                gazeStatus: away ? "Looking away briefly" : "Looking at screen",
              }));
              if (away) {
                await logProctoringEvent(
                  "looking_away",
                  "Candidate appears to be looking away from the screen.",
                  "info"
                );
              }
            }
          }

          if (objectDetectorRef.current) {
            const objectResults = objectDetectorRef.current.detectForVideo(video, now);
            const phoneDetected = (objectResults.detections || []).some((detection) =>
              (detection.categories || []).some((category) =>
                normalizeDetectorLabel(category).includes("cell phone") ||
                normalizeDetectorLabel(category).includes("mobile phone")
              )
            );
            setProctoringState((previous) => ({
              ...previous,
              phoneStatus: phoneDetected ? "Phone visible" : "No phone detected",
            }));
            if (phoneDetected) {
              await logProctoringEvent(
                "phone_detected",
                "A phone-like object is visible in the camera frame.",
                "warning"
              );
            }
          }
        } catch (detectionError) {
          console.error("Proctoring detection failed:", detectionError);
        }
      }, PROCTORING_POLL_INTERVAL_MS);
    } catch (proctoringError) {
      console.error("Proctoring startup failed:", proctoringError);
      setProctoringState((previous) => ({
        ...previous,
        enabled: false,
        loading: false,
        previewEnabled: Boolean(proctoringStreamRef.current),
        cameraStatus: proctoringStreamRef.current ? "Camera live" : "Camera unavailable",
        faceStatus: "Proctoring unavailable",
        gazeStatus: "Proctoring unavailable",
        phoneStatus: "Proctoring unavailable",
      }));
      await logProctoringEvent(
        "proctoring_unavailable",
        "Camera or MediaPipe setup was not available for basic proctoring.",
        "info"
      );
    }
  }, [logProctoringEvent]);

  useEffect(() => {
    return () => {
      if (room) {
        room.disconnect();
      }
      if (candidateSpeakingTimeoutRef.current) {
        clearTimeout(candidateSpeakingTimeoutRef.current);
      }
      if (proctoringIntervalRef.current) {
        clearInterval(proctoringIntervalRef.current);
      }
      if (proctoringStreamRef.current) {
        proctoringStreamRef.current.getTracks().forEach((track) => track.stop());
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
      if (activeView === VIEW_WELCOME) return;
      try {
        const res = await fetch(`${TOKEN_SERVER_URL}/conversation/latest`);
        if (!res.ok) {
          return;
        }

        const data = await res.json();
        if (isCancelled) {
          return;
        }

        // Only show entries from the current session (after the offset recorded at session start)
        const offset = sessionTranscriptOffsetRef.current;
        const allEntries = data.entries || [];
        const currentSessionEntries = offset > 0 ? allEntries.slice(offset) : allEntries;

        setTranscriptEntries(currentSessionEntries);

        const latestEntry = currentSessionEntries[currentSessionEntries.length - 1];
        const codingTriggered = currentSessionEntries.some(
          (entry) =>
            (entry.speaker === "Agent" || entry.speaker === AGENT_DISPLAY_NAME) &&
            CODING_TRIGGER_KEYWORDS.some((keyword) =>
              (entry.message || "").toLowerCase().includes(keyword)
            )
        );
        setCodingRoundStarted(codingTriggered);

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
  }, [activeView]);

  useEffect(() => {
    if (!IS_TECHNICAL_MODE) {
      return;
    }

    let isCancelled = false;

    async function fetchCodingPrompt() {
      try {
        const res = await fetch(`${TOKEN_SERVER_URL}/interview/coding`);
        if (!res.ok) {
          return;
        }
        const data = await res.json();
        if (isCancelled) {
          return;
        }
        setCodingPrompt(data.prompt || "");
        setCodingLanguage(data.language || "python");
        setCodingTestInput(data.default_test_input || "");
        setCodingExpectedOutput(data.default_expected_output || "");
      } catch (fetchError) {
        if (!isCancelled) {
          console.error("Coding prompt fetch failed:", fetchError);
        }
      }
    }

    fetchCodingPrompt();
    return () => {
      isCancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!IS_TECHNICAL_MODE) {
      return undefined;
    }

    let intervalId;
    let isCancelled = false;

    async function fetchInterviewStatus() {
      try {
        const res = await fetch(`${TOKEN_SERVER_URL}/interview/status`);
        if (!res.ok) {
          return;
        }
        const data = await res.json();
        if (!isCancelled) {
          setInterviewStatus((previous) => ({
            ...previous,
            ...data,
          }));
        }
      } catch (fetchError) {
        if (!isCancelled) {
          console.error("Interview status polling failed:", fetchError);
        }
      }
    }

    fetchInterviewStatus();
    intervalId = setInterval(fetchInterviewStatus, TRANSCRIPT_POLL_INTERVAL_MS);

    return () => {
      isCancelled = true;
      clearInterval(intervalId);
    };
  }, []);

  useEffect(() => {
    if (!ENABLE_INTERVIEW_TEST_MODE) {
      return;
    }
    if (!activeTestMode.enabled) {
      setSelectedTestPreset("disabled");
      return;
    }
    const matchingPreset = INTERVIEW_TEST_PRESETS.find(
      (preset) =>
        preset.startStage === activeTestMode.start_stage &&
        preset.endStage === activeTestMode.end_stage
    );
    setSelectedTestPreset(matchingPreset?.id || "disabled");
  }, [activeTestMode.enabled, activeTestMode.start_stage, activeTestMode.end_stage]);

  useEffect(() => {
    function updateElapsedClock() {
      if (!localStartedAt) {
        setElapsedClock("00:00");
        return;
      }
      const diffMs = Date.now() - localStartedAt;
      const totalSeconds = Math.floor(diffMs / 1000);
      const parts = [
        String(Math.floor(totalSeconds / 60)).padStart(2, "0"),
        String(totalSeconds % 60).padStart(2, "0"),
      ];
      setElapsedClock(`${parts[0]}:${parts[1]}`);
    }

    updateElapsedClock();
    const intervalId = setInterval(updateElapsedClock, 1000);
    return () => clearInterval(intervalId);
  }, [localStartedAt]);

  useEffect(() => {
    const latestEntry = transcriptEntries[transcriptEntries.length - 1];
    if (!connected || !agentJoined) {
      setAgentThinking(false);
      return;
    }
    if (agentSpeaking) {
      setAgentThinking(false);
      return;
    }
    if (latestEntry?.speaker === "Candidate") {
      setAgentThinking(true);
      setStatus(`${AGENT_DISPLAY_NAME} is thinking...`);
      return;
    }
    if (latestEntry?.speaker === "Agent") {
      setAgentThinking(false);
    }
  }, [transcriptEntries, connected, agentJoined, agentSpeaking]);

  useEffect(() => {
    if (!IS_TECHNICAL_MODE || !codingRoundStarted || !connected || activeView === VIEW_CODING || activeView === VIEW_WELCOME) {
      return;
    }
    setActiveView(VIEW_CODING);
    setStatus(`${AGENT_DISPLAY_NAME} has started the coding round. Coding Lab is open for the exercise.`);
  }, [codingRoundStarted, activeView, connected]);

  useEffect(() => {
    if (!IS_TECHNICAL_MODE) {
      return undefined;
    }

    if (connected) {
      startProctoring();
    } else {
      stopProctoring();
    }

    return () => {
      if (!connected) {
        stopProctoring();
      }
    };
  }, [connected, startProctoring, stopProctoring]);

  useEffect(() => {
    if (!IS_TECHNICAL_MODE || !connected) {
      return undefined;
    }

    function handleVisibilityChange() {
      if (document.hidden) {
        logProctoringEvent("tab_hidden", "Candidate moved away from the interview tab.", "warning");
      }
    }

    function handleWindowBlur() {
      logProctoringEvent("window_blur", "Candidate moved focus away from the interview window.", "info");
    }

    document.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener("blur", handleWindowBlur);

    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      window.removeEventListener("blur", handleWindowBlur);
    };
  }, [connected, logProctoringEvent]);

  useEffect(() => {
    if (!IS_TECHNICAL_MODE) {
      return undefined;
    }

    let intervalId;
    let isCancelled = false;

    async function fetchEvaluationArtifacts() {
      try {
        const res = await fetch(`${TOKEN_SERVER_URL}/interview/evaluation-artifacts`);
        if (!res.ok) {
          return;
        }
        const data = await res.json();
        if (!isCancelled && data.ok) {
          setEvaluationArtifacts(data.artifacts || null);
        }
      } catch (fetchError) {
        if (!isCancelled) {
          console.error("Evaluation artifact polling failed:", fetchError);
        }
      }
    }

    fetchEvaluationArtifacts();
    intervalId = setInterval(fetchEvaluationArtifacts, TRANSCRIPT_POLL_INTERVAL_MS * 2);

    return () => {
      isCancelled = true;
      clearInterval(intervalId);
    };
  }, []);

  async function applyInterviewTestMode() {
    const preset = INTERVIEW_TEST_PRESETS.find((item) => item.id === selectedTestPreset);
    setIsApplyingTestMode(true);
    setError("");
    try {
      if (!preset || preset.id === "disabled") {
        const res = await fetch(`${TOKEN_SERVER_URL}/interview/test-mode`, {
          method: "DELETE",
        });
        if (!res.ok) {
          throw new Error(`Test mode clear failed with ${res.status}`);
        }
        setStatus("Developer test mode cleared. Full interview flow is active.");
      } else {
        const res = await fetch(`${TOKEN_SERVER_URL}/interview/test-mode`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            enabled: true,
            start_stage: preset.startStage,
            end_stage: preset.endStage,
          }),
        });
        if (!res.ok) {
          throw new Error(`Test mode setup failed with ${res.status}`);
        }
        setStatus(`Developer test mode ready: ${preset.label}. Start the interview to test that section.`);
      }
      const statusRes = await fetch(`${TOKEN_SERVER_URL}/interview/status`);
      if (statusRes.ok) {
        const statusData = await statusRes.json();
        setInterviewStatus((previous) => ({
          ...previous,
          ...statusData,
        }));
      }
    } catch (testModeError) {
      console.error("Interview test mode update failed:", testModeError);
      setError(testModeError instanceof Error ? testModeError.message : "Unable to update interview test mode.");
    } finally {
      setIsApplyingTestMode(false);
    }
  }

  async function startCandidate(modeStr = selectedMode) {
    abandonConnectionRef.current = false;  // reset on each new attempt
    setIsConnecting(true);
    setError("");
    setStatus("Preparing secure voice session...");

    let nextRoom = null;

    try {
      const params = new URLSearchParams({
        display_name: userName || "Visitor",
        participant_kind: userRole,
      });
      const res = await fetch(`${TOKEN_SERVER_URL}/get-token?${params.toString()}`);
      if (!res.ok) {
        throw new Error(`Token request failed with ${res.status}`);
      }

      if (abandonConnectionRef.current) { return; }

      const data = await res.json();
      nextRoom = new Room();

      const updateParticipants = () => {
        const parts = Array.from(nextRoom.remoteParticipants.values()).map(p => {
          let meta = {};
          try { meta = JSON.parse(p.metadata || "{}"); } catch(e) {}
          return {
            identity: p.identity,
            name: meta.label || p.identity,
            role: meta.participant_kind || "guest",
            isSpeaking: p.isSpeaking,
          };
        });
        setParticipants(parts);
        setRemoteParticipantCount(parts.length);
      };

      nextRoom.on(RoomEvent.ParticipantConnected, (p) => {
        console.log("Participant connected:", p.identity);
        updateParticipants();
        setStatus(
          nextRoom.remoteParticipants.size
            ? `Voice session live. Members in room: ${nextRoom.remoteParticipants.size + 1}`
            : `Voice session live. Waiting for ${AGENT_DISPLAY_NAME}...`
        );
      });

      nextRoom.on(RoomEvent.ParticipantDisconnected, (p) => {
        console.log("Participant disconnected:", p.identity);
        updateParticipants();
        setStatus(
          nextRoom.remoteParticipants.size
            ? `Voice session live. Members in room: ${nextRoom.remoteParticipants.size + 1}`
            : `Voice session live. Waiting for ${AGENT_DISPLAY_NAME}...`
        );
      });

      nextRoom.on(RoomEvent.ParticipantMetadataChanged, () => {
        updateParticipants();
      });

      nextRoom.on(RoomEvent.IsSpeakingChanged, () => {
        updateParticipants();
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
          setAgentThinking(false);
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
        setAgentThinking(false);
        setAgentSpeaking(false);
        setCandidateAudioEnabled(true);
        localAudioTrackRef.current = null;
        setRemoteParticipantCount(0);
        setRoom(null);
        setStatus("Candidate disconnected from the voice session");
        
        if (loggingOutRef.current) {
            loggingOutRef.current = false;
            setLocalStartedAt(0);
            setActiveView(VIEW_WELCOME);
        } else if (!transcriptEntriesRef.current?.length) {
            // No session was started — return to welcome
            setLocalStartedAt(0);
            setActiveView(VIEW_WELCOME);
        }
        // Otherwise stay on the current view (Technical or Coding layout)
      });

      setStatus("Connecting candidate to LiveKit...");
      await nextRoom.connect(data.livekit_url || "ws://localhost:7880", data.token);

      if (abandonConnectionRef.current) {
        nextRoom.disconnect();
        return;
      }

      setStatus("Enabling candidate microphone...");
      const audioTrack = await createLocalAudioTrack();

      if (abandonConnectionRef.current) {
        nextRoom.disconnect();
        return;
      }

      localAudioTrackRef.current = audioTrack;
      await nextRoom.localParticipant.publishTrack(audioTrack);
      await nextRoom.startAudio();

      if (abandonConnectionRef.current) {
        nextRoom.disconnect();
        return;
      }

      setRoom(nextRoom);
      setConnected(true);
      localStartedAtRef.current = Date.now();
      setLocalStartedAt(Date.now());

      // Record how many transcript entries already exist on the server so we only show NEW ones
      try {
        const tRes = await fetch(`${TOKEN_SERVER_URL}/conversation/latest`);
        if (tRes.ok) {
          const tData = await tRes.json();
          sessionTranscriptOffsetRef.current = (tData.entries || []).length;
        } else {
          sessionTranscriptOffsetRef.current = 0;
        }
      } catch (_) {
        sessionTranscriptOffsetRef.current = 0;
      }
      setTranscriptEntries([]); // clear any old entries immediately

      // Use the mode directly passed from the button
      setActiveView(modeStr === "coding" ? VIEW_CODING : VIEW_INTERVIEW);
      setCandidateListening(true);
      setAgentThinking(false);
      setRemoteParticipantCount(nextRoom.remoteParticipants.size);
      setStatus(
        nextRoom.remoteParticipants.size
          ? `Candidate live. ${AGENT_DISPLAY_NAME} is getting ready to greet you (${nextRoom.remoteParticipants.size} remote participant(s))`
          : `Candidate live. Waiting for ${AGENT_DISPLAY_NAME} to join...`
      );
    } catch (err) {
      if (nextRoom) {
        nextRoom.disconnect();
      }

      console.error("Interview connection failed:", err);
      setConnected(false);
      setCandidateListening(false);
      setCandidateSpeaking(false);
      setAgentThinking(false);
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

  function handleLogout() {
    loggingOutRef.current = true;
    abandonConnectionRef.current = true;
    setIsConnecting(false);

    // Reset interview state so nothing can re-trigger view changes
    setCodingRoundStarted(false);
    setTranscriptEntries([]);
    sessionTranscriptOffsetRef.current = 0;

    // Navigate to Welcome immediately — don't wait for disconnect event
    setActiveView(VIEW_WELCOME);
    setConnected(false);
    localStartedAtRef.current = 0;
    setLocalStartedAt(0);
    setElapsedClock("00:00");

    // Disconnect in the background for cleanup
    if (room) {
      room.disconnect();
    }
  }

  async function toggleCandidateAudio() {
    const nextValue = !candidateAudioEnabled;
    const currentTrack = localAudioTrackRef.current;
    if (!currentTrack) {
      setCandidateAudioEnabled(nextValue);
      return;
    }

    try {
      if (nextValue) {
        await currentTrack.unmute();
      } else {
        await currentTrack.mute();
      }
      setCandidateAudioEnabled(nextValue);
    } catch (audioError) {
      console.error("Candidate audio toggle failed:", audioError);
      setError(audioError instanceof Error ? audioError.message : "Unable to change candidate microphone state.");
    }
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

  async function startCoding() {
    try {
      await fetch(`${TOKEN_SERVER_URL}/interview/coding-start`, { method: "POST" });
    } catch (e) {
      console.warn("Could not write mute flag:", e);
    }
    setCodingMuted(true);
  }

  async function evaluateCode() {
    setIsEvaluatingCode(true);
    setCodingError("");

    try {
      const res = await fetch(`${TOKEN_SERVER_URL}/interview/evaluate-code`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          code: codingCode,
          language: codingLanguage,
          notes: codingNotes,
          test_input: codingTestInput,
          expected_output: codingExpectedOutput,
        }),
      });

      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || "Code evaluation failed.");
      }

      setCodingEvaluation(data.evaluation || "");
      setCodingFollowUps(data.follow_up_questions || []);
      setCodingDiscussionDraft(data.discussion_message || "");
      setCodingSubmitted(true);
      setCodingMuted(false); // unmute = agent can now ask for explanation
    } catch (evaluationError) {
      console.error("Code evaluation failed:", evaluationError);
      setCodingError(
        evaluationError instanceof Error ? evaluationError.message : "Unknown code evaluation error"
      );
    } finally {
      setIsEvaluatingCode(false);
    }
  }

  async function sendCodingDiscussionToTranscript() {
    setIsSendingDiscussion(true);
    setCodingError("");

    try {
      const res = await fetch(`${TOKEN_SERVER_URL}/interview/discuss-code`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          speaker: "Agent",
          message: codingDiscussionDraft,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || "Unable to send coding discussion to transcript.");
      }
      setActiveView(VIEW_INTERVIEW);
      setStatus(`${AGENT_DISPLAY_NAME} is bringing the coding feedback into the live interview.`);
    } catch (sendError) {
      console.error("Sending coding discussion failed:", sendError);
      setCodingError(sendError instanceof Error ? sendError.message : "Unknown transcript error");
    } finally {
      setIsSendingDiscussion(false);
    }
  }

  const captureCandidateSnapshot = useCallback(() => {
    const video = candidateVideoRef.current;
    if (!video || video.readyState < 2 || !video.videoWidth || !video.videoHeight) {
      return "";
    }
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext("2d");
    if (!context) {
      return "";
    }
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/jpeg", 0.86);
  }, []);

  async function generateEvaluationReport() {
    setIsGeneratingEvaluation(true);
    setEvaluationError("");

    try {
      const snapshot = captureCandidateSnapshot();
      if (snapshot) {
        setCandidateSnapshot(snapshot);
      }
      const res = await fetch(`${TOKEN_SERVER_URL}/interview/evaluation-report`, {
        method: "POST",
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || "Unable to generate evaluation report.");
      }
      setEvaluationReport(data);
      setStatus("Evaluation report generated successfully.");
    } catch (reportError) {
      console.error("Evaluation generation failed:", reportError);
      setEvaluationError(reportError instanceof Error ? reportError.message : "Unknown evaluation error");
    } finally {
      setIsGeneratingEvaluation(false);
    }
  }

  function downloadEvaluationPdf() {
    const snapshot = captureCandidateSnapshot();
    if (snapshot) {
      setCandidateSnapshot(snapshot);
    }
    window.print();
  }

  const reportScores = evaluationReport?.report?.scores || {};
  const reportDecision = evaluationReport?.report?.final_decision || "Not generated";
  const reportConfidence = evaluationReport?.report?.decision_confidence || "Not available";
  const reportSummary = evaluationReport?.report?.overall_summary || "";
  const verdictToneClass = String(reportDecision).includes("no_hire")
    ? "negative"
    : String(reportDecision).includes("hire")
      ? "positive"
      : "neutral";
  const candidateName = extractCandidateName(evaluationArtifacts?.transcript_entries || transcriptEntries);

  return (
    <div className="app-shell">
        {activeView === VIEW_WELCOME ? (
            <div style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: "20px" }}>
                <div style={{ background: "#ffffff", padding: "48px", borderRadius: "32px", boxShadow: "0 32px 80px rgba(0,0,0,0.1)", textAlign: "center", border: "1px solid #e2e8f0", maxWidth: "540px", width: "100%" }}>
                    <div className="talent-ai-logo" style={{ marginBottom: "24px", justifyContent: "center" }}>
                        <span className="talent-ai-mark" style={{ width: "48px", height: "48px", fontSize: "1.5rem" }}>T</span>
                        <strong className="talent-ai-wordmark" style={{ fontSize: "1.8rem" }}>Talent.AI</strong>
                    </div>
                    
                    <h1 style={{ fontSize: "2rem", color: "#0f172a", marginBottom: "12px", fontWeight: "700" }}>Join the Interview Room</h1>
                    <p style={{ fontSize: "1rem", color: "#64748b", marginBottom: "32px", lineHeight: "1.5" }}>
                        Please enter your details to join the secure voice session with Alex.
                    </p>

                    <div style={{ textAlign: "left", marginBottom: "32px" }}>
                        <div style={{ marginBottom: "20px" }}>
                            <label style={{ display: "block", fontSize: "0.85rem", fontWeight: "600", color: "#475569", marginBottom: "8px" }}>Full Name</label>
                            <input 
                                type="text"
                                placeholder="e.g. John Doe"
                                value={userName}
                                onChange={(e) => setUserName(e.target.value)}
                                style={{ width: "100%", padding: "12px 16px", borderRadius: "12px", border: "1px solid #cbd5e1", fontSize: "1rem", outline: "none", transition: "border-color 0.2s" }}
                                onFocus={(e) => e.target.style.borderColor = "#3b82f6"}
                                onBlur={(e) => e.target.style.borderColor = "#cbd5e1"}
                            />
                        </div>

                        <div style={{ marginBottom: "20px" }}>
                            <label style={{ display: "block", fontSize: "0.85rem", fontWeight: "600", color: "#475569", marginBottom: "8px" }}>Your Role</label>
                            <select 
                                value={userRole}
                                onChange={(e) => setUserRole(e.target.value)}
                                style={{ width: "100%", padding: "12px 16px", borderRadius: "12px", border: "1px solid #cbd5e1", fontSize: "1rem", outline: "none", background: "white" }}
                            >
                                <option value="candidate">Candidate</option>
                                <option value="hr">HR Representative</option>
                                <option value="evaluator">Technical Lead</option>
                                <option value="panel">Manager / Panel Member</option>
                                <option value="observer">Observer (View Only)</option>
                            </select>
                        </div>
                    </div>

                    <div style={{ display: "flex", flexDirection: "row", gap: "12px" }}>
                        <button 
                            className="primary-button" 
                            style={{ flex: 1, fontSize: "1.05rem", padding: "14px", borderRadius: "14px", fontWeight: "600" }}
                            onClick={() => {
                                if (!userName.trim()) {
                                    setError("Please enter your name to continue.");
                                    return;
                                }
                                TOKEN_SERVER_URL = "http://localhost:8000";
                                setSelectedMode("technical");
                                startCandidate("technical");
                            }}
                            disabled={isConnecting}
                        >
                            {isConnecting ? "Connecting..." : "Join Technical Interview"}
                        </button>
                        <button 
                            className="secondary-button" 
                            style={{ flex: 1, fontSize: "1.05rem", padding: "14px", borderRadius: "14px", fontWeight: "600", background: "#f8fafc" }}
                            onClick={() => {
                                if (!userName.trim()) {
                                    setError("Please enter your name to continue.");
                                    return;
                                }
                                TOKEN_SERVER_URL = "http://localhost:8001";
                                setSelectedMode("coding");
                                startCandidate("coding");
                            }}
                            disabled={isConnecting}
                        >
                            {isConnecting ? "Connecting..." : "Join Coding Interview"}
                        </button>
                    </div>
                    <p style={{ fontSize: "0.8rem", color: "#94a3b8", marginTop: "12px" }}>
                        By joining, you agree to our terms of conduct and privacy policy.
                    </p>
                    {error && <p className="error-text" style={{ marginTop: "20px", color: "#ef4444" }}>{error}</p>}
                </div>
            </div>
        ) : (
        <main className="console">
          {(connected || transcriptEntries.length > 0) && (
            <div className="participants-sidebar">
              <div className="sidebar-header">
                <h2>Participants</h2>
                <span className="count-badge">{(participants?.length || 0) + 1}</span>
              </div>
              <div className="participants-list">
                <div className="participant-item self">
                  <div className="avatar-small">You</div>
                  <div className="participant-info">
                    <div className="p-name">{userName || "Visitor"} (You)</div>
                    <div className="p-role">{userRole}</div>
                  </div>
                  {candidateSpeaking && <span className="speaking-indicator" />}
                </div>
                {participants.map(p => (
                  <div key={p.identity} className="participant-item">
                     <div className={`avatar-small ${p.role === 'agent' ? 'agent' : ''}`}>
                        {p.name.substring(0, 2).toUpperCase()}
                     </div>
                     <div className="participant-info">
                        <div className="p-name">{p.name}</div>
                        <div className="p-role">{p.role}</div>
                     </div>
                     {p.isSpeaking && <span className="speaking-indicator" />}
                  </div>
                ))}
              </div>
            </div>
          )}
          
          <div className="main-content">
            <section className="topbar">
              <div className="brand-block">
              {!connected && (
                <button
                  onClick={() => setActiveView(VIEW_WELCOME)}
                  style={{
                    background: "none",
                    border: "none",
                    cursor: "pointer",
                    display: "flex",
                    alignItems: "center",
                    gap: "6px",
                    color: "#617086",
                    fontSize: "0.88rem",
                    fontWeight: 500,
                    padding: "4px 0",
                    marginBottom: "4px",
                  }}
                >
                  ← Back
                </button>
              )}
                <h1>{PAGE_TITLE}</h1>
                <p>{PAGE_SUBTITLE}</p>
              </div>
          <div className="status-badges">
            <span className={`status-chip ${connected ? "live" : ""}`}>
              Time Consumed: {elapsedClock}
            </span>
            {connected ? (
              <>
                <button
                  className="secondary-button"
                  style={{ padding: "6px 14px", fontSize: "0.84rem" }}
                  onClick={toggleCandidateAudio}
                >
                  {candidateAudioEnabled ? "Mute Mic" : "Unmute Mic"}
                </button>
                <button
                  className="secondary-button"
                  style={{ padding: "6px 14px", fontSize: "0.84rem", borderColor: "#e0b0b0", color: "#b03030" }}
                  onClick={stopCandidate}
                >
                  End Interview
                </button>
                <button
                  className="secondary-button"
                  style={{ padding: "6px 14px", fontSize: "0.84rem", borderColor: "#c0c8d8", color: "#617086" }}
                  onClick={handleLogout}
                >
                  ⏏ Exit
                </button>
              </>
            ) : (
              <>
                <button
                  className="primary-button"
                  style={{ padding: "6px 18px", fontSize: "0.84rem" }}
                  onClick={startCandidate}
                  disabled={isConnecting}
                >
                  {isConnecting ? "Connecting..." : START_BUTTON_LABEL}
                </button>
                <button
                  className="secondary-button"
                  style={{ padding: "6px 14px", fontSize: "0.84rem", borderColor: "#c0c8d8", color: "#617086" }}
                  onClick={handleLogout}
                  title="Return to home screen"
                >
                  ⏏ Logout
                </button>
              </>
            )}
          </div>
        </section>



        {/* Interview status and view switcher only shown post-interview */}
        {IS_TECHNICAL_MODE && !connected && transcriptEntries.length > 0 ? (
          <section className="view-switcher">
            <button className={`view-button ${activeView === VIEW_INTERVIEW ? "active" : ""}`} onClick={() => setActiveView(VIEW_INTERVIEW)}>Interview</button>
            <button className={`view-button ${activeView === VIEW_CODING ? "active" : ""}`} onClick={() => setActiveView(VIEW_CODING)}>Coding Lab</button>
            <button className={`view-button ${activeView === VIEW_EVALUATION ? "active" : ""}`} onClick={() => setActiveView(VIEW_EVALUATION)}>Evaluation</button>
          </section>
        ) : null}

        {IS_TECHNICAL_MODE && codingRoundStarted && activeView === VIEW_INTERVIEW ? (
          <section className="coding-handoff-banner">
            <div>
              <strong>Coding Round Started</strong>
              <p>
                {AGENT_DISPLAY_NAME} has moved into the coding exercise. Open the coding lab to view the prompt,
                work through the solution, and discuss it live.
              </p>
            </div>
            <button className="primary-button" onClick={() => setActiveView(VIEW_CODING)}>
              Open Coding Lab
            </button>
          </section>
        ) : null}

        {activeView === VIEW_CODING && IS_TECHNICAL_MODE ? (
          <section className="call-layout technical-call-layout">
            {/* ── Left: Agent + Candidate (identical to technical view) ── */}
            <div className="stage-column">
              <article className={`stage-card agent ${(agentSpeaking || agentThinking) ? "active-speaker" : ""}`}>
                <div className="stage-header">
                  <div className="participant-profile">
                    <div className="avatar avatar-agent" aria-label="Agent avatar">
                      <span className="avatar-head" />
                      <span className="avatar-body" />
                    </div>
                    <div>
                      <div className="participant-title">{AGENT_DISPLAY_NAME}</div>
                      <div className="participant-subtitle">
                        {agentSpeaking ? "Speaking" : agentThinking ? "Thinking..." : agentJoined ? agentAudioEnabled ? "Joined" : "Muted" : agentAudioEnabled ? "Ready" : "Muted"}
                      </div>
                    </div>
                  </div>
                  <span className={`presence-dot ${(agentSpeaking || agentThinking) ? "live" : ""}`} />
                </div>
                <div className="stage-placeholder">
                  <div className="agent-stage-surface" aria-label="Agent conversational avatar">
                    <div className="agent-stage-glow" />
                    <div className="agent-stage-avatar-frame">
                      <div className="stage-avatar agent-stage-avatar">
                        <span className="stage-avatar-head" />
                        <span className="stage-avatar-body" />
                        <span className="stage-avatar-ring" />
                      </div>
                    </div>
                    <div className="agent-stage-nameplate">
                      <span>{AGENT_DISPLAY_NAME}</span>
                      <strong>{agentSpeaking ? "Speaking live" : agentThinking ? "Thinking" : "Ready"}</strong>
                    </div>
                  </div>
                  <div className="wave-row">
                    {WAVE_BARS.map((bar) => (
                      <span key={`agent-c-${bar}`} className={`wave-line ${agentSpeaking ? "active" : ""}`} style={{ animationDelay: `${bar * 0.06}s` }} />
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
                        {candidateSpeaking ? "Speaking" : candidateListening ? "Microphone live" : "Awaiting join"}
                      </div>
                    </div>
                  </div>
                  <span className={`presence-dot ${candidateSpeaking || candidateListening ? "live" : ""}`} />
                </div>
                <div className="stage-placeholder">
                  <video ref={candidateVideoRef} className={`candidate-video-preview ${proctoringState.previewEnabled ? "live" : ""}`} autoPlay muted playsInline />
                  {!proctoringState.previewEnabled ? (
                    <div className="candidate-stage-surface" aria-label="Candidate preview placeholder">
                      <div className="stage-avatar candidate-stage-avatar">CA</div>
                      <div className="candidate-stage-nameplate">
                        <span>Candidate</span>
                        <strong>{candidateListening ? "Connected" : "Awaiting join"}</strong>
                      </div>
                    </div>
                  ) : null}
                  <div className="wave-row">
                    {WAVE_BARS.map((bar) => (
                      <span key={`cand-c-${bar}`} className={`wave-line ${candidateSpeaking ? "active" : ""}`} style={{ animationDelay: `${bar * 0.08}s` }} />
                    ))}
                  </div>
                </div>
              </article>
            </div>

            {/* ── Right: Code Workspace (top) + Problem Statement (bottom) ── */}
            <div className="stage-column">
              <article className="coding-panel editor-panel">
                <div className="coding-header">
                  <div>
                    <h2>Code Workspace</h2>
                    <p>Write or paste your solution here.</p>
                  </div>
                  <div style={{ display: "flex", flexDirection: "column", gap: "6px", alignItems: "flex-end" }}>
                    {/* Mute status badge */}
                    {codingMuted && !codingSubmitted && (
                      <span style={{ fontSize: "0.72rem", background: "#fef3c7", color: "#92400e", border: "1px solid #fcd34d", borderRadius: "12px", padding: "2px 10px", fontWeight: 600 }}>
                        🔇 Agent muted — coding in progress
                      </span>
                    )}
                    {codingSubmitted && (
                      <span style={{ fontSize: "0.72rem", background: "#d1fae5", color: "#065f46", border: "1px solid #6ee7b7", borderRadius: "12px", padding: "2px 10px", fontWeight: 600 }}>
                        ✅ Submitted — Agent is reviewing
                      </span>
                    )}
                    <div className="coding-actions">
                      <select className="language-select" value={codingLanguage} onChange={(e) => setCodingLanguage(e.target.value)}>
                        <option value="python">Python</option>
                        <option value="javascript">JavaScript</option>
                        <option value="java">Java</option>
                        <option value="go">Go</option>
                      </select>
                      {/* Start button — visible until clicked */}
                      {!codingMuted && !codingSubmitted && (
                        <button
                          className="secondary-button"
                          onClick={startCoding}
                          style={{ background: "#1d4ed8", color: "#fff", border: "none" }}
                        >
                          ▶ Start Coding
                        </button>
                      )}
                      {/* Submit — only visible after Start is clicked */}
                      {codingMuted && !codingSubmitted && (
                        <button className="primary-button" onClick={evaluateCode} disabled={isEvaluatingCode || !codingCode.trim()}>
                          {isEvaluatingCode ? "Submitting..." : "Submit"}
                        </button>
                      )}
                    </div>
                  </div>
                </div>
                <textarea
                  className="code-editor"
                  value={codingCode}
                  onChange={(e) => setCodingCode(e.target.value)}
                  spellCheck={false}
                  placeholder="Write or paste your solution here..."
                  style={{ flex: 1 }}
                />
                {codingError ? <p className="error-text" style={{ margin: "8px 0 0" }}>Error: {codingError}</p> : null}
              </article>

              <article className="coding-panel prompt-panel" style={{ display: "flex", flexDirection: "column" }}>
                <div style={{ display: "flex", flexDirection: "row", flex: 1, minHeight: 0 }}>
                  <div style={{ flex: 1, display: "flex", flexDirection: "column", borderRight: "1px solid #e1e8f0", minWidth: 0 }}>
                    <div className="coding-header">
                      <div>
                        <h2>Problem Statement</h2>
                        <p>Read carefully and talk through your approach as you code.</p>
                      </div>
                      <span className="coding-chip">{codingLanguage}</span>
                    </div>

                    <div className="coding-prompt-box" style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column" }}>
                      <div style={{ flex: 1 }}>
                        {codingPrompt || "The coding problem will appear here once the session loads."}
                      </div>
                      
                      {codingExpectedOutput && (
                        <div style={{ marginTop: "15px", borderTop: "1px solid var(--border-color)", paddingTop: "15px" }}>
                          <button 
                            className="secondary-button" 
                            onClick={() => setShowExpectedOutput(!showExpectedOutput)}
                            style={{ padding: "6px 12px", fontSize: "0.85rem" }}
                          >
                            {showExpectedOutput ? "Hide Answer" : "Show Answer"}
                          </button>
                          {showExpectedOutput && (
                            <div style={{ marginTop: "10px", padding: "12px", background: "var(--surface-color)", border: "1px solid var(--border-color)", borderRadius: "6px", fontFamily: "monospace" }}>
                              <strong>Expected Answer / Output:</strong>
                              <pre style={{ margin: "5px 0 0", whiteSpace: "pre-wrap", wordBreak: "break-word" }}>
                                {codingExpectedOutput}
                              </pre>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  </div>

                  <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
                    <div className="coding-header">
                      <div>
                        <h2>Live Transcript</h2>
                        <p>Real-time coding discussion</p>
                      </div>
                    </div>
                    <div className="conversation-body" style={{ flex: 1, padding: "16px", overflowY: "auto", background: "transparent" }}>
                      {transcriptEntries.length ? (
                        <>
                          {transcriptEntries.map((entry, index) => (
                            <div
                              key={`transcript-${entry.timestamp}-${index}`}
                              className={`message ${entry.speaker === AGENT_DISPLAY_NAME ? "agent" : "candidate"}`}
                            >
                              <div className="message-meta">
                                <span>{entry.speaker}</span>
                                <span>{entry.timestamp}</span>
                              </div>
                              <div className="message-bubble">{entry.message}</div>
                            </div>
                          ))}
                          {agentThinking ? (
                            <div className="message agent pending" style={{ maxWidth: "100%" }}>
                              <div className="message-meta" style={{ fontSize: "0.68rem" }}>
                                <span>{AGENT_TILE_TITLE}</span>
                                <span>Thinking</span>
                              </div>
                              <div className="message-bubble thinking-bubble">
                                <span className="thinking-dot" />
                                <span className="thinking-dot" />
                                <span className="thinking-dot" />
                              </div>
                            </div>
                          ) : null}
                        </>
                      ) : (
                        <div className="empty-state compact">
                          Start the coding interview to begin the technical conversation.
                        </div>
                      )}
                    </div>
                  </div>
                </div>
                {codingEvaluation ? (
                  <div className="evaluation-body" style={{ marginTop: "10px" }}>
                    <pre className="evaluation-output">{codingEvaluation}</pre>
                    {codingFollowUps.length ? (
                      <div className="follow-up-block">
                        <h3>Follow-up Questions</h3>
                        <ul className="follow-up-list">
                          {codingFollowUps.map((q, i) => <li key={`fu-${i}`}>{q}</li>)}
                        </ul>
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </article>
            </div>
          </section>
        ) : activeView === VIEW_EVALUATION && IS_TECHNICAL_MODE ? (
          <section className="evaluation-layout">
            <article className="evaluation-panel-card evaluation-summary-card">
              <div className="report-brand-header">
                <div>
                  <span className="report-brand-kicker">AI Interview Evaluation</span>
                  <h1>Candidate Review Report</h1>
                  <p>Prepared for senior management review with interview, coding, and proctoring evidence.</p>
                </div>
                <div className="report-brand-mark">
                  {COMPANY_LOGO_URL ? (
                    <img className="report-brand-logo" src={COMPANY_LOGO_URL} alt="Company logo" />
                  ) : (
                    <div className="talent-ai-logo" aria-label="Talent AI logo">
                      <span className="talent-ai-mark">T</span>
                      <strong className="talent-ai-wordmark">Talent.AI</strong>
                    </div>
                  )}
                </div>
              </div>
              <div className="evaluation-header-row">
                <div>
                  <h2>Interview Evaluation Report</h2>
                  <p>Compact decision summary and evidence-led review for stakeholder sharing.</p>
                </div>
                <div className="evaluation-action-row">
                  <button
                    className="secondary-button"
                    onClick={downloadEvaluationPdf}
                    disabled={!evaluationReport}
                  >
                    Download PDF
                  </button>
                  <button
                    className="primary-button"
                    onClick={generateEvaluationReport}
                    disabled={isGeneratingEvaluation}
                  >
                    {isGeneratingEvaluation ? "Generating..." : "Generate Report"}
                  </button>
                </div>
              </div>
              {evaluationError ? <p className="error-text">Error: {evaluationError}</p> : null}
              <div className={`verdict-summary-block ${verdictToneClass}`}>
                <div className="verdict-summary-copy">
                  <span className="verdict-summary-label">Final Verdict</span>
                  <h3>{String(reportDecision).replaceAll("_", " ")}</h3>
                  <p>
                    {reportSummary || "Generate the evaluation report to see the management summary and final recommendation."}
                  </p>
                </div>
                <div className="verdict-summary-meta">
                  <div className="verdict-candidate-card">
                    <span className="verdict-chip-label">{candidateName}</span>
                    {candidateSnapshot ? (
                      <img
                        className="verdict-candidate-image"
                        src={candidateSnapshot}
                        alt="Candidate snapshot"
                      />
                    ) : (
                      <div className="verdict-candidate-fallback">No snapshot captured yet</div>
                    )}
                  </div>
                  <div className="verdict-chip">
                    <span>Evaluation Confidence</span>
                    <strong>{reportConfidence}</strong>
                    <small>Confidence reflects how complete and consistent the interview evidence was.</small>
                  </div>
                </div>
              </div>
              <div className="evaluation-hero">
                <div className="evaluation-decision-strip">
                  <div className="evaluation-decision-card">
                    <span>Decision</span>
                    <strong>{String(reportDecision).replaceAll("_", " ")}</strong>
                  </div>
                  <div className="evaluation-decision-card">
                    <span>Candidate</span>
                    <strong>{candidateName}</strong>
                  </div>
                  <div className="evaluation-decision-card">
                    <span>Evaluation Confidence</span>
                    <strong>{reportConfidence}</strong>
                  </div>
                  <div className="evaluation-decision-card">
                    <span>Proctoring Events</span>
                    <strong>{evaluationArtifacts?.proctoring_events?.length || 0}</strong>
                  </div>
                </div>
                <div className="evaluation-candidate-card compact-metrics">
                  <span className="evaluation-candidate-label">Interview Coverage</span>
                  <div className="evaluation-mini-metric">
                    <span>Mandatory</span>
                    <strong>{mandatoryStatus}</strong>
                  </div>
                  <div className="evaluation-mini-metric">
                    <span>Coding</span>
                    <strong>{codingPhaseStatus}</strong>
                  </div>
                  <div className="evaluation-mini-metric">
                    <span>Current phase</span>
                    <strong>{currentStageLabel}</strong>
                  </div>
                </div>
              </div>
              <div className="evaluation-summary-box compact">
                <strong>Interview Summary</strong>
                <p>
                  {reportSummary || "No evaluation generated yet. Run the report once the interview evidence is ready."}
                </p>
              </div>
            </article>

            <div className="evaluation-detail-grid">
              <article className="evaluation-panel-card evaluation-score-card">
                <div className="coding-header">
                  <div>
                    <h2>Scorecard</h2>
                    <p>Structured scoring across the key interview dimensions.</p>
                  </div>
                </div>
                <div className="evaluation-score-grid">
                  {[
                    "technical_depth",
                    "communication",
                    "credibility",
                    "coding",
                    "behavioral",
                    "proctoring",
                    "overall",
                  ].map((key) => (
                    <div key={key} className="evaluation-score-item">
                      <span>{key.replaceAll("_", " ")}</span>
                      <strong>{reportScores[key] ?? "-"}</strong>
                    </div>
                  ))}
                </div>
              </article>

              <article className="evaluation-panel-card evaluation-strengths-card">
                <div className="coding-header">
                  <div>
                    <h2>Strengths</h2>
                    <p>Positive signals identified in the evaluation report.</p>
                  </div>
                </div>
                <ul className="evaluation-list">
                  {(evaluationReport?.report?.strengths || []).map((item, index) => (
                    <li key={`strength-${index}`}>{item}</li>
                  ))}
                  {!evaluationReport?.report?.strengths?.length ? <li>No strengths listed yet.</li> : null}
                </ul>
              </article>

              <article className="evaluation-panel-card evaluation-opportunity-card">
                <div className="coding-header">
                  <div>
                    <h2>Opportunity</h2>
                    <p>Growth areas, evidence gaps, or interview follow-up needs.</p>
                  </div>
                </div>
                <ul className="evaluation-list">
                  {(evaluationReport?.report?.concerns || []).map((item, index) => (
                    <li key={`concern-${index}`}>{item}</li>
                  ))}
                  {!evaluationReport?.report?.concerns?.length ? <li>No concerns listed yet.</li> : null}
                </ul>
              </article>
            </div>

            <article className="evaluation-panel-card evaluation-coverage-card">
              <div className="coding-header">
                <div>
                  <h2>Coding And Mandatory Coverage</h2>
                  <p>High-level assessment of coding evidence and required-question completion.</p>
                </div>
              </div>
              <div className="evaluation-detail-block">
                <strong>Coding assessment</strong>
                <p>{evaluationReport?.report?.coding_assessment || "No coding assessment generated yet."}</p>
              </div>
              <div className="evaluation-detail-block">
                <strong>Mandatory question coverage</strong>
                <p>{evaluationReport?.report?.mandatory_question_coverage || "No mandatory coverage summary generated yet."}</p>
              </div>
            </article>
          </section>
        ) : (
          <section className={`call-layout ${IS_TECHNICAL_MODE ? "technical-call-layout" : ""}`}>
            <div className="participants-sidebar">
              <div className="sidebar-header">
                <h2>Participants</h2>
                <span className="count-badge">{participants.length + 1}</span>
              </div>
              <div className="participants-list">
                <div className="participant-item self">
                  <div className="avatar-small">You</div>
                  <div className="participant-info">
                    <div className="p-name">{userName || "Visitor"} (You)</div>
                    <div className="p-role">{userRole}</div>
                  </div>
                  {candidateSpeaking && <span className="speaking-indicator" />}
                </div>
                {participants.map(p => (
                  <div key={p.identity} className="participant-item">
                     <div className={`avatar-small ${p.role === 'agent' ? 'agent' : ''}`}>
                        {p.name.substring(0, 2).toUpperCase()}
                     </div>
                     <div className="participant-info">
                        <div className="p-name">{p.name}</div>
                        <div className="p-role">{p.role}</div>
                     </div>
                     {p.isSpeaking && <span className="speaking-indicator" />}
                  </div>
                ))}
              </div>
            </div>
            <div className="stage-column">
              <article className={`stage-card agent ${(agentSpeaking || agentThinking) ? "active-speaker" : ""}`}>
                <div className="stage-header">
                  <div className="participant-profile">
                    <div className="avatar avatar-agent" aria-label="Agent avatar">
                      <span className="avatar-head" />
                      <span className="avatar-body" />
                    </div>
                    <div>
                    <div className="participant-title">{AGENT_TILE_TITLE}</div>
                    <div className="participant-subtitle">
                        {agentSpeaking
                          ? "Speaking"
                          : agentThinking
                            ? "Thinking..."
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
                  <span className={`presence-dot ${(agentSpeaking || agentThinking) ? "live" : ""}`} />
                </div>

                <div className="stage-placeholder">
                  {agentJoining ? (
                    <div className="loader-badge" aria-live="polite">
                      <span className="loader-dot" />
                      <span>{AGENT_DISPLAY_NAME} is joining the conversation</span>
                    </div>
                  ) : null}
                  <div className="agent-stage-surface" aria-label="Agent conversational avatar">
                    <div className="agent-stage-glow" />
                    <div className="agent-stage-avatar-frame">
                      <div className="stage-avatar agent-stage-avatar">
                        <span className="stage-avatar-head" />
                        <span className="stage-avatar-body" />
                        <span className="stage-avatar-ring" />
                      </div>
                    </div>
                    <div className="agent-stage-nameplate">
                      <span>{AGENT_DISPLAY_NAME}</span>
                      <strong>{agentSpeaking ? "Speaking live" : agentThinking ? "Thinking" : "Ready"}</strong>
                    </div>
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
                  {IS_TECHNICAL_MODE ? (
                    <video
                      ref={candidateVideoRef}
                      className={`candidate-video-preview ${proctoringState.previewEnabled ? "live" : ""}`}
                      autoPlay
                      muted
                      playsInline
                    />
                  ) : null}
                  {!IS_TECHNICAL_MODE || !proctoringState.previewEnabled ? (
                    <div className="candidate-stage-surface" aria-label="Candidate preview placeholder">
                      <div className="stage-avatar candidate-stage-avatar">CA</div>
                      <div className="candidate-stage-nameplate">
                        <span>Candidate</span>
                        <strong>{candidateListening ? "Connected" : "Awaiting join"}</strong>
                      </div>
                    </div>
                  ) : null}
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
                  <h2>{CONVERSATION_TITLE}</h2>
                  <p>{CONVERSATION_SUBTITLE}</p>
                </div>
              </div>

              <div className="conversation-body" ref={conversationBodyRef}>
                {transcriptEntries.length ? (
                  <>
                    {transcriptEntries.slice(-16).map((entry, index) => (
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
                    ))}
                    {agentThinking ? (
                      <div className="message agent pending">
                        <div className="message-meta">
                          <span>{AGENT_TILE_TITLE}</span>
                          <span>Thinking</span>
                        </div>
                        <div className="message-bubble thinking-bubble">
                          <span className="thinking-dot" />
                          <span className="thinking-dot" />
                          <span className="thinking-dot" />
                        </div>
                      </div>
                    ) : null}
                  </>
                ) : (
                  <div className="empty-state">
                    {IS_TECHNICAL_MODE
                      ? "Start the interview to begin the technical session."
                      : "Start the candidate channel to begin the conversation."}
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
        )}
        <div ref={audioContainerRef} className="hidden-audio" />
            </div> {/* End main-content */}
        </main>
      )}
    </div>
  );
}

export default App;
