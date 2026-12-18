"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import SakiCore from "./core/SakiCore";
import { SakiState, BrainStatusData, AppSettings } from "../lib/api";
import { AudioRecorder } from "./core/engine/AudioRecorder";
import { SakiVoicePlayer } from "./core/engine/SakiVoicePlayer";
import { LanguageMode, LanguageSelector } from "./LanguageSelector";

export type VoiceColorState = "IDLE" | "LISTENING" | "THINKING" | "SPEAKING";

export function mapToVoiceColorState(sakiState: SakiState | string, isRecording: boolean, isAudioPlaying: boolean = false): VoiceColorState {
  if (isRecording || sakiState === "LISTENING") return "LISTENING";
  // Strict speaking mode rule: sound MUST actively come out of speaker to be SPEAKING
  if (isAudioPlaying) return "SPEAKING";
  if (
    sakiState === "SPEAKING" ||
    sakiState === "THINKING" ||
    sakiState === "PROCESSING" ||
    sakiState === "SEARCHING" ||
    sakiState === "VISION" ||
    sakiState === "REMEMBERING" ||
    sakiState === "ACTING"
  ) {
    return "THINKING";
  }
  return "IDLE";
}

interface SakiCorePageProps {
  sakiState: SakiState;
  sakiActivity?: string;
  detectedLanguage?: string | null;
  languageMode?: LanguageMode;
  onChangeLanguageMode?: (mode: LanguageMode) => void;
  appSettings: AppSettings;
  brainStatus?: BrainStatusData | null;
  activeProject?: string;
  activeModel?: string;
  conversationMode?: string;
  userMood?: string;
  onSelectModel?: (model: string) => void;
  listenTrigger?: number;
  isVoiceActive: boolean;
  onToggleVoice: () => void;
  onVoiceTurn?: (audioBlob: Blob, audioBase64: string, languageMode?: LanguageMode) => void;
  onPhaseSync?: (phase: "LISTENING" | "IDLE", micState?: string) => void;
  onInterrupt?: () => void;
  onSwitchToChat: () => void;
  onSwitchToAvatar?: () => void;
  onOpenBrain?: () => void;
  onOpenSettings: () => void;
  onOpenMemory?: () => void;
  lastTranscript?: string;
  lastResponse?: string;
}

