"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import SakiCorePage from "./SakiCorePage";
import TopBar from "./TopBar";
import Sidebar from "./Sidebar";
import BrainPanel from "./BrainPanel";
import MessageBubble from "./MessageBubble";
import InputBox from "./InputBox";
import MemoryModal from "./MemoryModal";
import SettingsModal from "./SettingsModal";
import SkyBackground from "./SkyBackground";
import { AvatarWebSocketClient } from "../lib/avatarWebSocket";
import { WakeWordDetector } from "./core/engine/WakeWordDetector";
import { AvatarBehaviorCommand, AvatarPosture, EnvironmentInteractionKind, VisemeTrajectory } from "./avatar/types";
import { SakiVoicePlayer } from "./core/engine/SakiVoicePlayer";
import AvatarExperiencePage from "./avatar/AvatarExperiencePage";
import { LanguageMode, languageModeToSpeechLang } from "./LanguageSelector";
import { 
  streamChat, 
  executeVoiceTurn,
  synthesizeSpeechWithVisemes,
  triggerEnvironmentInteraction,
  interruptVoice,
  getHealth, 
  getBrainStatus, 
  getMemory, 
  getSettings, 
  saveSettings, 
  getConversations, 
  getConversation, 
  createConversation,
  subscribeToStateStream,
  submitCloudConsentDecision,
  ChatAttachment,
  CloudConsentChallenge,
  GroundingSource,
  GroupedConversations,
  BrainStatusData,
  AppSettings,
  SakiState,
  SakiEvent,
  VoiceTurnResponse
} from "../lib/api";

interface Message {
  id?: string;
  role: string;
  content: string;
  attachments?: ChatAttachment[];
  groundingSources?: GroundingSource[];
  retrievedAt?: string | null;
}

interface MemoryDataStructure {
  name?: string | null;
  interests?: string[];
  recent_mood?: string;
  categorized?: {
    projects?: Array<{ id?: string; content?: string; type?: string; importance?: number }>;
    preferences?: Array<{ id?: string; content?: string; type?: string; importance?: number }>;
    decisions?: Array<{ id?: string; content?: string; type?: string; importance?: number }>;
    facts?: Array<{ id?: string; content?: string; type?: string; importance?: number }>;
    progress?: Array<{ id?: string; content?: string; type?: string; importance?: number }>;
  };
  awareness?: {
    current_activity?: string;
    current_project?: string;
    conversation_mode?: string;
    emotional_state?: {
      emotion: string;
      intensity: number;
      confidence: number;
      cause: string;
      needs: string[];
    };
    social_energy?: {
      energy: number;
      warmth: number;
      playfulness: number;
      seriousness: number;
    };
  };
}

interface PipelineDiagnostics {
  stage: string;
  sttMs?: number;
  llmMs?: number;
  ttsMs?: number;
  totalMs?: number;
  model?: string;
  mode?: string;
  task?: string;
  emotion?: string;
  switched?: boolean;
}

