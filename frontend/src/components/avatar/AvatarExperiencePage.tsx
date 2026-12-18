'use client';

import React, { useState, useEffect, useRef, useCallback } from 'react';
import SakiAvatarViewport from './SakiAvatarViewport';
import {
  AvatarBehaviorCommand,
  AvatarPosture,
  AvatarRuntimeMetrics,
  AvatarState,
  VisemeTrajectory,
  RoomEnvironmentPreset,
  CameraFramingPreset,
  LightingMoodPreset,
  EnvironmentInteractionKind,
} from './types';
import { AppSettings } from '../../lib/api';
import { AudioRecorder } from '../core/engine/AudioRecorder';
import { SakiVoicePlayer } from '../core/engine/SakiVoicePlayer';
import { LanguageMode, LanguageSelector } from '../LanguageSelector';

interface Message {
  role: string;
  content: string;
}

interface AvatarExperiencePageProps {
  sakiState: AvatarState | string;
  sakiActivity?: string;
  posture?: AvatarPosture;
  listenTrigger?: number;
  isVoiceActive: boolean;
  onToggleVoice: () => void;
  onVoiceTurn: (audioBlob: Blob, audioBase64: string, languageMode?: LanguageMode) => void;
  onSendMessage?: (text: string, languageMode?: string) => void;
  onRoomInteract?: (interaction: EnvironmentInteractionKind) => void;
  onInterrupt: () => void;
  onSwitchToChat: () => void;
  onSwitchToVoice: () => void;
  languageMode?: LanguageMode;
  onChangeLanguageMode?: (mode: LanguageMode) => void;
  lastTranscript?: string;
  lastResponse?: string;
  messages: Message[];
  activeTrajectory: VisemeTrajectory | null;
  audioEnergy: number;
  currentAudioTime: number;
  currentAnimation?: string;
  behaviorCommand?: AvatarBehaviorCommand | null;
  proactiveEnabled?: boolean;
  onToggleProactive?: () => void;
  wsConnected?: boolean;
  onPhaseSync?: (phase: 'LISTENING' | 'IDLE', micState?: string) => void;
  appSettings: AppSettings;
  onUpdateSettings: (newSet: Partial<AppSettings>) => void;
  onOpenSettings: () => void;
}

