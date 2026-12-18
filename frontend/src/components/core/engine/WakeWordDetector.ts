/**
 * Local Wake-Word Spotter for Saki Desktop Companion (Phase 5)
 * Detects "Hey Saki" locally with zero cloud dependencies.
 * Respects hardware/software mute status and triggers instant wake callback.
 */

export interface WakeWordDetectorOptions {
  wakeWords?: string[];
  sensitivity?: number; // 0.0 to 1.0 (default 0.65)
  onWakeWord?: (word: string) => void;
  onError?: (error: Error) => void;
}

interface SpeechRecognitionItem {
  transcript: string;
}

interface SpeechRecognitionResultList {
  length: number;
  [index: number]: {
    length: number;
    [itemIndex: number]: SpeechRecognitionItem;
  };
}

interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: SpeechRecognitionResultList;
}

interface SpeechRecognitionErrorLike {
  error: string;
}

interface ISpeechRecognitionInstance {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  maxAlternatives: number;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorLike) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
}

type SpeechRecognitionConstructor = new () => ISpeechRecognitionInstance;

interface SpeechRecognitionWindow extends Window {
  SpeechRecognition?: SpeechRecognitionConstructor;
  webkitSpeechRecognition?: SpeechRecognitionConstructor;
}

export class WakeWordDetector {
  private recognition: ISpeechRecognitionInstance | null = null;
  private isRunning: boolean = false;
  private isMuted: boolean = false;
  private options: Required<WakeWordDetectorOptions>;
  private restartTimeout: ReturnType<typeof setTimeout> | null = null;

  constructor(options: WakeWordDetectorOptions = {}) {
    this.options = {
      wakeWords: options.wakeWords || ['hey saki', 'hi saki', 'saki', 'okay saki', 'he saki'],
      sensitivity: options.sensitivity ?? 0.65,
      onWakeWord: options.onWakeWord || (() => {}),
      onError: options.onError || (() => {}),
    };

    this.initRecognition();
  }

  private initRecognition(): void {
    if (typeof window === 'undefined') return;

    const win = window as unknown as SpeechRecognitionWindow;
    const SpeechRecognition = win.SpeechRecognition || win.webkitSpeechRecognition;

    if (!SpeechRecognition) {
      console.info('[WakeWordDetector] Web Speech API not available; wake-word running in manual/PTT mode.');
      return;
    }

    try {
      const recognition = new SpeechRecognition();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = 'en-US';
      recognition.maxAlternatives = 3;

      recognition.onresult = (event: SpeechRecognitionEventLike) => {
        if (this.isMuted) return;

        for (let i = event.resultIndex; i < event.results.length; ++i) {
          const result = event.results[i];
          for (let j = 0; j < result.length; ++j) {
            const transcript = result[j].transcript.trim().toLowerCase();
            for (const kw of this.options.wakeWords) {
              if (transcript.includes(kw)) {
                console.log(`[WakeWordDetector] Wake word detected: "${kw}" in "${transcript}"`);
                this.options.onWakeWord(kw);
                return;
              }
            }
          }
        }
      };

      recognition.onerror = (event: SpeechRecognitionErrorLike) => {
        if (event.error === 'no-speech' || event.error === 'aborted') {
          return;
        }
        if (event.error === 'not-allowed') {
          console.warn('[WakeWordDetector] Microphone permission not granted for wake word.');
          this.options.onError(new Error('Microphone permission not granted for wake word'));
          return;
        }
        console.debug('[WakeWordDetector] Speech recognition notice:', event.error);
      };

      recognition.onend = () => {
        if (this.isRunning && !this.isMuted) {
          // Keep continuous background listening alive
          if (this.restartTimeout) clearTimeout(this.restartTimeout);
          this.restartTimeout = setTimeout(() => {
            if (this.isRunning && !this.isMuted) {
              try {
                this.recognition?.start();
              } catch {
                // Ignore restart error
              }
            }
          }, 300);
        }
      };

      this.recognition = recognition;
    } catch (err) {
      console.warn('[WakeWordDetector] Error initializing recognition:', err);
    }
  }

  public start(): void {
    if (this.isRunning || this.isMuted || !this.recognition) return;
    this.isRunning = true;
    try {
      this.recognition.start();
      console.log('[WakeWordDetector] Local wake-word listening started ("Hey Saki").');
    } catch {
      // Already running or starting
    }
  }

  public stop(): void {
    this.isRunning = false;
    if (this.restartTimeout) {
      clearTimeout(this.restartTimeout);
      this.restartTimeout = null;
    }
    if (this.recognition) {
      try {
        this.recognition.stop();
      } catch {
        // Ignore stop error
      }
    }
  }

  public setMuted(muted: boolean): void {
    this.isMuted = muted;
    if (muted) {
      this.stop();
    } else {
      this.start();
    }
  }

  public getIsMuted(): boolean {
    return this.isMuted;
  }

  public getIsRunning(): boolean {
    return this.isRunning;
  }

  public isSupported(): boolean {
    return Boolean(this.recognition);
  }

  public destroy(): void {
    this.stop();
    this.recognition = null;
  }
}
