/**
 * Saki Voice Player Engine (Sprint 10)
 * Browser-side audio playback coordinator connecting Kokoro-82M speech audio
 * to the AudioAnalyzer, managing playback lifecycle, autoplay unlock,
 * and instant barge-in cancellation (< 10ms).
 */

import { AudioAnalyzer, AudioMetrics } from "./AudioAnalyzer";
import { SakiState } from "../../../lib/api";

export type PlaybackStateChangeCallback = (state: SakiState, activity?: string) => void;

export class SakiVoicePlayer {
  private static instance: SakiVoicePlayer | null = null;

  private analyzer: AudioAnalyzer;
  private currentAudio: HTMLAudioElement | null = null;
  private currentBlobUrl: string | null = null;
  private isPlaying: boolean = false;
  private onStateChange: PlaybackStateChangeCallback | null = null;

  private constructor() {
    this.analyzer = new AudioAnalyzer();
  }

  public static getInstance(): SakiVoicePlayer {
    if (!SakiVoicePlayer.instance) {
      SakiVoicePlayer.instance = new SakiVoicePlayer();
    }
    return SakiVoicePlayer.instance;
  }

  public getAnalyzer(): AudioAnalyzer {
    return this.analyzer;
  }

  public getMetrics(): AudioMetrics {
    return this.analyzer.getMetrics();
  }

  public setOnStateChange(cb: PlaybackStateChangeCallback | null): void {
    this.onStateChange = cb;
  }

  public getIsPlaying(): boolean {
    return this.isPlaying;
  }

  public getCurrentTime(): number {
    return this.currentAudio ? this.currentAudio.currentTime : 0;
  }

  public getAudioElement(): HTMLAudioElement | null {
    return this.currentAudio;
  }

  /**
   * Plays Saki speech audio from a Blob, Base64 data URL, or standard URL.
   * Connects the audio stream to the AudioAnalyzer so the Core visualizes it in real time.
   */
  public async playSpeech(
    audioSource: Blob | string,
    onComplete?: () => void,
    onError?: (err: unknown) => void,
    onPlayStart?: (audio: HTMLAudioElement) => void
  ): Promise<boolean> {
    // 1. Immediately halt any previously playing utterance
    this.stopPlayback(false);

    if (typeof window === "undefined") return false;

    try {
      // 2. Prepare audio URL (convert base64 WAV/audio into Blob URL for reliable native & WebAudio playback)
      let url: string;
      if (audioSource instanceof Blob) {
        url = URL.createObjectURL(audioSource);
        this.currentBlobUrl = url;
      } else if (typeof audioSource === "string") {
        if (audioSource.startsWith("http") || audioSource.startsWith("/")) {
          url = audioSource;
        } else {
          const commaIdx = audioSource.indexOf(",");
          const mimeMatch = audioSource.match(/^data:([^;]+);base64,/i);
          const mimeType = mimeMatch ? mimeMatch[1] : "audio/wav";
          const rawB64 = commaIdx >= 0 ? audioSource.slice(commaIdx + 1) : audioSource;
          try {
            const binary = atob(rawB64);
            const bytes = new Uint8Array(binary.length);
            for (let i = 0; i < binary.length; i++) {
              bytes[i] = binary.charCodeAt(i);
            }
            const blob = new Blob([bytes], { type: mimeType });
            url = URL.createObjectURL(blob);
            this.currentBlobUrl = url;
          } catch {
            url = audioSource.startsWith("data:") ? audioSource : `data:audio/wav;base64,${rawB64}`;
          }
        }
      } else {
        return false;
      }

      // 3. Create and configure Audio element cleanly (do NOT force anonymous crossOrigin on blob/data URLs)
      const audio = new Audio();
      if (url.startsWith("http")) {
        audio.crossOrigin = "anonymous";
      }
      audio.src = url;
      audio.preload = "auto";
      audio.muted = false;
      audio.volume = 1.0;
      this.currentAudio = audio;

      // 4. Resume/unlock Web Audio context BEFORE routing audio element through MediaElementSource.
      // Only attach MediaElementAudioSourceNode when context is strictly 'running' so suspended autoplay cannot mute native <audio>.
      this.analyzer.ensureContext();
      await this.analyzer.resumeAsync();
      const ctx = this.analyzer.getContext();
      if (ctx && ctx.state === "running") {
        this.analyzer.connectAudioElement(audio);
      } else {
        console.info(`[SakiVoicePlayer] AudioContext state=${String(ctx?.state)}; keeping direct native <audio> speaker output.`);
      }

      // 5. Setup lifecycle events
      audio.onplay = () => {
        this.isPlaying = true;
        onPlayStart?.(audio);
        this.onStateChange?.("SPEAKING", "Saki is speaking...");
      };

      audio.onended = () => {
        this.cleanupAudio();
        this.onStateChange?.("IDLE", "");
        onComplete?.();
      };

      audio.onerror = (e) => {
        console.warn("[SakiVoicePlayer] Audio playback error:", e);
        this.cleanupAudio();
        this.onStateChange?.("IDLE", "");
        onError?.(e);
      };

      // 6. Begin playback
      await audio.play();
      return true;
    } catch (err: unknown) {
      console.warn("[SakiVoicePlayer] Failed to initiate speech playback:", err);
      this.cleanupAudio();
      this.onStateChange?.("IDLE", "");
      onError?.(err);
      return false;
    }
  }

  /**
   * Immediately stops active speech playback (< 10ms) and resets analyzer metrics to zero.
   */
  public stopPlayback(notifyBackend: boolean = true): void {
    if (this.currentAudio) {
      try {
        this.currentAudio.pause();
        this.currentAudio.currentTime = 0;
        this.currentAudio.src = "";
      } catch {}
    }

    this.cleanupAudio();
    this.analyzer.reset();

    if (this.isPlaying) {
      this.isPlaying = false;
      this.onStateChange?.("IDLE", "");
    }

    if (notifyBackend && typeof window !== "undefined") {
      // Non-blocking direct-first backend speech cancellation
      const stopUrls =
        window.location.port === "3000" &&
        (window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost")
          ? [`http://${window.location.hostname}:8000/api/voice/stop`, "/api/voice/stop"]
          : ["/api/voice/stop"];
      void (async () => {
        for (const u of stopUrls) {
          try {
            const res = await fetch(u, { method: "POST" });
            if (res.ok) break;
          } catch {
            // Try fallback path
          }
        }
      })();
    }
  }

  /**
   * Voice barge-in / interruption hook from Sprint 9.
   * Immediately silences playback, flushes audio metrics, and transitions to LISTENING.
   */
  public interruptPlayback(): void {
    this.stopPlayback(true);
    this.onStateChange?.("LISTENING", "User voice detected. Listening...");
  }

  private cleanupAudio(): void {
    this.isPlaying = false;
    if (this.currentBlobUrl) {
      try {
        URL.revokeObjectURL(this.currentBlobUrl);
      } catch {}
      this.currentBlobUrl = null;
    }
    this.analyzer.disconnectSource();
    this.currentAudio = null;
  }

  public destroy(): void {
    this.stopPlayback(false);
    this.analyzer.destroy();
    SakiVoicePlayer.instance = null;
  }
}

export const sakiVoicePlayer = SakiVoicePlayer.getInstance();