export default function ChatWindow({ initialView = "chat" }: { initialView?: "chat" | "core" | "voice" | "avatar" }) {
  const [messages, setMessages] = useState<Message[]>([
    { role: "assistant", content: "Saki Core online. Neural matrix initialized. Ready for operations and dialogue. 🌸" }
  ]);
  const [isTyping, setIsTyping] = useState(false);
  const [sakiState, setSakiState] = useState<SakiState>("IDLE");
  const [sakiActivity, setSakiActivity] = useState<string>("");
  const [detectedLanguage, setDetectedLanguage] = useState<string | null>("en");
  const [isVoiceActive, setIsVoiceActive] = useState(false);
  const [lastTranscript, setLastTranscript] = useState<string>("");
  const [lastResponse, setLastResponse] = useState<string>("");
  const [diagnostics, setDiagnostics] = useState<PipelineDiagnostics | null>(null);
  const [pendingConsent, setPendingConsent] = useState<CloudConsentChallenge | null>(null);
  const [consentLocationInput, setConsentLocationInput] = useState("");
  const [isResolvingConsent, setIsResolvingConsent] = useState(false);
  
  // Primary Experience View: "chat" vs "voice" (Saki Core) vs "avatar" (Immersive 3D Room)
  const resolvedInitialView = initialView === "core" ? "voice" : initialView;
  const [activeView, setActiveView] = useState<"chat" | "core" | "voice" | "avatar">(resolvedInitialView);
  const [activeConvId, setActiveConvId] = useState<string>("default-session");
  
  // Layout toggles
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [isBrainOpen, setIsBrainOpen] = useState(false);
  const [isMemoryOpen, setIsMemoryOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [languageMode, setLanguageMode] = useState<LanguageMode>("AUTO");

  // 3D Avatar & Real-Time Sync States
  const [currentAnimation, setCurrentAnimation] = useState<string>("SAKI_idle_breathing");
  const [behaviorCommand, setBehaviorCommand] = useState<AvatarBehaviorCommand | null>(null);
  const [activeTrajectory, setActiveTrajectory] = useState<VisemeTrajectory | null>(null);
  const [posture, setPosture] = useState<AvatarPosture>("standing");
  const [listenTrigger, setListenTrigger] = useState<number>(0);
  const [audioEnergy] = useState<number>(0);
  const [currentAudioTime] = useState<number>(0);
  const [wsConnected, setWsConnected] = useState<boolean>(false);
  const [proactiveEnabled, setProactiveEnabled] = useState<boolean>(true);
  const [wakeWordAlert, setWakeWordAlert] = useState<string | null>(null);

  const avatarWsRef = useRef<AvatarWebSocketClient | null>(null);
  const wakeWordRef = useRef<WakeWordDetector | null>(null);
  const handleStopRef = useRef<(fromRemoteInterrupt?: boolean) => void>(() => {});
  const activeTurnIdRef = useRef<string | null>(null);
  const isVoiceActiveRef = useRef<boolean>(false);
  const isTypingRef = useRef<boolean>(false);
  const sakiStateRef = useRef<SakiState>("IDLE");
  const activeViewRef = useRef(activeView);
  const languageModeRef = useRef<LanguageMode>("AUTO");
  const hasInitializedConvRef = useRef<boolean>(false);
  const hasUserInteractedRef = useRef<boolean>(false);

  useEffect(() => {
    isVoiceActiveRef.current = isVoiceActive;
  }, [isVoiceActive]);

  useEffect(() => {
    isTypingRef.current = isTyping;
  }, [isTyping]);

  useEffect(() => {
    sakiStateRef.current = sakiState;
  }, [sakiState]);

  useEffect(() => {
    activeViewRef.current = activeView;
  }, [activeView]);

  useEffect(() => {
    languageModeRef.current = languageMode;
  }, [languageMode]);

  const switchView = useCallback((nextView: "chat" | "voice" | "avatar") => {
    setActiveView(nextView);
    if (typeof window !== "undefined") {
      const targetPath = nextView === "chat" ? "/" : `/${nextView}`;
      if (window.location.pathname !== targetPath) {
        window.history.replaceState(null, "", targetPath);
      }
    }
  }, []);

  // Responsive sidebar check
  useEffect(() => {
    const handleResize = () => {
      if (typeof window !== "undefined" && window.innerWidth < 1024) {
        setIsSidebarOpen(false);
      }
    };
    const timer = setTimeout(handleResize, 0);
    window.addEventListener("resize", handleResize);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("resize", handleResize);
    };
  }, []);

  // Avatar WebSocket Bridge Connection (SakiAvatarViewport reads SakiVoicePlayer clock directly at 60Hz)
  useEffect(() => {
    const wsClient = new AvatarWebSocketClient(
      activeConvId,
      "desktop_nextjs_client",
      {
        onConnected: () => {
          setWsConnected(true);
        },
        onDisconnected: () => {
          setWsConnected(false);
        },
        onVisemes: (traj) => {
          if (traj.turn_id && activeTurnIdRef.current && traj.turn_id !== activeTurnIdRef.current) {
            return;
          }
          setActiveTrajectory(traj);
        },
        onBehavior: (cmd) => {
          if (cmd.turn_id && activeTurnIdRef.current && cmd.turn_id !== activeTurnIdRef.current) {
            return;
          }
          setBehaviorCommand(cmd);
          if (cmd.state) {
            const tgt = cmd.state as SakiState;
            setSakiState(tgt === "SPEAKING" && !SakiVoicePlayer.getInstance().getIsPlaying() ? "THINKING" : tgt);
          }
          if (cmd.posture === "seated" || cmd.posture === "standing") {
            setPosture(cmd.posture);
          }
          const clip = cmd.animation_id || cmd.clip;
          if (clip) {
            setCurrentAnimation(clip);
          }
        },
        onProactive: (cmd) => {
          setBehaviorCommand(cmd);
          const clip = cmd.animation_id || cmd.clip;
          if (clip) {
            setCurrentAnimation(clip);
          }
        },
        onInterrupted: (tid) => {
          if (tid && activeTurnIdRef.current && tid !== activeTurnIdRef.current) {
            return;
          }
          handleStopRef.current(true);
        },
      }
    );

    wsClient.connect();
    avatarWsRef.current = wsClient;

    return () => {
      wsClient.disconnect();
    };
  }, [activeConvId]);

  const syncAvatarPhase = useCallback(
    async (phase: "LISTENING" | "IDLE", micState: string = "granted") => {
      if (phase === "LISTENING") {
        setSakiState("LISTENING");
        setSakiActivity("Listening...");
      } else if (!SakiVoicePlayer.getInstance().getIsPlaying()) {
        setSakiState((prev) => (prev === "LISTENING" ? "IDLE" : prev));
      }
      try {
        const host = typeof window !== "undefined" ? window.location.hostname : "127.0.0.1";
        await fetch(`http://${host}:8000/api/v1/saki/behavior/phase`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ phase, conversation_id: activeConvId, mic_state: micState }),
        });
      } catch {
        // Non-fatal offline fallback
      }
    },
    [activeConvId]
  );

  const toggleProactiveBehavior = useCallback(async () => {
    const nextVal = !proactiveEnabled;
    setProactiveEnabled(nextVal);
    try {
      const host = typeof window !== "undefined" ? window.location.hostname : "127.0.0.1";
      await fetch(`http://${host}:8000/api/v1/saki/behavior/proactive/config`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: nextVal }),
      });
    } catch {
      // ignore offline
    }
  }, [proactiveEnabled]);

  // Controlled zero-LLM autonomous idle micro-reaction evaluator in Avatar mode
  useEffect(() => {
    if (activeView !== "avatar" || !proactiveEnabled || sakiState !== "IDLE" || isTyping) return;
    const host = typeof window !== "undefined" ? window.location.hostname : "127.0.0.1";
    const timer = setInterval(() => {
      fetch(`http://${host}:8000/api/v1/saki/behavior/proactive/evaluate?conversation_id=${encodeURIComponent(activeConvId)}`, {
        method: "POST",
      }).catch(() => {});
    }, 8000);
    return () => clearInterval(timer);
  }, [activeView, proactiveEnabled, sakiState, isTyping, activeConvId]);

  // Local "Hey Saki" Wake-Word Engine (active only while IDLE in interactive Voice/Avatar views)
  useEffect(() => {
    const detector = new WakeWordDetector({
      wakeWords: ["hey saki", "hi saki", "okay saki"],
      onWakeWord: (kw) => {
        if (
          isVoiceActiveRef.current ||
          isTypingRef.current ||
          sakiStateRef.current !== "IDLE" ||
          activeViewRef.current === "chat"
        ) {
          return;
        }
        console.log(`[ChatWindow] Wake-word triggered: "${kw}"`);
        setWakeWordAlert(`"Hey Saki" detected! Listening...`);
        setTimeout(() => setWakeWordAlert(null), 3500);

        setIsVoiceActive(true);
        setSakiState("LISTENING");
        setSakiActivity("Listening via 'Hey Saki' activation...");
        syncAvatarPhase("LISTENING", "granted");
        setListenTrigger((prev) => prev + 1);
      },
    });

    detector.setMuted(true);
    wakeWordRef.current = detector;

    return () => {
      detector.destroy();
      wakeWordRef.current = null;
    };
  }, [syncAvatarPhase]);

  useEffect(() => {
    const detector = wakeWordRef.current;
    if (!detector) return;

    const inInteractiveVoiceView = activeView === "voice" || activeView === "core" || activeView === "avatar";
    const shouldMute = !inInteractiveVoiceView || isVoiceActive || isTyping || sakiState !== "IDLE";
    if (shouldMute) {
      detector.setMuted(true);
      return;
    }

    // Brief settle delay after returning to IDLE so speaker echo never self-triggers wake word
    const timer = setTimeout(() => {
      if (
        !isVoiceActiveRef.current &&
        !isTypingRef.current &&
        sakiStateRef.current === "IDLE" &&
        (activeViewRef.current === "voice" || activeViewRef.current === "core" || activeViewRef.current === "avatar")
      ) {
        detector.setMuted(false);
      }
    }, 450);

    return () => clearTimeout(timer);
  }, [activeView, isVoiceActive, isTyping, sakiState]);

  // System & Telemetry Data
  const [healthStatus, setHealthStatus] = useState<"Online" | "Degraded" | "Offline">("Online");
  const [brainStatus, setBrainStatus] = useState<BrainStatusData | null>(null);
  const [userMemory, setUserMemory] = useState<MemoryDataStructure | null>(null);
  const [conversations, setConversations] = useState<GroupedConversations>({ today: [], yesterday: [], last_7_days: [], older: [] });
  const [appSettings, setAppSettings] = useState<AppSettings>({
    theme: "night_sky",
    core_quality: "auto",
    core_opacity: 0.85,
    reduced_animation: false,
    audio_sensitivity: 1.0,
    voice_speed: 1.0,
    system_volume: 1.0,
    stt_model: "whisper-tiny",
    tts_voice: "af_heart"
  });

  const abortControllerRef = useRef<AbortController | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const isNight = appSettings.theme === "night_sky";

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isTyping]);

  // Load telemetry & conversations
  const refreshSystemData = useCallback(async () => {
    try {
      const [h, b, m, s, c] = await Promise.all([
        getHealth(),
        getBrainStatus(),
        getMemory(),
        getSettings(),
        getConversations()
      ]);
      if (h?.status) setHealthStatus(h.status);
      if (b) setBrainStatus(b);
      if (m) setUserMemory(m as MemoryDataStructure);
      if (s) setAppSettings((prev) => ({ ...prev, ...s }));
      if (c) setConversations(c);
      if (c?.active_id && !hasInitializedConvRef.current && !hasUserInteractedRef.current) {
        setActiveConvId(c.active_id);
        hasInitializedConvRef.current = true;
        try {
          const detail = await getConversation(c.active_id);
          if (!hasUserInteractedRef.current && detail?.messages && detail.messages.length > 0) {
            setMessages(detail.messages);
          }
        } catch {
          // Keep default welcome message on first-run empty history
        }
      }
    } catch (e) {
      console.warn("Telemetry fetch error:", e);
    }
  }, []);

  useEffect(() => {
    const initialTimer = setTimeout(refreshSystemData, 0);
    const interval = setInterval(() => {
      if (activeViewRef.current === "chat") {
        refreshSystemData();
      }
    }, 10000);
    return () => {
      clearTimeout(initialTimer);
      clearInterval(interval);
    };
  }, [refreshSystemData]);

  // SSE State Subscription (never let backend premature IDLE stomp active browser audio playback)
  useEffect(() => {
    const unsubscribe = subscribeToStateStream((event: SakiEvent) => {
      if (event.state) {
        if (event.state === "IDLE" && SakiVoicePlayer.getInstance().getIsPlaying()) {
          return;
        }
        if (event.state === "SPEAKING" && !SakiVoicePlayer.getInstance().getIsPlaying()) {
          setSakiState("THINKING");
        } else {
          setSakiState(event.state);
        }
      }
      if (event.activity) {
        setSakiActivity(event.activity);
      }
      if (event.detected_language) {
        setDetectedLanguage(event.detected_language);
      }
    });
    return () => {
      unsubscribe();
    };
  }, []);

  const handleNewChat = useCallback(async () => {
    hasUserInteractedRef.current = true;
    try {
      const res = await createConversation();
      if (res) {
        setActiveConvId(res.id);
        setMessages([{ role: "assistant", content: "New Saki workspace session initialized. 🌸" }]);
        setDiagnostics(null);
        refreshSystemData();
      }
    } catch (err) {
      console.error("Failed to start new session", err);
    }
  }, [refreshSystemData]);

  const handleSelectConversation = useCallback(async (id: string) => {
    hasUserInteractedRef.current = true;
    try {
      const detail = await getConversation(id);
      if (detail) {
        setActiveConvId(detail.id);
        setMessages(
          detail.messages.length > 0 
            ? detail.messages 
            : [{ role: "assistant", content: `Session ${detail.title} restored. Ready.` }]
        );
      }
    } catch (err) {
      console.error("Failed to fetch conversation details", err);
    }
  }, []);

  const handleUpdateSettings = async (newSet: Partial<AppSettings>) => {
    setAppSettings((prev) => {
      const merged = { ...prev, ...newSet };
      saveSettings(merged).catch((e) => console.error("Save settings error:", e));
      return merged;
    });
  };

  const handleToggleVoice = () => {
    setIsVoiceActive((prev) => {
      const next = !prev;
      if (next && (activeViewRef.current === "avatar" || activeViewRef.current === "voice" || activeViewRef.current === "core")) {
        setListenTrigger((c) => c + 1);
      }
      return next;
    });
  };

  const handleRoomInteract = useCallback(
    async (interaction: EnvironmentInteractionKind) => {
      const res = await triggerEnvironmentInteraction(interaction, activeConvId);
      if (res?.command) {
        const cmd = res.command;
        setBehaviorCommand(cmd);
        const clip = cmd.animation_id || cmd.clip;
        if (clip) setCurrentAnimation(clip);
        if (cmd.posture === "seated" || cmd.posture === "standing") {
          setPosture(cmd.posture);
        } else if (interaction === "sit_chair") {
          setPosture("seated");
        } else if (interaction === "stand_up") {
          setPosture("standing");
        }
        if (cmd.state) {
          setSakiState(cmd.state as SakiState);
        }
      } else {
        // Optimistic offline fallback
        const nextPosture: AvatarPosture = interaction === "sit_chair" ? "seated" : "standing";
        const nextClip = interaction === "sit_chair" ? "SAKI_sit_down" : "SAKI_stand_up";
        setPosture(nextPosture);
        setCurrentAnimation(nextClip);
        setBehaviorCommand({
          clip: nextClip,
          animation_id: nextClip,
          posture: nextPosture,
          interaction_target: interaction === "sit_chair" ? "chair" : null,
          loop: false,
        });
      }
    },
    [activeConvId]
  );

  const handleStop = useCallback((fromRemoteInterrupt: boolean = false) => {
    activeTurnIdRef.current = null;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    // Instant voice barge-in / audio + viseme halt (< 10ms) and return cleanly to LISTENING
    SakiVoicePlayer.getInstance().stopPlayback(!fromRemoteInterrupt);
    setActiveTrajectory(null);
    if (!fromRemoteInterrupt) {
      interruptVoice(activeConvId).catch(() => {});
    }
    setIsTyping(false);
    isTypingRef.current = false;
    setCurrentAnimation("SAKI_gentle_nod");
    setSakiState("LISTENING");
    setSakiActivity("Interrupted — listening...");
  }, [activeConvId]);

  useEffect(() => {
    handleStopRef.current = handleStop;
  }, [handleStop]);

  // Unified voice turn handler (Faster-Whisper STT -> Saki Brain -> Kokoro TTS -> Web Audio Playback)
  const sendVoiceTurn = useCallback(async (audioBlob: Blob, audioBase64: string, explicitLanguageMode?: LanguageMode) => {
    if (!audioBase64 || audioBase64.trim().length === 0 || (audioBlob && audioBlob.size <= 44)) {
      console.warn(`[VAD Diagnostics] Ignored empty or degenerate audio payload (blobSize=${audioBlob?.size || 0}, base64Len=${audioBase64?.length || 0})`);
      return;
    }

    hasUserInteractedRef.current = true;
    const activeLangMode = explicitLanguageMode || languageModeRef.current;
    const turnId = `vturn_${Date.now()}_${Math.floor(Math.random() * 10000)}`;
    activeTurnIdRef.current = turnId;
    setActiveTrajectory(null);
    console.log(`[VAD Diagnostics] sendVoiceTurn called: turnId=${turnId}, audioBlobSize=${audioBlob?.size || 0} bytes, base64Length=${audioBase64.length}, lang=${activeLangMode}`);

    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    SakiVoicePlayer.getInstance().stopPlayback(false);

    setIsTyping(true);
    setSakiState("THINKING");
    setSakiActivity("Transcribing speech and reasoning through neural matrix...");

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const turnRes: VoiceTurnResponse | null = await executeVoiceTurn(
        audioBase64,
        activeConvId,
        appSettings.tts_voice || "af_heart",
        appSettings.voice_speed || 1.0,
        controller.signal,
        activeLangMode,
        turnId
      );

      if (controller.signal.aborted || activeTurnIdRef.current !== turnId || turnRes?.interrupted) {
        return;
      }

      if (turnRes && turnRes.success) {
        const transcript = turnRes.transcript?.trim();
        const responseText = turnRes.response_text?.trim();

        if (responseText) {
          setLastResponse(responseText);
        }

        if (transcript) {
          setLastTranscript(transcript);
          setMessages((prev) => [
            ...prev,
            { role: "user", content: transcript },
            { role: "assistant", content: responseText || "Voice turn processed." }
          ]);
        } else if (responseText && !transcript) {
          // Empty speech / unvoiced audio: avoid spamming empty turns if loop is continuous
          console.log("[VoiceLoop] Empty transcript returned; re-arming mic cleanly.");
        }

        if (turnRes.selected_model) {
          const langDisplay = turnRes.output_language && turnRes.detected_language !== turnRes.output_language
            ? `${turnRes.detected_language.toUpperCase()} → ${turnRes.output_language.toUpperCase()}`
            : (turnRes.detected_language || "en").toUpperCase();

          setDiagnostics({
            stage: "COMPLETE",
            sttMs: turnRes.latencies?.stt_latency_ms,
            llmMs: turnRes.latencies?.llm_latency_ms,
            ttsMs: turnRes.latencies?.tts_latency_ms,
            totalMs: turnRes.latencies?.total_latency_ms,
            model: turnRes.selected_model,
            task: turnRes.task_type,
            mode: langDisplay
          });
        }

        if (turnRes.detected_language) {
          setDetectedLanguage(turnRes.detected_language);
        }

        // Play Kokoro / Indic TTS speech audio in browser; only inject visemes + SPEAKING behavior once <audio>.onplay fires
        const shouldPlayAudio = Boolean(turnRes.audio_base64) && (Boolean(transcript) || !isVoiceActiveRef.current);
        if (shouldPlayAudio && turnRes.audio_base64) {
          const finishVoiceTurn = () => {
            if (activeTurnIdRef.current !== turnId) return;
            setActiveTrajectory(null);
            setSakiState("IDLE");
            setSakiActivity("Voice turn complete. Ready.");
            if (transcript) {
              refreshSystemData();
            }
            if (isVoiceActiveRef.current) {
              setTimeout(() => {
                if (isVoiceActiveRef.current && activeTurnIdRef.current === turnId) {
                  syncAvatarPhase("LISTENING", "granted");
                  setListenTrigger((c) => c + 1);
                } else {
                  syncAvatarPhase("IDLE", "granted");
                }
              }, 350);
            } else {
              syncAvatarPhase("IDLE", "granted");
            }
          };

          await SakiVoicePlayer.getInstance().playSpeech(
            turnRes.audio_base64,
            finishVoiceTurn,
            (err) => {
              console.warn("Audio playback error:", err);
              finishVoiceTurn();
            },
            () => {
              if (activeTurnIdRef.current !== turnId || controller.signal.aborted) {
                SakiVoicePlayer.getInstance().stopPlayback(false);
                return;
              }
              if (turnRes.behavior) {
                setBehaviorCommand(turnRes.behavior);
                const bClip = turnRes.behavior.animation_id || turnRes.behavior.clip;
                if (bClip) setCurrentAnimation(bClip);
                if (turnRes.behavior.posture === "seated" || turnRes.behavior.posture === "standing") {
                  setPosture(turnRes.behavior.posture);
                }
              }
              if (turnRes.viseme_trajectory) {
                setActiveTrajectory(turnRes.viseme_trajectory);
              }
              setSakiState("SPEAKING");
              setSakiActivity(`Saki speaking (${turnRes.voice_used || "af_heart"})...`);
            }
          );
        } else {
          if (turnRes.behavior) {
            setBehaviorCommand(turnRes.behavior);
            const bClip = turnRes.behavior.animation_id || turnRes.behavior.clip;
            if (bClip) setCurrentAnimation(bClip);
            if (turnRes.behavior.posture === "seated" || turnRes.behavior.posture === "standing") {
              setPosture(turnRes.behavior.posture);
            }
          }
          setActiveTrajectory(null);
          setSakiState("IDLE");
          setSakiActivity(transcript ? "Voice turn complete." : "No speech detected — ready.");
          if (transcript) {
            refreshSystemData();
          }
          if (isVoiceActiveRef.current) {
            setTimeout(() => {
              if (isVoiceActiveRef.current && activeTurnIdRef.current === turnId) {
                syncAvatarPhase("LISTENING", "granted");
                setListenTrigger((c) => c + 1);
              } else {
                syncAvatarPhase("IDLE", "granted");
              }
            }, 350);
          } else {
            syncAvatarPhase("IDLE", "granted");
          }
        }

        refreshSystemData();
      } else {
        const errDetail = turnRes?.error || "No speech detected in audio stream.";
        setMessages((prev) => [
          ...prev,
          { role: "assistant", content: `🎙️ ${errDetail} Please speak clearly into your microphone.` }
        ]);
        setSakiState("IDLE");
        setSakiActivity("Ready.");
        syncAvatarPhase("IDLE");
        if (isVoiceActiveRef.current) {
          setTimeout(() => {
            if (isVoiceActiveRef.current) {
              setListenTrigger((c) => c + 1);
            }
          }, 450);
        }
      }
    } catch (err: unknown) {
      if ((err as Error)?.name !== "AbortError") {
        setMessages((prev) => [
          ...prev,
          { role: "assistant", content: "⚠️ Error processing voice turn through local Saki brain." }
        ]);
        setSakiState("ERROR");
        setSakiActivity("Voice turn error.");
        if (isVoiceActiveRef.current) {
          setTimeout(() => {
            if (isVoiceActiveRef.current) {
              setSakiState("IDLE");
              setListenTrigger((c) => c + 1);
            }
          }, 900);
        }
      } else {
        setSakiState("IDLE");
      }
    } finally {
      setIsTyping(false);
      abortControllerRef.current = null;
    }
  }, [activeConvId, appSettings.tts_voice, appSettings.voice_speed, refreshSystemData, syncAvatarPhase]);

  const sendMessage = useCallback(async (text: string, attachments: ChatAttachment[] = [], explicitLanguageMode?: string) => {
    const trimmedInput = text;
    if (!trimmedInput.trim() && attachments.length === 0) return;
    if (isTypingRef.current) return;

    hasUserInteractedRef.current = true;
    const effectiveLanguageMode = explicitLanguageMode || languageModeRef.current;
    const turnId = `cturn_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    const assistantMsgId = `amsg_${turnId}`;
    activeTurnIdRef.current = turnId;
    setLastTranscript(trimmedInput);
    const userTurn: Message = { id: `umsg_${turnId}`, role: "user", content: trimmedInput, attachments };
    setMessages((prev) => [...prev, userTurn, { id: assistantMsgId, role: "assistant", content: "" }]);
    setIsTyping(true);
    isTypingRef.current = true;

    const hasImages = attachments.some(a => a.type?.startsWith("image/") || a.name?.match(/\.(png|jpg|jpeg|webp)$/i));
    setSakiState(hasImages ? "VISION" : "PROCESSING");
    setSakiActivity(hasImages ? "Inspecting attached visual artifact..." : "Reasoning and drafting response...");

    const controller = new AbortController();
    abortControllerRef.current = controller;

    const t0 = typeof performance !== "undefined" ? performance.now() : 0;
    let accumulatedText = "";
    const turnLangState: { tag: string | null } = { tag: null };
    let turnTtsMs = 0;

    try {
      await streamChat(
        trimmedInput,
        attachments,
        (token) => {
          if (activeTurnIdRef.current !== turnId || controller.signal.aborted) return;
          accumulatedText += token;
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMsgId
                ? { ...msg, content: msg.content + token }
                : msg
            )
          );
        },
        controller.signal,
        activeConvId,
        (event: SakiEvent) => {
          if (activeTurnIdRef.current !== turnId || controller.signal.aborted) return;
          if (event.state) {
            if (event.state === "SPEAKING" && !SakiVoicePlayer.getInstance().getIsPlaying()) {
              setSakiState("THINKING");
            } else {
              setSakiState(event.state);
            }
          }
          if (event.activity) setSakiActivity(event.activity);
          if (event.detected_language) {
            setDetectedLanguage(event.detected_language);
            turnLangState.tag = event.detected_language.toUpperCase();
          }
          if (event.selected_model || event.detected_emotion || event.detected_language) {
            setDiagnostics((prev) => ({
              stage: event.state || "STREAMING",
              model: event.selected_model || prev?.model,
              mode: turnLangState.tag || event.mode || event.task || prev?.mode,
              task: event.task || prev?.task,
              emotion: event.detected_emotion || prev?.emotion,
              switched: event.should_switch_model ?? prev?.switched,
              sttMs: undefined,
              ttsMs: undefined,
            }));
          }
        },
        effectiveLanguageMode,
        (finalText) => {
          if (activeTurnIdRef.current !== turnId || controller.signal.aborted) return;
          if (finalText.trim()) {
            accumulatedText = finalText;
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? { ...msg, content: finalText }
                  : msg
              )
            );
          }
        },
        turnId,
        (challenge) => {
          if (activeTurnIdRef.current !== turnId || controller.signal.aborted) return;
          setPendingConsent(challenge);
        }
      );

      if (activeTurnIdRef.current !== turnId || controller.signal.aborted) {
        return;
      }

      const elapsed = typeof performance !== "undefined" ? Math.round(performance.now() - t0) : 0;
      setDiagnostics((prev) => ({
        stage: "COMPLETE",
        llmMs: elapsed,
        ttsMs: turnTtsMs,
        totalMs: elapsed,
        model: prev?.model || brainStatus?.model || "phi3:latest",
        task: prev?.task || "chat",
        mode: turnLangState.tag || prev?.mode || "EN",
        emotion: prev?.emotion,
        switched: prev?.switched,
      }));

      if (accumulatedText.trim()) {
        setLastResponse(accumulatedText.trim());
      }

      let speechPlaybackStarted = false;

      // Speak response with 60 FPS viseme trajectory in Avatar mode, Voice mode, or when Continuous Voice is enabled
      if ((isVoiceActiveRef.current || activeViewRef.current === "avatar" || activeViewRef.current === "voice") && accumulatedText.trim()) {
        try {
          const ttsT0 = typeof performance !== "undefined" ? performance.now() : 0;
          const speechRes = await synthesizeSpeechWithVisemes(
            accumulatedText,
            appSettings.tts_voice || "af_heart",
            appSettings.voice_speed || 1.0,
            activeConvId,
            controller.signal,
            turnLangState.tag ? turnLangState.tag.toLowerCase() : languageModeToSpeechLang(effectiveLanguageMode)
          );
          turnTtsMs = typeof performance !== "undefined" ? Math.round(performance.now() - ttsT0) : 0;
          if (turnTtsMs > 0) {
            setDiagnostics((prev) => (prev ? { ...prev, ttsMs: turnTtsMs } : prev));
          }
          if (speechRes?.audioBase64) {
            const finishTextSpeech = () => {
              setActiveTrajectory(null);
              setSakiState("IDLE");
              setSakiActivity("Turn complete. Ready for next query.");
              refreshSystemData();
              if (isVoiceActiveRef.current) {
                setTimeout(() => {
                  if (isVoiceActiveRef.current) {
                    syncAvatarPhase("LISTENING", "granted");
                    setListenTrigger((c) => c + 1);
                  } else {
                    syncAvatarPhase("IDLE");
                  }
                }, 500);
              } else {
                syncAvatarPhase("IDLE");
              }
            };

            speechPlaybackStarted = await SakiVoicePlayer.getInstance().playSpeech(
              speechRes.audioBase64,
              finishTextSpeech,
              finishTextSpeech,
              () => {
                if (controller.signal.aborted) {
                  SakiVoicePlayer.getInstance().stopPlayback(false);
                  return;
                }
                if (speechRes.visemeTrajectory) {
                  setActiveTrajectory(speechRes.visemeTrajectory);
                }
                setSakiState("SPEAKING");
                setSakiActivity(`Saki speaking (${appSettings.tts_voice || "af_heart"})...`);
              }
            );
          }
        } catch (e) {
          console.warn("TTS playback failed:", e);
        }
      }

      setIsTyping(false);
      isTypingRef.current = false;
      if (!speechPlaybackStarted) {
        setActiveTrajectory(null);
        setSakiState("IDLE");
        setSakiActivity("Turn complete. Ready for next query.");
        syncAvatarPhase("IDLE");
        refreshSystemData();
      }
    } catch (err: unknown) {
      if ((err as Error)?.name !== "AbortError") {
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantMsgId
              ? { ...msg, content: "Connection error communicating with local Saki service." }
              : msg
          )
        );
        setSakiState("ERROR");
      } else {
        setSakiState("IDLE");
      }
      setIsTyping(false);
      isTypingRef.current = false;
    } finally {
      isTypingRef.current = false;
      abortControllerRef.current = null;
    }
  }, [activeConvId, appSettings.tts_voice, appSettings.voice_speed, brainStatus?.model, refreshSystemData, syncAvatarPhase]);

  const handleRetry = () => {
    const lastUserMsg = [...messages].reverse().find((m) => m.role === "user");
    if (lastUserMsg) {
      sendMessage(lastUserMsg.content, lastUserMsg.attachments || []);
    }
  };

  return (
    <div 
      className={`flex h-screen w-screen overflow-hidden font-sans relative select-none ${
        isNight ? "text-slate-100" : "text-slate-900"
      }`}
      data-theme={appSettings.theme}
      suppressHydrationWarning
    >
      {/* ========================================================================= */}
      {/* PRIMARY VIEW: IMMERSIVE 3D AVATAR EXPERIENCE (Dedicated Virtual Human)    */}
      {/* ========================================================================= */}
      {activeView === "avatar" ? (
        <AvatarExperiencePage
          sakiState={sakiState}
          sakiActivity={sakiActivity}
          posture={posture}
          listenTrigger={listenTrigger}
          isVoiceActive={isVoiceActive}
          onToggleVoice={handleToggleVoice}
          onVoiceTurn={sendVoiceTurn}
          onSendMessage={(text, lang) => sendMessage(text, [], lang || languageMode)}
          onRoomInteract={handleRoomInteract}
          onInterrupt={handleStop}
          onSwitchToChat={() => switchView("chat")}
          onSwitchToVoice={() => switchView("voice")}
          languageMode={languageMode}
          onChangeLanguageMode={setLanguageMode}
          lastTranscript={lastTranscript}
          lastResponse={lastResponse}
          messages={messages}
          activeTrajectory={activeTrajectory}
          audioEnergy={audioEnergy}
          currentAudioTime={currentAudioTime}
          currentAnimation={currentAnimation}
          behaviorCommand={behaviorCommand}
          proactiveEnabled={proactiveEnabled}
          onToggleProactive={toggleProactiveBehavior}
          wsConnected={wsConnected}
          onPhaseSync={syncAvatarPhase}
          appSettings={appSettings}
          onUpdateSettings={handleUpdateSettings}
          onOpenSettings={() => setIsSettingsOpen(true)}
        />
      ) : activeView === "core" || activeView === "voice" ? (
        <SakiCorePage
          sakiState={sakiState}
          sakiActivity={sakiActivity}
          detectedLanguage={detectedLanguage}
          languageMode={languageMode}
          onChangeLanguageMode={setLanguageMode}
          listenTrigger={listenTrigger}
          appSettings={appSettings}
          brainStatus={brainStatus}
          activeProject={userMemory?.awareness?.current_project}
          activeModel={diagnostics?.model || brainStatus?.model || "phi3:latest"}
          conversationMode={diagnostics?.mode || userMemory?.awareness?.conversation_mode || "casual"}
          userMood={userMemory?.awareness?.emotional_state?.emotion || "receptive"}
          isVoiceActive={isVoiceActive}
          onToggleVoice={handleToggleVoice}
          onVoiceTurn={sendVoiceTurn}
          onPhaseSync={syncAvatarPhase}
          onInterrupt={handleStop}
          onSwitchToChat={() => switchView("chat")}
          onSwitchToAvatar={() => switchView("avatar")}
          onOpenBrain={() => setIsBrainOpen(true)}
          onOpenSettings={() => setIsSettingsOpen(true)}
          onOpenMemory={() => setIsMemoryOpen(true)}
          lastTranscript={lastTranscript}
          lastResponse={lastResponse}
        />
      ) : (
        /* ======================================================================= */
        /* PRIMARY VIEW 2: CHAT PAGE (Everyday Workspace, Clear Sky & Dark Themes)  */
        /* ======================================================================= */
        <>
          {/* Dynamic Multi-Layered Environment Subsystem (Sprint 13) */}
          <SkyBackground
            theme={appSettings.theme}
            reducedMotion={appSettings.reduced_animation}
          />

          {/* Main 3-Zone Workstation Layout */}
          <div className="flex h-full w-full overflow-hidden relative z-10">
            
            {/* Zone 1: Left Navigation & Control Panel */}
            <Sidebar
              isOpen={isSidebarOpen}
              onClose={() => setIsSidebarOpen(false)}
              conversations={conversations}
              activeConversationId={activeConvId}
              onSelectConversation={handleSelectConversation}
              onNewChat={handleNewChat}
              onOpenMemory={() => setIsMemoryOpen(true)}
              onOpenSettings={() => setIsSettingsOpen(true)}
              onOpenProjects={() => setIsMemoryOpen(true)}
              onToggleVoice={handleToggleVoice}
              isVoiceActive={isVoiceActive}
              activeProject={userMemory?.awareness?.current_project}
              theme={appSettings.theme}
              activeView={activeView}
              onSelectView={switchView}
            />

            {/* Zone 2: Central Everyday Conversation Stage (No Core in Background) */}
            <div className="flex-1 flex flex-col h-full overflow-hidden relative">
              
              {/* Top Bar HUD */}
              <TopBar
                theme={appSettings.theme}
                onToggleTheme={() => handleUpdateSettings({ theme: isNight ? "clear_sky" : "night_sky" })}
                isSidebarOpen={isSidebarOpen}
                onToggleSidebar={() => setIsSidebarOpen(!isSidebarOpen)}
                isBrainOpen={isBrainOpen}
                onToggleBrain={() => setIsBrainOpen(!isBrainOpen)}
                healthStatus={healthStatus}
                mode={brainStatus?.mode || userMemory?.awareness?.conversation_mode || "casual"}
                activeProject={userMemory?.awareness?.current_project}
                sakiState={sakiState}
                sakiActivity={sakiActivity}
                detectedLanguage={detectedLanguage}
                isVoiceActive={isVoiceActive}
                onToggleVoice={handleToggleVoice}
                activeView={activeView}
                onSelectView={switchView}
              />

              {/* Wake-Word Alert Badge */}
              {wakeWordAlert && (
                <div className="absolute top-16 left-1/2 -translate-x-1/2 z-50 flex items-center gap-2 px-4 py-2 rounded-full bg-cyan-950/90 border border-cyan-400 text-cyan-200 text-xs font-mono shadow-[0_0_20px_rgba(34,211,238,0.4)] animate-in fade-in zoom-in-95 duration-200">
                  <span className="w-2 h-2 rounded-full bg-cyan-400 animate-ping" />
                  <span className="font-bold">{wakeWordAlert}</span>
                </div>
              )}

              {/* Main Workspace Stage: Conversation + 3D Avatar Companion */}
              <div className="flex-1 flex flex-col lg:flex-row h-full overflow-hidden relative">
                {/* Conversation Stream */}
                <main className="flex-1 overflow-y-auto px-4 py-6 md:px-8 space-y-3.5 z-1 pb-36 scroll-smooth">
                <div className="max-w-3xl w-full mx-auto space-y-3">
                  {messages.map((m, i) => (
                    <MessageBubble 
                      key={m.id || i} 
                      role={m.role} 
                      text={m.content} 
                      attachments={m.attachments} 
                      groundingSources={m.groundingSources}
                      retrievedAt={m.retrievedAt}
                      theme={appSettings.theme}
                      onRetry={i === messages.length - 1 && m.role === "assistant" ? handleRetry : undefined}
                    />
                  ))}

                  {pendingConsent && (
                    <div className={`p-4 rounded-2xl border backdrop-blur-md space-y-2.5 animate-slide-up ${
                      isNight
                        ? "bg-slate-950/90 border-amber-400/50 text-slate-100 shadow-[0_0_24px_rgba(251,191,36,0.18)]"
                        : "bg-white/95 border-amber-400 text-slate-900 shadow-lg"
                    }`}>
                      <div className="flex items-center justify-between text-[11px] font-mono">
                        <span className="font-bold text-amber-400">EXTERNAL CLOUD PERMISSION REQUIRED (DEFAULT: DENIED)</span>
                        <span className="opacity-75">{pendingConsent.provider.toUpperCase()} · {pendingConsent.tools.join(", ")}</span>
                      </div>
                      <p className="text-xs opacity-90">{pendingConsent.reason_local_insufficient}</p>
                      <div className={`p-2 rounded-lg text-[11px] font-mono border ${isNight ? "bg-slate-900/90 border-slate-700" : "bg-slate-50 border-slate-200"}`}>
                        <div><strong>Sanitized payload to transmit:</strong> {pendingConsent.transmitted_payload}</div>
                        <div className="opacity-70 mt-1"><strong>Excluded:</strong> {pendingConsent.excluded_data.join(", ")}</div>
                      </div>
                      {pendingConsent.location_permission_required && (
                        <input
                          type="text"
                          value={consentLocationInput}
                          onChange={(e) => setConsentLocationInput(e.target.value)}
                          placeholder="Optional city or area (e.g., Bengaluru) — coordinates are never sent by default"
                          className={`w-full px-3 py-1.5 rounded-lg border text-xs ${
                            isNight ? "bg-slate-900 border-slate-700 text-slate-100" : "bg-white border-slate-300 text-slate-900"
                          }`}
                        />
                      )}
                      <div className="flex items-center gap-2 pt-1">
                        <button
                          disabled={isResolvingConsent}
                          onClick={async () => {
                            const challenge = pendingConsent;
                            if (!challenge) return;
                            setIsResolvingConsent(true);
                            const dec = await submitCloudConsentDecision({
                              consent_id: challenge.consent_id,
                              action: "approve",
                              conversation_id: activeConvId,
                              approved_location: consentLocationInput.trim() || undefined,
                              share_location: Boolean(consentLocationInput.trim()),
                              enable_tts: activeViewRef.current !== "chat",
                              voice: appSettings.tts_voice || "af_heart",
                              speed: appSettings.voice_speed || 1.0,
                            });
                            setPendingConsent(null);
                            setConsentLocationInput("");
                            setIsResolvingConsent(false);
                            if (dec?.response) {
                              setMessages((prev) => [
                                ...prev,
                                {
                                  id: `consent_ok_${Date.now()}`,
                                  role: "assistant",
                                  content: dec.response,
                                  groundingSources: dec.grounding_sources || [],
                                  retrievedAt: dec.retrieved_at || null,
                                },
                              ]);
                            }
                          }}
                          className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-white transition disabled:opacity-50"
                        >
                          {isResolvingConsent ? "Querying Gemini..." : "Approve & Search Cloud"}
                        </button>
                        <button
                          disabled={isResolvingConsent}
                          onClick={async () => {
                            const challenge = pendingConsent;
                            if (!challenge) return;
                            setIsResolvingConsent(true);
                            const dec = await submitCloudConsentDecision({
                              consent_id: challenge.consent_id,
                              action: "decline",
                              conversation_id: activeConvId,
                            });
                            setPendingConsent(null);
                            setConsentLocationInput("");
                            setIsResolvingConsent(false);
                            if (dec?.response) {
                              setMessages((prev) => [
                                ...prev,
                                {
                                  id: `consent_no_${Date.now()}`,
                                  role: "assistant",
                                  content: dec.response,
                                },
                              ]);
                            }
                          }}
                          className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition disabled:opacity-50 ${
                            isNight ? "border-slate-600 text-slate-300 hover:bg-slate-800" : "border-slate-300 text-slate-700 hover:bg-slate-100"
                          }`}
                        >
                          Decline — Stay Local
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Empty Chat Starter Chips */}
                  {messages.length <= 1 && (
                    <div className="pt-6 pb-2 space-y-3 animate-slide-up">
                      <div className={`hud-label text-center text-[10px] ${isNight ? "text-cyan-400/80" : "text-sky-800 font-bold"}`}>
                        Quick Operational Inquiries
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                        {[
                          { icon: "⚡", title: "Analyze Codebase", query: "Can you inspect the active workspace architecture and summarize module interfaces?" },
                          { icon: "🎙️", title: "Real-Time Voice Test", query: "Let's test voice synthesis and real-time interruption pipeline." },
                          { icon: "🧠", title: "Memory & Cognitive State", query: "What projects and user preferences do you currently retain in your memory vault?" },
                          { icon: "🌐", title: "Atmosphere & Theme", query: "How does Clear Sky render procedural drifting clouds and light glassmorphism?" },
                        ].map((item, idx) => (
                          <button
                            key={idx}
                            onClick={() => sendMessage(item.query, [])}
                            className={`p-3 rounded-xl hud-card border text-left transition group ${
                              isNight
                                ? "border-cyan-500/20 hover:border-cyan-400/50"
                                : "border-sky-300 hover:border-sky-500 hover:shadow-md bg-white/75"
                            }`}
                          >
                            <div className="flex items-center gap-2 mb-1">
                              <span className="text-sm">{item.icon}</span>
                              <span className={`text-xs font-bold transition ${isNight ? "text-slate-200 group-hover:text-cyan-300" : "text-slate-900 group-hover:text-sky-800"}`}>
                                {item.title}
                              </span>
                            </div>
                            <p className={`text-[11px] truncate font-mono ${isNight ? "text-slate-400" : "text-slate-600"}`}>
                              {item.query}
                            </p>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                  
                  {/* Streaming Typing Indicator */}
                  {isTyping && (
                    <div className="flex w-full mb-3 justify-start animate-slide-up">
                      <div className={`px-4 py-2.5 rounded-2xl rounded-tl-xs flex items-center gap-2.5 border backdrop-blur-md shadow-lg ${
                        isNight 
                          ? "border-cyan-500/30 bg-slate-950/80 shadow-[0_0_15px_rgba(56,189,248,0.2)]" 
                          : "border-sky-300/80 bg-white/90 shadow-[0_4px_20px_rgba(14,165,233,0.15)]"
                      }`}>
                        <div className="flex gap-1">
                          <span className={`animate-bounce inline-block w-1.5 h-1.5 rounded-full ${isNight ? "bg-cyan-400 shadow-[0_0_6px_#38bdf8]" : "bg-sky-500"}`} />
                          <span className={`animate-bounce inline-block w-1.5 h-1.5 rounded-full ${isNight ? "bg-cyan-400 shadow-[0_0_6px_#38bdf8]" : "bg-sky-500"}`} style={{ animationDelay: '0.2s' }} />
                          <span className={`animate-bounce inline-block w-1.5 h-1.5 rounded-full ${isNight ? "bg-cyan-400 shadow-[0_0_6px_#38bdf8]" : "bg-sky-500"}`} style={{ animationDelay: '0.4s' }} />
                        </div>
                        <span className={`text-[11px] font-mono animate-pulse ${isNight ? "text-cyan-300" : "text-sky-800 font-semibold"}`}>
                          Saki is synthesizing response...
                        </span>
                      </div>
                    </div>
                  )}
                  <div ref={messagesEndRef} />
                </div>
              </main>


            </div>

              {/* Bottom Floating Command Dock */}
              <footer className={`absolute bottom-0 left-0 right-0 p-4 z-10 pointer-events-auto bg-gradient-to-t ${
                isNight 
                  ? "from-[#0a0e1a]/95 via-[#0a0e1a]/70 to-transparent" 
                  : "from-sky-100/90 via-sky-100/60 to-transparent"
              }`}>
                <div className="max-w-3xl w-full mx-auto">
                  {/* Live Diagnostic Telemetry Bar */}
                  {diagnostics && (
                    <div className={`flex items-center justify-between mb-2 px-3 py-1.5 rounded-xl border text-[11px] font-mono backdrop-blur-md animate-slide-up shadow-sm ${
                      isNight
                        ? "bg-slate-950/85 border-cyan-500/30 text-slate-300 shadow-[0_0_12px_rgba(56,189,248,0.15)]"
                        : "bg-white/95 border-sky-300 text-sky-900 shadow-sm"
                    }`}>
                      <div className="flex items-center gap-2">
                        <span className="text-cyan-400 font-bold">⚡ SAKI BRAIN:</span>
                        <span className="font-semibold text-slate-100">{diagnostics.model || "phi3:latest"}</span>
                        {diagnostics.mode && <span className="opacity-70">({diagnostics.mode})</span>}
                        {diagnostics.emotion && diagnostics.emotion !== "neutral" && (
                          <span className="px-1.5 py-0.5 rounded bg-fuchsia-500/20 text-fuchsia-300 border border-fuchsia-500/30">
                            mood: {diagnostics.emotion}
                          </span>
                        )}
                        {diagnostics.switched && (
                          <span className="px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                            ⇄ switched
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-3 text-xs opacity-90">
                        {diagnostics.sttMs !== undefined && <span>STT: <b className="text-emerald-400">{diagnostics.sttMs.toFixed(0)}ms</b></span>}
                        {diagnostics.llmMs !== undefined && <span>LLM: <b className="text-cyan-300">{diagnostics.llmMs.toFixed(0)}ms</b></span>}
                        {diagnostics.ttsMs !== undefined && <span>TTS: <b className="text-purple-300">{diagnostics.ttsMs.toFixed(0)}ms</b></span>}
                        {diagnostics.totalMs !== undefined && <span>TOTAL: <b className="text-amber-300">{diagnostics.totalMs.toFixed(0)}ms</b></span>}
                      </div>
                    </div>
                  )}

                  <InputBox 
                    onSend={sendMessage} 
                    onVoiceTurn={sendVoiceTurn}
                    onStop={handleStop} 
                    isGenerating={isTyping} 
                    isVoiceActive={isVoiceActive}
                    theme={appSettings.theme}
                    selectedMicDeviceId={appSettings.selected_mic_device_id}
                    vadThreshold={appSettings.vad_threshold}
                    languageMode={languageMode}
                    onChangeLanguageMode={setLanguageMode}
                  />
                </div>
              </footer>
            </div>

            {/* Zone 3: Right Saki Brain & Telemetry HUD Panel */}
            <BrainPanel
              isOpen={isBrainOpen}
              onClose={() => setIsBrainOpen(false)}
              brainStatus={brainStatus}
              theme={appSettings.theme}
              sakiState={sakiState}
              sakiActivity={sakiActivity}
              detectedLanguage={detectedLanguage}
            />
          </div>
        </>
      )}

      {/* Modals */}
      <MemoryModal
        isOpen={isMemoryOpen}
        onClose={() => setIsMemoryOpen(false)}
        memoryData={userMemory}
        theme={appSettings.theme}
      />

      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        settings={appSettings}
        onUpdateSettings={handleUpdateSettings}
        onPreviewState={(st) => {
          setSakiState(st);
          setSakiActivity(`Previewing ${st} state`);
        }}
      />
    </div>
  );
}