export default function SakiCorePage({
  sakiState = "IDLE",
  languageMode = "AUTO",
  onChangeLanguageMode,
  appSettings,
  listenTrigger = 0,
  isVoiceActive = false,
  onToggleVoice,
  onVoiceTurn,
  onPhaseSync,
  onInterrupt,
  onSwitchToChat,
  onSwitchToAvatar,
  onOpenSettings,
}: SakiCorePageProps) {
  const [isRecording, setIsRecording] = useState(false);
  const [isSpeechDetected, setIsSpeechDetected] = useState(false);
  const [silenceRemainingSec, setSilenceRemainingSec] = useState<number | null>(null);
  const [micError, setMicError] = useState<string | null>(null);

  const recorderRef = useRef<AudioRecorder | null>(null);
  const lastListenTriggerRef = useRef(0);
  const isStartingRef = useRef(false);
  const pttHeldRef = useRef(false);
  const pttStartAtRef = useRef(0);
  const wasRecordingOnDownRef = useRef(false);
  const pendingStopAfterStartRef = useRef(false);
  const prevVoiceActiveRef = useRef(isVoiceActive);
  const isVoiceActiveRef = useRef(isVoiceActive);
  const sakiStateRef = useRef(sakiState);
  const languageModeRef = useRef<LanguageMode>(languageMode);
  useEffect(() => {
    languageModeRef.current = languageMode;
  }, [languageMode]);
  const startRecordingRef = useRef<(options?: { autoSubmit?: boolean; initialStandby?: boolean }) => Promise<void>>(async () => {});

  useEffect(() => {
    isVoiceActiveRef.current = isVoiceActive;
  }, [isVoiceActive]);

  useEffect(() => {
    sakiStateRef.current = sakiState;
    if (recorderRef.current && recorderRef.current.getIsRecording()) {
      const upper = String(sakiState).toUpperCase();
      if (upper === "IDLE" || upper === "LISTENING") {
        recorderRef.current.setStandbyMode(false);
      }
    }
  }, [sakiState]);

  useEffect(() => {
    return () => {
      if (recorderRef.current) {
        recorderRef.current.cleanup();
      }
    };
  }, []);

  const stopRecordingAndSend = useCallback(async () => {
    const rec = recorderRef.current;
    if (!rec) return;
    recorderRef.current = null;
    setIsRecording(false);
    setIsSpeechDetected(false);
    setSilenceRemainingSec(null);

    try {
      const result = await rec.stop();
      if (result.blob.size > 44 && result.durationSec >= 0.12 && onVoiceTurn && result.base64) {
        onVoiceTurn(result.blob, result.base64, languageModeRef.current);
      } else {
        onPhaseSync?.("IDLE", "granted");
      }
    } catch {
      setIsRecording(false);
      setIsSpeechDetected(false);
      setSilenceRemainingSec(null);
      onPhaseSync?.("IDLE", "granted");
    }
  }, [onVoiceTurn, onPhaseSync]);

  const startRecording = useCallback(
    async (options: { autoSubmit?: boolean; initialStandby?: boolean } = {}) => {
      const autoSubmit = options.autoSubmit ?? true;
      const initialStandby = options.initialStandby ?? false;
      if (isStartingRef.current || (recorderRef.current && recorderRef.current.getIsRecording())) {
        return;
      }
      isStartingRef.current = true;
      setMicError(null);
      setIsSpeechDetected(false);
      setSilenceRemainingSec(null);

      try {
        try {
          SakiVoicePlayer.getInstance().getAnalyzer().ensureContext();
          SakiVoicePlayer.getInstance().getAnalyzer().resume();
        } catch {
          // Non-fatal unlock
        }

        const recorder = new AudioRecorder({
          sampleRate: 16000,
          deviceId: appSettings?.selected_mic_device_id || undefined,
          speechThreshold: appSettings?.vad_threshold ?? 0.0022,
          silenceTimeoutMs: 3000, // 3s silence stops listening -> triggers Think & Speak in loop
          enableAutoSubmit: autoSubmit,
          enableAdaptiveNoiseFloor: true,
          initialStandby,
          onBargeInDetected: () => {
            onInterrupt?.();
            setIsSpeechDetected(true);
            setSilenceRemainingSec(null);
            onPhaseSync?.("LISTENING", "granted");
          },
          onSpeechStart: () => {
            setIsSpeechDetected(true);
            setSilenceRemainingSec(null);
          },
          onSpeechResumed: () => {
            setIsSpeechDetected(true);
            setSilenceRemainingSec(null);
          },
          onSilenceStart: () => {
            setSilenceRemainingSec(3.0);
          },
          onSilenceCountdown: (remainingSec) => {
            setSilenceRemainingSec(remainingSec);
          },
          onUtteranceFinalized: (payload) => {
            recorderRef.current = null;
            setIsRecording(false);
            setIsSpeechDetected(false);
            setSilenceRemainingSec(null);
            if (payload.blob.size > 44 && payload.durationSec >= 0.12 && onVoiceTurn && payload.base64) {
              onVoiceTurn(payload.blob, payload.base64, languageModeRef.current);
              if (isVoiceActiveRef.current) {
                setTimeout(() => {
                  if (isVoiceActiveRef.current && (!recorderRef.current || !recorderRef.current.getIsRecording())) {
                    void startRecordingRef.current({ autoSubmit: true, initialStandby: true });
                  }
                }, 120);
              }
            } else {
              onPhaseSync?.("IDLE", "granted");
              if (isVoiceActiveRef.current) {
                setTimeout(() => {
                  if (isVoiceActiveRef.current && (!recorderRef.current || !recorderRef.current.getIsRecording())) {
                    const upper = String(sakiStateRef.current).toUpperCase();
                    void startRecordingRef.current({ autoSubmit: true, initialStandby: upper !== "IDLE" && upper !== "LISTENING" });
                  }
                }, 120);
              }
            }
          },
          onError: (err) => {
            setIsRecording(false);
            setIsSpeechDetected(false);
            setSilenceRemainingSec(null);
            setMicError(err?.message || "Microphone unavailable or permission denied.");
            onPhaseSync?.("IDLE", "denied");
          },
        });

        recorderRef.current = recorder;
        await recorder.start();
        isStartingRef.current = false;
        setIsRecording(true);
        if (!initialStandby) {
          onPhaseSync?.("LISTENING", "granted");
        }

        if (pendingStopAfterStartRef.current) {
          pendingStopAfterStartRef.current = false;
          void stopRecordingAndSend();
        } else if (!autoSubmit && !pttHeldRef.current) {
          recorder.setAutoSubmit(true);
        }
      } catch (err: unknown) {
        isStartingRef.current = false;
        pendingStopAfterStartRef.current = false;
        recorderRef.current = null;
        setIsRecording(false);
        setIsSpeechDetected(false);
        setSilenceRemainingSec(null);
        setMicError(err instanceof Error ? err.message : "Microphone unavailable or permission denied.");
        onPhaseSync?.("IDLE", "denied");
      }
    },
    [appSettings, onVoiceTurn, onPhaseSync, onInterrupt, stopRecordingAndSend]
  );

  useEffect(() => {
    startRecordingRef.current = startRecording;
  }, [startRecording]);

  // Hold-to-Talk pointer handling on button & orb (works cleanly for Hold or Click)
  const handleHoldPointerDown = useCallback(
    (e: React.PointerEvent<HTMLElement>) => {
      e.preventDefault();
      try {
        e.currentTarget.setPointerCapture(e.pointerId);
      } catch {
        // Ignore if unsupported
      }
      try {
        SakiVoicePlayer.getInstance().getAnalyzer().ensureContext();
        SakiVoicePlayer.getInstance().getAnalyzer().resume();
      } catch {
        // Non-fatal unlock
      }
      if (sakiState === "SPEAKING" || sakiState === "THINKING" || sakiState === "PROCESSING") {
        onInterrupt?.();
      }
      const alreadyActive =
        isStartingRef.current || Boolean(recorderRef.current && recorderRef.current.getIsRecording());
      wasRecordingOnDownRef.current = alreadyActive;
      pendingStopAfterStartRef.current = false;
      pttHeldRef.current = true;
      pttStartAtRef.current = Date.now();
      if (!alreadyActive) {
        void startRecording({ autoSubmit: false });
      }
    },
    [sakiState, onInterrupt, startRecording]
  );

  const handleHoldPointerUp = useCallback(() => {
    const heldMs = Date.now() - pttStartAtRef.current;
    pttHeldRef.current = false;

    if (isStartingRef.current) {
      if (wasRecordingOnDownRef.current || heldMs >= 350) {
        pendingStopAfterStartRef.current = true;
      }
      return;
    }

    const activeRec = recorderRef.current;
    const isRecActive = Boolean(activeRec && activeRec.getIsRecording());
    if (wasRecordingOnDownRef.current || (heldMs >= 350 && isRecActive)) {
      void stopRecordingAndSend();
    } else if (isRecActive && activeRec) {
      activeRec.setAutoSubmit(true);
    }
  }, [stopRecordingAndSend]);

  // Continuous Loop auto re-arm on listenTrigger
  useEffect(() => {
    if (listenTrigger <= 0 || listenTrigger === lastListenTriggerRef.current) return;
    lastListenTriggerRef.current = listenTrigger;
    const timer = setTimeout(() => {
      if (!recorderRef.current || !recorderRef.current.getIsRecording()) {
        void startRecording({ autoSubmit: true });
      }
    }, 60);
    return () => clearTimeout(timer);
  }, [listenTrigger, startRecording]);

  // Cleanly stop active mic when user exits continuous loop (only on ON -> OFF transition)
  useEffect(() => {
    const wasActive = prevVoiceActiveRef.current;
    prevVoiceActiveRef.current = isVoiceActive;
    if (wasActive && !isVoiceActive && recorderRef.current && recorderRef.current.getIsRecording() && !pttHeldRef.current) {
      recorderRef.current.cleanup();
      recorderRef.current = null;
      const timer = setTimeout(() => {
        setIsRecording(false);
        setIsSpeechDetected(false);
        setSilenceRemainingSec(null);
        onPhaseSync?.("IDLE", "muted");
      }, 0);
      return () => clearTimeout(timer);
    }
  }, [isVoiceActive, onPhaseSync]);

  const [isAudioPlaying, setIsAudioPlaying] = useState<boolean>(false);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    const player = SakiVoicePlayer.getInstance();
    const interval = setInterval(() => {
      const playing = player.getIsPlaying();
      setIsAudioPlaying((prev) => (prev !== playing ? playing : prev));
    }, 100);
    return () => clearInterval(interval);
  }, []);

  const voiceColorState = mapToVoiceColorState(sakiState, isRecording, isAudioPlaying);

  return (
    <div
      data-testid="voice-section-root"
      data-voice-state={voiceColorState}
      className="relative flex flex-col w-full h-full bg-black text-white overflow-hidden select-none"
    >
      {/* Minimal transparent top strip — only section switcher + 3-language selector + settings */}
      <header className="relative z-20 flex items-center justify-between gap-2 px-4 py-3">
        <div className="flex items-center bg-slate-900/70 rounded-xl p-1 border border-slate-800/80">
          <button
            type="button"
            data-testid="nav-chat-btn"
            onClick={onSwitchToChat}
            className="px-3 py-1 rounded-lg text-xs font-semibold text-slate-300 hover:text-white hover:bg-slate-800 transition-colors flex items-center gap-1.5"
          >
            <span>💬</span>
            <span>Chat</span>
          </button>
          <button
            type="button"
            data-testid="nav-voice-btn"
            className="px-3 py-1 rounded-lg text-xs font-bold text-white bg-slate-800 border border-slate-600/80 flex items-center gap-1.5"
          >
            <span>🎙️</span>
            <span>Voice</span>
          </button>
          {onSwitchToAvatar && (
            <button
              type="button"
              data-testid="nav-avatar-btn"
              onClick={onSwitchToAvatar}
              className="px-3 py-1 rounded-lg text-xs font-semibold text-slate-300 hover:text-fuchsia-300 hover:bg-slate-800 transition-colors flex items-center gap-1.5"
            >
              <span>🌸</span>
              <span>Avatar</span>
            </button>
          )}
        </div>

        <div className="flex items-center gap-2">
          {onChangeLanguageMode && (
            <LanguageSelector
              value={languageMode}
              onChange={onChangeLanguageMode}
              variant="dark"
              testIdPrefix="voice-lang"
            />
          )}
          <button
            type="button"
            onClick={onOpenSettings}
            className="p-1.5 rounded-xl bg-slate-900/70 border border-slate-800/80 text-slate-300 hover:text-white transition-colors"
            title="Voice & Audio Settings"
          >
            ⚙️
          </button>
        </div>
      </header>

      {/* Center Stage: Pure Black Background Layer + Full-Stage Glowing Core Animation */}
      <main
        data-testid="voice-orb-stage"
        className="relative flex-1 flex items-center justify-center overflow-hidden bg-black"
      >
        <div className="absolute inset-0 w-full h-full pointer-events-none">
          <SakiCore
            state={voiceColorState}
            theme="night_sky"
            showHudTelemetry={false}
            reducedMotion={Boolean(appSettings?.reduced_animation)}
            audioSensitivity={isRecording ? Math.max(1.5, appSettings?.audio_sensitivity || 1.0) : appSettings?.audio_sensitivity || 1.0}
          />
        </div>
        <div
          role="button"
          tabIndex={0}
          data-testid="voice-core-orb"
          onPointerDown={handleHoldPointerDown}
          onPointerUp={handleHoldPointerUp}
          onPointerCancel={handleHoldPointerUp}
          aria-label={`Voice Core (${voiceColorState})`}
          className="relative z-10 w-64 h-64 sm:w-80 sm:h-80 rounded-full cursor-pointer focus:outline-none"
        />
      </main>

      {micError && (
        <div className="relative z-20 mx-auto mb-2 px-3 py-1 rounded-full bg-rose-950/90 border border-rose-500/60 text-rose-200 text-xs flex items-center gap-2">
          <span>{micError}</span>
          <button
            type="button"
            onClick={() => setMicError(null)}
            className="text-rose-300 hover:text-white font-bold"
            aria-label="Dismiss microphone error"
          >
            ✕
          </button>
        </div>
      )}

      {/* Subtle Bottom Mic Controls Only (Zero subtitles, zero cards, zero text telemetry) */}
      <footer className="relative z-20 flex items-center justify-center gap-3 pb-6 pt-2">
        <button
          type="button"
          data-testid="voice-ptt-btn"
          onPointerDown={handleHoldPointerDown}
          onPointerUp={handleHoldPointerUp}
          onPointerCancel={handleHoldPointerUp}
          className={`px-5 py-2.5 rounded-full font-mono text-xs font-bold tracking-wider uppercase border transition-colors ${
            isRecording
              ? "bg-emerald-600/90 border-emerald-400 text-white"
              : "bg-slate-900/80 hover:bg-slate-800 border-slate-700/80 text-slate-200"
          }`}
        >
          {silenceRemainingSec !== null
            ? `Sending ${silenceRemainingSec.toFixed(1)}s`
            : isRecording
            ? isSpeechDetected
              ? "Hearing..."
              : "Listening..."
            : "Hold to Talk"}
        </button>

        <button
          type="button"
          data-testid="voice-loop-btn"
          onClick={() => {
            try {
              SakiVoicePlayer.getInstance().getAnalyzer().ensureContext();
              SakiVoicePlayer.getInstance().getAnalyzer().resume();
            } catch {
              // Non-fatal unlock
            }
            onToggleVoice();
          }}
          className={`px-5 py-2.5 rounded-full font-mono text-xs font-bold tracking-wider uppercase border transition-colors ${
            isVoiceActive
              ? "bg-emerald-950/90 border-emerald-400/80 text-emerald-300"
              : "bg-slate-900/80 hover:bg-slate-800 border-slate-700/80 text-slate-200"
          }`}
        >
          {isVoiceActive ? "Loop On" : "Loop"}
        </button>

        {(voiceColorState === "SPEAKING" || voiceColorState === "THINKING") && onInterrupt && (
          <button
            type="button"
            data-testid="voice-interrupt-btn"
            onClick={onInterrupt}
            className="px-4 py-2.5 rounded-full font-mono text-xs font-bold tracking-wider uppercase bg-rose-600/90 hover:bg-rose-500 border border-rose-400 text-white transition-colors"
          >
            Stop
          </button>
        )}
      </footer>
    </div>
  );
}