export const AvatarExperiencePage: React.FC<AvatarExperiencePageProps> = ({
  sakiState,
  sakiActivity,
  posture = 'standing',
  listenTrigger = 0,
  isVoiceActive,
  onToggleVoice,
  onVoiceTurn,
  onSendMessage,
  onRoomInteract,
  onInterrupt,
  onSwitchToChat,
  onSwitchToVoice,
  languageMode = 'AUTO',
  onChangeLanguageMode,
  lastTranscript,
  lastResponse,
  messages,
  activeTrajectory,
  audioEnergy,
  currentAudioTime,
  currentAnimation,
  behaviorCommand = null,
  proactiveEnabled = true,
  onToggleProactive,
  wsConnected = false,
  onPhaseSync,
  appSettings,
  onOpenSettings,
}) => {
  // Environment & Scene Controls State
  const [roomPreset, setRoomPreset] = useState<RoomEnvironmentPreset>('classic_parlor');
  const [cameraFraming, setCameraFraming] = useState<CameraFramingPreset>('cinematic');
  const [lightingMood, setLightingMood] = useState<LightingMoodPreset>('warm_dusk');
  
  // UI Display Controls
  const [showSubtitles, setShowSubtitles] = useState(true);
  const [showHistoryDrawer, setShowHistoryDrawer] = useState(false);
  const [showSceneMenu, setShowSceneMenu] = useState(false);
  const [showCameraMenu, setShowCameraMenu] = useState(false);
  const [showLightingMenu, setShowLightingMenu] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [quickText, setQuickText] = useState('');
  const [micPermissionMsg, setMicPermissionMsg] = useState<string | null>(null);
  const [liveMetrics, setLiveMetrics] = useState<AvatarRuntimeMetrics | null>(null);

  // Push-to-Talk & Audio Recording State
  const [isRecording, setIsRecording] = useState(false);
  const [isSpeechDetected, setIsSpeechDetected] = useState(false);
  const [micVolume, setMicVolume] = useState(0);
  const [silenceRemainingSec, setSilenceRemainingSec] = useState<number | null>(null);
  const recorderRef = useRef<AudioRecorder | null>(null);
  const isStartingRef = useRef(false);
  const quickComposingRef = useRef(false);
  const pttHeldRef = useRef(false);
  const pttStartAtRef = useRef(0);
  const wasRecordingOnDownRef = useRef(false);
  const pendingStopAfterStartRef = useRef(false);
  const wasLoopActiveRef = useRef(isVoiceActive);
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
      if (upper === 'IDLE' || upper === 'LISTENING') {
        recorderRef.current.setStandbyMode(false);
      }
    }
  }, [sakiState]);

  // Call duration counter
  const [callDuration, setCallDuration] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => {
      setCallDuration((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const formatDuration = (totalSec: number) => {
    const mins = Math.floor(totalSec / 60);
    const secs = totalSec % 60;
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  };

  // Cleanup recorder on unmount
  useEffect(() => {
    return () => {
      if (recorderRef.current) {
        recorderRef.current.cleanup();
      }
    };
  }, []);

  const stopRecording = useCallback(async () => {
    const rec = recorderRef.current;
    if (!rec || !rec.getIsRecording()) return;
    recorderRef.current = null;
    setIsRecording(false);
    setIsSpeechDetected(false);
    setMicVolume(0);
    setSilenceRemainingSec(null);
    try {
      const payload = await rec.stop();
      if (payload && payload.blob.size > 44 && payload.durationSec >= 0.12) {
        onVoiceTurn(payload.blob, payload.base64, languageModeRef.current);
      } else {
        onPhaseSync?.('IDLE', 'granted');
      }
    } catch {
      setIsRecording(false);
      setMicVolume(0);
    }
  }, [onVoiceTurn, onPhaseSync]);

  // Push-to-Talk & Hands-Free Audio Recording handlers
  const startRecording = useCallback(
    async (options: { autoSubmit?: boolean; initialStandby?: boolean } = {}) => {
      const autoSubmit = options.autoSubmit ?? true;
      const initialStandby = options.initialStandby ?? false;
      if (isStartingRef.current || (recorderRef.current && recorderRef.current.getIsRecording())) return;
      isStartingRef.current = true;
      if (!initialStandby && String(sakiState).toUpperCase() === 'SPEAKING') {
        onInterrupt();
      }
      setMicPermissionMsg(null);
      setIsSpeechDetected(false);
      setSilenceRemainingSec(null);
      try {
        try {
          SakiVoicePlayer.getInstance().getAnalyzer().ensureContext();
          SakiVoicePlayer.getInstance().getAnalyzer().resume();
        } catch {
          // Non-fatal unlock
        }
        const rec = new AudioRecorder({
          sampleRate: 16000,
          deviceId: appSettings.selected_mic_device_id || undefined,
          speechThreshold: appSettings.vad_threshold ?? 0.0035,
          silenceTimeoutMs: 3000,
          enableAutoSubmit: autoSubmit,
          enableAdaptiveNoiseFloor: true,
          initialStandby,
          onVolumeChange: (vol) => {
            setMicVolume(vol);
          },
          onBargeInDetected: () => {
            onInterrupt();
            setIsSpeechDetected(true);
            setSilenceRemainingSec(null);
            onPhaseSync?.('LISTENING', 'granted');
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
            setMicVolume(0);
            setSilenceRemainingSec(null);
            if (payload.blob.size > 44 && payload.durationSec >= 0.12) {
              onVoiceTurn(payload.blob, payload.base64, languageModeRef.current);
              // Keep continuous barge-in standby open during THINKING/SPEAKING in hands-free mode
              if (isVoiceActiveRef.current) {
                setTimeout(() => {
                  if (isVoiceActiveRef.current && (!recorderRef.current || !recorderRef.current.getIsRecording())) {
                    void startRecordingRef.current({ autoSubmit: true, initialStandby: true });
                  }
                }, 120);
              }
            } else {
              onPhaseSync?.('IDLE', 'granted');
              if (isVoiceActiveRef.current) {
                setTimeout(() => {
                  if (isVoiceActiveRef.current && (!recorderRef.current || !recorderRef.current.getIsRecording())) {
                    const upper = String(sakiStateRef.current).toUpperCase();
                    void startRecordingRef.current({ autoSubmit: true, initialStandby: upper !== 'IDLE' && upper !== 'LISTENING' });
                  }
                }, 120);
              }
            }
          },
          onError: (err) => {
            console.warn('[AvatarExperience] AudioRecorder error:', err);
            setIsRecording(false);
            setIsSpeechDetected(false);
            setMicVolume(0);
            setSilenceRemainingSec(null);
            setMicPermissionMsg('Microphone permission denied or unavailable — text chat remains active.');
            onPhaseSync?.('IDLE', 'denied');
          },
        });

        recorderRef.current = rec;
        await rec.start();
        isStartingRef.current = false;
        setIsRecording(true);
        if (!initialStandby) {
          onPhaseSync?.('LISTENING', 'granted');
        }

        if (pendingStopAfterStartRef.current) {
          pendingStopAfterStartRef.current = false;
          void stopRecording();
        } else if (!autoSubmit && !pttHeldRef.current) {
          rec.setAutoSubmit(true);
        }
      } catch (err) {
        isStartingRef.current = false;
        pendingStopAfterStartRef.current = false;
        recorderRef.current = null;
        console.error('[AvatarExperience] Failed to start microphone:', err);
        setIsRecording(false);
        setIsSpeechDetected(false);
        setMicVolume(0);
        setSilenceRemainingSec(null);
        setMicPermissionMsg('Microphone permission denied or unavailable — text chat remains active.');
        onPhaseSync?.('IDLE', 'denied');
      }
    },
    [sakiState, onInterrupt, appSettings.selected_mic_device_id, appSettings.vad_threshold, onVoiceTurn, onPhaseSync, stopRecording]
  );

  useEffect(() => {
    startRecordingRef.current = startRecording;
  }, [startRecording]);

  const handleHoldPointerDown = useCallback(
    (e: React.PointerEvent<HTMLButtonElement>) => {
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
    [startRecording]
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
      void stopRecording();
    } else if (isRecActive && activeRec) {
      activeRec.setAutoSubmit(true);
    }
  }, [stopRecording]);

  // Hands-Free / Wake-word auto-listen re-arm trigger
  const lastListenTriggerRef = useRef(0);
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

  // Cancel active mic cleanly if user turns Hands-Free Loop OFF
  useEffect(() => {
    const wasLoopActive = wasLoopActiveRef.current;
    wasLoopActiveRef.current = isVoiceActive;
    if (wasLoopActive && !isVoiceActive && recorderRef.current && recorderRef.current.getIsRecording() && !pttHeldRef.current) {
      recorderRef.current.cleanup();
      recorderRef.current = null;
      const timer = setTimeout(() => {
        setIsRecording(false);
        setIsSpeechDetected(false);
        setMicVolume(0);
        setSilenceRemainingSec(null);
        onPhaseSync?.('IDLE', 'muted');
      }, 0);
      return () => clearTimeout(timer);
    }
  }, [isVoiceActive, onPhaseSync]);

  // Global Spacebar PTT shortcut (properly bounded dependency array)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.code === 'Space' && !e.repeat) {
        const target = e.target as HTMLElement;
        if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable)) {
          return;
        }
        e.preventDefault();
        try {
          SakiVoicePlayer.getInstance().getAnalyzer().ensureContext();
          SakiVoicePlayer.getInstance().getAnalyzer().resume();
        } catch {
          // Non-fatal unlock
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
      }
    };

    const handleKeyUp = (e: KeyboardEvent) => {
      if (e.code === 'Space' && pttHeldRef.current) {
        const target = e.target as HTMLElement;
        if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable)) {
          return;
        }
        e.preventDefault();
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
        if (wasRecordingOnDownRef.current || isRecActive) {
          void stopRecording();
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    window.addEventListener('keyup', handleKeyUp);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('keyup', handleKeyUp);
    };
  }, [startRecording, stopRecording]);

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

  // State Badge Config
  const getStateInfo = () => {
    const s = String(sakiState).toUpperCase();
    if (isRecording) {
      return { label: 'LISTENING', dot: 'bg-rose-500 animate-ping', color: 'border-rose-500/50 bg-rose-950/70 text-rose-200' };
    }
    // Strict speaking mode: ONLY show SPEAKING when audio is actively rendering through speaker
    if (isAudioPlaying) {
      return { label: 'SPEAKING', dot: 'bg-emerald-400 animate-pulse', color: 'border-emerald-500/50 bg-emerald-950/70 text-emerald-200' };
    }
    // Any backend processing, LLM generation, or audio buffering is strictly THINKING
    if (s === 'SPEAKING' || s === 'THINKING' || s === 'PROCESSING' || s === 'PREPARING' || s === 'STREAMING') {
      return { label: 'THINKING', dot: 'bg-indigo-400 animate-pulse', color: 'border-indigo-500/50 bg-indigo-950/70 text-indigo-200' };
    }
    if (s === 'INTERRUPTED') {
      return { label: 'INTERRUPTED', dot: 'bg-amber-400', color: 'border-amber-500/50 bg-amber-950/70 text-amber-200' };
    }
    return { label: 'READY', dot: 'bg-cyan-400', color: 'border-cyan-500/40 bg-slate-900/80 text-cyan-200' };
  };

  const stateInfo = getStateInfo();

  return (
    <div className="relative w-full h-full flex flex-col bg-slate-950 text-white overflow-hidden select-none">
      
      {/* ========================================================================= */}
      {/* 1. TOP VIDEO-CALL HUD / STATUS BAR */}
      {/* ========================================================================= */}
      <header className="absolute top-0 left-0 right-0 z-30 flex items-center justify-between px-4 py-3 bg-gradient-to-b from-black/85 via-black/45 to-transparent pointer-events-auto">
        
        {/* Navigation & Experience Switcher */}
        <div className="flex items-center gap-2">
          {/* Back / Navigation Tabs */}
          <div className="flex items-center bg-slate-900/95 rounded-xl p-1 border border-slate-700/70 shadow-lg">
            <button
              type="button"
              data-testid="nav-chat-btn"
              onClick={onSwitchToChat}
              className="px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-300 hover:text-white hover:bg-slate-800 transition-colors duration-150 flex items-center gap-1.5"
              title="Switch to Chat Workspace"
            >
              <span>💬</span>
              <span className="hidden sm:inline">Chat</span>
            </button>
            <button
              type="button"
              data-testid="nav-voice-btn"
              onClick={onSwitchToVoice}
              className="px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-300 hover:text-white hover:bg-slate-800 transition-colors duration-150 flex items-center gap-1.5"
              title="Switch to Voice Assistant"
            >
              <span>🎙️</span>
              <span className="hidden sm:inline">Voice</span>
            </button>
            <button
              type="button"
              data-testid="nav-avatar-btn"
              className="px-3 py-1.5 rounded-lg text-xs font-bold text-cyan-300 bg-cyan-950/90 border border-cyan-500/50 flex items-center gap-1.5"
              title="Active: Immersive Avatar Experience"
            >
              <span>🌸</span>
              <span>Avatar</span>
            </button>
          </div>
        </div>

        {/* Center Live Call Badge */}
        <div className="flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-slate-900/80 backdrop-blur-md border border-slate-700/60 shadow-lg text-xs font-mono">
          <span className={`w-2 h-2 rounded-full ${wsConnected ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'}`} />
          <span className="font-bold text-slate-200">SAKI LIVE</span>
          <span className="text-slate-500">|</span>
          <span className="text-cyan-400 font-mono tracking-wider">{formatDuration(callDuration)}</span>
          {liveMetrics && (
            <>
              <span className="text-slate-500 hidden md:inline">|</span>
              <span className="text-emerald-300 hidden md:inline">{liveMetrics.fps} FPS</span>
            </>
          )}
        </div>

        {/* Right Quick Controls */}
        <div className="flex items-center gap-2">
          {onChangeLanguageMode && (
            <LanguageSelector
              value={languageMode}
              onChange={onChangeLanguageMode}
              variant="dark"
              testIdPrefix="avatar-lang"
            />
          )}

          {/* Conversation History Drawer Toggle */}
          <button
            onClick={() => setShowHistoryDrawer(!showHistoryDrawer)}
            className={`p-2 rounded-xl border backdrop-blur-md transition ${
              showHistoryDrawer
                ? 'bg-cyan-950/80 border-cyan-400 text-cyan-300 shadow-[0_0_10px_rgba(34,211,238,0.3)]'
                : 'bg-slate-900/80 border-slate-700/60 text-slate-300 hover:text-white hover:bg-slate-800'
            }`}
            title="Toggle Transcript Drawer"
          >
            <span>📜</span>
          </button>

          {/* Subtitles Visibility Toggle */}
          <button
            onClick={() => setShowSubtitles(!showSubtitles)}
            className={`p-2 rounded-xl border backdrop-blur-md transition ${
              showSubtitles
                ? 'bg-cyan-950/80 border-cyan-400 text-cyan-300'
                : 'bg-slate-900/80 border-slate-700/60 text-slate-400'
            }`}
            title={showSubtitles ? 'Hide Captions' : 'Show Captions'}
          >
            <span className="text-xs font-mono font-bold">CC</span>
          </button>

          {/* Settings Modal Link */}
          <button
            onClick={onOpenSettings}
            className="p-2 rounded-xl bg-slate-900/80 backdrop-blur-md border border-slate-700/60 text-slate-300 hover:text-white hover:bg-slate-800 transition"
            title="Open Companion Settings"
          >
            <span>⚙️</span>
          </button>
        </div>
      </header>

      {/* ========================================================================= */}
      {/* 2. SECTION A: IMMERSIVE 3D ROOM VIEWPORT (Full Screen Focus) */}
      {/* ========================================================================= */}
      <main className="relative flex-1 w-full h-full overflow-hidden">
        <SakiAvatarViewport
          state={isRecording ? 'LISTENING' : sakiState}
          currentAnimation={currentAnimation}
          behaviorCommand={behaviorCommand}
          posture={posture}
          audioEnergy={audioEnergy || micVolume}
          currentAudioTime={currentAudioTime}
          activeTrajectory={activeTrajectory}
          environmentPreset={roomPreset}
          cameraFraming={cameraFraming}
          lightingMood={lightingMood}
          useCandidateModel={true}
          usePhase5cCandidate={true}
          showFps={true}
          onMetrics={setLiveMetrics}
          className="w-full h-full"
        />

        {micPermissionMsg && (
          <div className="absolute top-16 left-1/2 -translate-x-1/2 z-30 flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-amber-950/90 border border-amber-500/60 text-amber-200 text-xs font-mono shadow-lg">
            <span>⚠️ {micPermissionMsg}</span>
            <button onClick={() => setMicPermissionMsg(null)} className="text-amber-300 hover:text-white">✕</button>
          </div>
        )}

        {/* Live Speaking Barge-In Warning (Only when audio is actively rendering from speaker) */}
        {isAudioPlaying && (
          <div className="absolute top-16 right-4 z-20 flex items-center gap-2 px-3 py-1.5 rounded-full bg-rose-950/80 border border-rose-500/60 text-rose-300 text-xs font-mono shadow-lg animate-pulse">
            <span>🗣️ Saki is speaking</span>
            <button
              onClick={onInterrupt}
              className="px-2 py-0.5 rounded bg-rose-600 hover:bg-rose-500 text-white font-bold text-[10px] uppercase ml-1 transition"
            >
              Barge-In (Halt)
            </button>
          </div>
        )}

        {/* ======================================================================= */}
        {/* 3. SECTION B: FLOATING LIVE CONVERSATION & CAPTION OVERLAY */}
        {/* ======================================================================= */}
        {showSubtitles && (
          <div className="absolute bottom-28 left-4 right-4 md:left-8 md:right-auto md:max-w-xl z-20 pointer-events-auto transition-all duration-300">
            <div className="p-4 rounded-2xl bg-slate-950/75 backdrop-blur-xl border border-slate-800/80 shadow-2xl space-y-2.5">
              
              {/* Telemetry Status Bar */}
              <div className="flex items-center justify-between pb-2 border-b border-slate-800/60 text-xs">
                <div className={`flex items-center gap-2 px-2.5 py-0.5 rounded-full border text-[11px] font-mono font-bold ${stateInfo.color}`}>
                  <span className={`w-1.5 h-1.5 rounded-full ${stateInfo.dot}`} />
                  <span>{stateInfo.label}</span>
                </div>

                {sakiActivity && (
                  <span className="text-[11px] font-mono text-slate-400 truncate max-w-[240px]">
                    {sakiActivity}
                  </span>
                )}

                {isAudioPlaying && (
                  <button
                    onClick={onInterrupt}
                    className="flex items-center gap-1 px-2 py-0.5 rounded-md bg-rose-950/80 border border-rose-500/50 text-rose-300 hover:bg-rose-900 text-[10px] font-mono transition"
                    title="Instant Barge-in Interrupt (< 10ms)"
                  >
                    <span>⏹️</span>
                    <span>Interrupt</span>
                  </button>
                )}
              </div>

              {/* Live Speech Subtitle Stream */}
              <div className="space-y-1.5 min-h-[50px] flex flex-col justify-center">
                {isRecording ? (
                  <div className="flex items-start gap-2 text-rose-300 font-mono text-sm animate-pulse">
                    <span className="text-base leading-none">🎙️</span>
                    <span className="font-semibold">Listening to your voice... (Release Space or button to send)</span>
                  </div>
                ) : lastTranscript ? (
                  <div className="text-xs text-slate-400 font-mono flex items-start gap-2">
                    <span className="text-cyan-400 font-bold shrink-0">You:</span>
                    <span className="italic line-clamp-2">&ldquo;{lastTranscript}&rdquo;</span>
                  </div>
                ) : null}

                {sakiState === 'SPEAKING' || lastResponse ? (
                  <div className="text-sm font-medium text-slate-100 flex items-start gap-2">
                    <span className="text-fuchsia-400 font-bold shrink-0 text-xs font-mono pt-0.5">Saki:</span>
                    <p className="line-clamp-3 leading-relaxed">
                      {lastResponse || "Responding..."}
                    </p>
                  </div>
                ) : (
                  <div className="text-xs text-slate-500 font-mono italic">
                    Press Spacebar or hold microphone button to speak with Saki.
                  </div>
                )}
              </div>

            </div>
          </div>
        )}

        {/* ======================================================================= */}
        {/* 4. EXPANDABLE TRANSCRIPT DRAWER */}
        {/* ======================================================================= */}
        {showHistoryDrawer && (
          <aside className="absolute top-16 bottom-28 right-4 w-80 md:w-96 z-25 bg-slate-950/90 backdrop-blur-2xl border border-slate-800 rounded-2xl shadow-2xl flex flex-col overflow-hidden animate-in fade-in slide-in-from-right-4 duration-200">
            <div className="p-3.5 border-b border-slate-800 flex items-center justify-between">
              <span className="text-xs font-mono font-bold text-cyan-300 flex items-center gap-1.5">
                <span>📜</span> Session Transcript
              </span>
              <button
                onClick={() => setShowHistoryDrawer(false)}
                className="text-slate-400 hover:text-white p-1 rounded-md"
              >
                ✕
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-4 space-y-3 text-xs">
              {messages.length === 0 ? (
                <p className="text-slate-500 italic text-center py-8">No conversation history yet.</p>
              ) : (
                messages.map((m, idx) => (
                  <div
                    key={idx}
                    className={`p-3 rounded-xl ${
                      m.role === 'user'
                        ? 'bg-cyan-950/50 border border-cyan-500/20 text-cyan-100 ml-4'
                        : 'bg-slate-900/80 border border-slate-800 text-slate-200 mr-4'
                    }`}
                  >
                    <div className="text-[10px] font-mono font-bold opacity-60 mb-1 uppercase">
                      {m.role === 'user' ? 'You' : 'Saki'}
                    </div>
                    <p className="leading-relaxed whitespace-pre-wrap">{m.content}</p>
                  </div>
                ))
              )}
            </div>
          </aside>
        )}

      </main>

      {/* ========================================================================= */}
      {/* 5. SECTION C: FLOATING INTERACTION & ENVIRONMENT DOCK */}
      {/* ========================================================================= */}
      <footer className="absolute bottom-4 left-0 right-0 z-30 flex items-center justify-center px-4 pointer-events-none">
        <div className="flex items-center gap-2 p-2 rounded-2xl bg-slate-950/85 backdrop-blur-2xl border border-slate-800/90 shadow-[0_10px_35px_rgba(0,0,0,0.6)] pointer-events-auto">
          
          {/* 1. PRIMARY PUSH-TO-TALK BUTTON */}
          <button
            type="button"
            data-testid="avatar-hold-talk-btn"
            onPointerDown={handleHoldPointerDown}
            onPointerUp={handleHoldPointerUp}
            onPointerCancel={handleHoldPointerUp}
            className={`relative px-4 py-2.5 rounded-xl font-bold text-xs flex items-center gap-2 transition-all transform active:scale-95 shadow-lg ${
              isRecording
                ? 'bg-emerald-600 text-white shadow-emerald-600/40'
                : 'bg-gradient-to-r from-cyan-600 to-indigo-600 hover:from-cyan-500 hover:to-indigo-500 text-white shadow-cyan-600/30'
            }`}
            title="Hold Spacebar, Press & Hold, or Click to Speak (auto-sends 3s after pause)"
          >
            <span className="text-base">{isRecording ? '🟢' : '🎙️'}</span>
            <span className="font-mono tracking-wide">
              {silenceRemainingSec !== null
                ? `SENDING ${silenceRemainingSec.toFixed(1)}s...`
                : isRecording
                ? isSpeechDetected
                  ? 'HEARING YOU...'
                  : 'LISTENING...'
                : 'HOLD TO TALK'}
            </span>
            {isRecording && (
              <span
                className="inline-block h-2 rounded-full bg-white transition-all duration-75"
                style={{ width: `${Math.round(8 + micVolume * 22)}px` }}
              />
            )}
          </button>

          {/* Hands-Free Continuous Voice Loop Toggle */}
          <button
            onClick={() => {
              try {
                SakiVoicePlayer.getInstance().getAnalyzer().ensureContext();
                SakiVoicePlayer.getInstance().getAnalyzer().resume();
              } catch {
                // Non-fatal unlock
              }
              onToggleVoice();
            }}
            data-testid="handsfree-voice-toggle"
            className={`px-2.5 py-2 rounded-xl border text-[11px] font-mono transition flex items-center gap-1 ${
              isVoiceActive
                ? 'bg-emerald-950/75 border-emerald-400/60 text-emerald-300 shadow-[0_0_12px_rgba(16,185,129,0.25)]'
                : 'bg-slate-900 border-slate-700 text-slate-400 hover:text-white'
            }`}
            title={isVoiceActive ? 'Continuous Voice Loop Active (Click to Mute)' : 'Enable Continuous Hands-Free Voice Loop'}
          >
            <span>{isVoiceActive ? '🔊' : '🔇'}</span>
            <span className="hidden lg:inline">{isVoiceActive ? 'Loop ON' : 'Loop'}</span>
          </button>

          {/* Interactive 3D Room Posture & Prop Controls */}
          {onRoomInteract && (
            <div className="flex items-center gap-1">
              <button
                type="button"
                data-testid="interact-chair-btn"
                onClick={() => onRoomInteract(posture === 'seated' ? 'stand_up' : 'sit_chair')}
                className={`px-2.5 py-2 rounded-xl border text-[11px] font-mono transition-colors duration-150 flex items-center gap-1 ${
                  posture === 'seated'
                    ? 'bg-amber-950/80 border-amber-400/60 text-amber-200'
                    : 'bg-slate-900 border-slate-700 text-slate-300 hover:bg-slate-800 hover:text-white'
                }`}
                title={posture === 'seated' ? 'Stand up from chair' : 'Sit in room armchair'}
              >
                <span>{posture === 'seated' ? '🧍' : '🪑'}</span>
                <span className="hidden md:inline">{posture === 'seated' ? 'Stand Up' : 'Sit Chair'}</span>
              </button>
            </div>
          )}

          {/* Autonomous / Proactive Behaviour Toggle */}
          {onToggleProactive && (
            <button
              onClick={onToggleProactive}
              data-testid="proactive-toggle-btn"
              className={`px-2.5 py-2 rounded-xl border text-[11px] font-mono transition ${
                proactiveEnabled
                  ? 'bg-cyan-950/70 border-cyan-500/50 text-cyan-200'
                  : 'bg-slate-900 border-slate-700 text-slate-400 hover:text-white'
              }`}
              title={proactiveEnabled ? 'Autonomous idle reactions enabled' : 'Autonomous idle reactions paused'}
            >
              {proactiveEnabled ? '✨ Auto' : '⏸️ Quiet'}
            </button>
          )}

          {/* Compact Live Text Input */}
          {onSendMessage && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const trimmed = quickText.trim();
                if (!trimmed) return;
                onSendMessage(trimmed, languageMode);
                setQuickText('');
              }}
              className="hidden sm:flex items-center gap-1.5 bg-slate-900/90 border border-slate-700/70 rounded-xl px-2.5 py-1.5"
            >
              <input
                type="text"
                value={quickText}
                onChange={(e) => setQuickText(e.target.value)}
                onCompositionStart={() => {
                  quickComposingRef.current = true;
                }}
                onCompositionEnd={(e) => {
                  quickComposingRef.current = false;
                  setQuickText(e.currentTarget.value);
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && (quickComposingRef.current || e.nativeEvent?.isComposing || e.keyCode === 229)) {
                    e.preventDefault();
                  }
                }}
                placeholder="Ask Saki..."
                aria-label="Ask Saki"
                className="w-36 md:w-44 bg-transparent text-xs text-slate-100 placeholder-slate-500 focus:outline-none"
              />
              <button
                type="submit"
                className="px-2 py-1 rounded-lg bg-cyan-600/80 hover:bg-cyan-500 text-white text-[11px] font-semibold transition"
              >
                Send
              </button>
            </form>
          )}

          <div className="w-[1px] h-6 bg-slate-800 mx-1" />

          {/* 2. ENVIRONMENT SCENE SELECTOR */}
          <div className="relative">
            <button
              onClick={() => {
                setShowSceneMenu(!showSceneMenu);
                setShowCameraMenu(false);
                setShowLightingMenu(false);
              }}
              className="px-3 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700/60 text-xs font-semibold text-slate-200 flex items-center gap-1.5 transition"
              title="Select 3D Room Environment"
            >
              <span>🛋️</span>
              <span className="hidden md:inline capitalize">{roomPreset.replace('_', ' ')}</span>
              <span className="text-[9px] opacity-60">▼</span>
            </button>

            {showSceneMenu && (
              <div className="absolute bottom-full mb-2 left-0 w-48 rounded-xl bg-slate-900/95 backdrop-blur-xl border border-slate-700 p-1.5 shadow-2xl space-y-1 text-xs z-40">
                <div className="px-2 py-1 text-[10px] font-mono font-bold text-slate-400 uppercase">Room Scene</div>
                {[
                  { id: 'classic_parlor', label: 'Classic Parlor', icon: '🏛️' },
                  { id: 'classic_library', label: 'Classic Library', icon: '📖' },
                  { id: 'classic_veranda', label: 'Classic Veranda', icon: '🌿' },
                  { id: 'lounge', label: 'Modern Lounge', icon: '🛋️' },
                  { id: 'study', label: 'Cozy Study', icon: '📚' },
                  { id: 'studio', label: 'Minimal Studio', icon: '⬜' },
                  { id: 'cyber_night', label: 'Cyber Night', icon: '🌃' },
                ].map((item) => (
                  <button
                    key={item.id}
                    data-testid={`scene-option-${item.id}`}
                    onClick={() => {
                      setRoomPreset(item.id as RoomEnvironmentPreset);
                      setShowSceneMenu(false);
                    }}
                    className={`w-full px-2.5 py-1.5 rounded-lg text-left flex items-center gap-2 transition ${
                      roomPreset === item.id
                        ? 'bg-cyan-950 text-cyan-300 font-bold border border-cyan-500/40'
                        : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                    }`}
                  >
                    <span>{item.icon}</span>
                    <span>{item.label}</span>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* 3. CAMERA FRAMING SELECTOR */}
          <div className="relative">
            <button
              onClick={() => {
                setShowCameraMenu(!showCameraMenu);
                setShowSceneMenu(false);
                setShowLightingMenu(false);
              }}
              className="px-3 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700/60 text-xs font-semibold text-slate-200 flex items-center gap-1.5 transition"
              title="Select Camera Framing"
            >
              <span>📷</span>
              <span className="hidden md:inline capitalize">{cameraFraming}</span>
              <span className="text-[9px] opacity-60">▼</span>
            </button>

            {showCameraMenu && (
              <div className="absolute bottom-full mb-2 left-0 w-40 rounded-xl bg-slate-900/95 backdrop-blur-xl border border-slate-700 p-1.5 shadow-2xl space-y-1 text-xs z-40">
                <div className="px-2 py-1 text-[10px] font-mono font-bold text-slate-400 uppercase">Camera View</div>
                {[
                  { id: 'full_body', label: 'Full Body', desc: 'Head to Feet' },
                  { id: 'conversational', label: 'Conversational', desc: 'Medium Shot' },
                  { id: 'portrait', label: 'Portrait', desc: 'Close-Up' },
                  { id: 'cinematic', label: 'Cinematic', desc: 'Wide Room' },
                ].map((item) => (
                  <button
                    key={item.id}
                    onClick={() => {
                      setCameraFraming(item.id as CameraFramingPreset);
                      setShowCameraMenu(false);
                    }}
                    className={`w-full px-2.5 py-1.5 rounded-lg text-left transition ${
                      cameraFraming === item.id
                        ? 'bg-cyan-950 text-cyan-300 font-bold border border-cyan-500/40'
                        : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                    }`}
                  >
                    <div className="font-semibold">{item.label}</div>
                    <div className="text-[10px] opacity-60">{item.desc}</div>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* 4. LIGHTING ATMOSPHERE SELECTOR */}
          <div className="relative">
            <button
              onClick={() => {
                setShowLightingMenu(!showLightingMenu);
                setShowSceneMenu(false);
                setShowCameraMenu(false);
              }}
              className="px-3 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700/60 text-xs font-semibold text-slate-200 flex items-center gap-1.5 transition"
              title="Select Lighting Atmosphere"
            >
              <span>💡</span>
              <span className="hidden md:inline capitalize">{lightingMood.replace('_', ' ')}</span>
              <span className="text-[9px] opacity-60">▼</span>
            </button>

            {showLightingMenu && (
              <div className="absolute bottom-full mb-2 right-0 w-36 rounded-xl bg-slate-900/95 backdrop-blur-xl border border-slate-700 p-1.5 shadow-2xl space-y-1 text-xs z-40">
                <div className="px-2 py-1 text-[10px] font-mono font-bold text-slate-400 uppercase">Atmosphere</div>
                {[
                  { id: 'warm_dusk', label: 'Warm Dusk', icon: '🌅' },
                  { id: 'daylight', label: 'Daylight', icon: '☀️' },
                  { id: 'night_glow', label: 'Night Glow', icon: '🌙' },
                ].map((item) => (
                  <button
                    key={item.id}
                    onClick={() => {
                      setLightingMood(item.id as LightingMoodPreset);
                      setShowLightingMenu(false);
                    }}
                    className={`w-full px-2.5 py-1.5 rounded-lg text-left flex items-center gap-2 transition ${
                      lightingMood === item.id
                        ? 'bg-cyan-950 text-cyan-300 font-bold border border-cyan-500/40'
                        : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                    }`}
                  >
                    <span>{item.icon}</span>
                    <span>{item.label}</span>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Fullscreen Toggle Button */}
          <button
            onClick={() => {
              if (!document.fullscreenElement) {
                document.documentElement.requestFullscreen().catch(() => {});
                setIsFullscreen(true);
              } else {
                document.exitFullscreen().catch(() => {});
                setIsFullscreen(false);
              }
            }}
            className="p-3 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700/60 text-slate-300 hover:text-white transition"
            title={isFullscreen ? 'Exit Fullscreen' : 'Enter Fullscreen'}
          >
            <span>{isFullscreen ? '🗗' : '⛶'}</span>
          </button>

        </div>
      </footer>

    </div>
  );
};

export default AvatarExperiencePage;
