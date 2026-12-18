import { AvatarBehaviorCommand, VisemeTrajectory } from '../components/avatar/types';

export interface AvatarStreamCallbacks {
  onConnected?: (sessionId: string) => void;
  onDisconnected?: () => void;
  onVisemes?: (trajectory: VisemeTrajectory) => void;
  onAudioChunk?: (chunkId: string, audioBase64: string, durationSeconds: number) => void;
  onBehavior?: (command: AvatarBehaviorCommand) => void;
  onProactive?: (command: AvatarBehaviorCommand) => void;
  onInterrupted?: (turnId?: string) => void;
  onError?: (err: Event | Error) => void;
}

export class AvatarWebSocketClient {
  private ws: WebSocket | null = null;
  private url: string;
  private clientId: string;
  private conversationId: string;
  private callbacks: AvatarStreamCallbacks;
  private shouldReconnect: boolean = true;
  private reconnectAttempts: number = 0;
  private maxReconnectAttempts: number = 10;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private pingInterval: ReturnType<typeof setInterval> | null = null;

  constructor(
    conversationId: string = 'runtime_session_v2',
    clientId: string = 'nextjs_desktop_client',
    callbacks: AvatarStreamCallbacks = {}
  ) {
    this.conversationId = conversationId;
    this.clientId = clientId;
    this.callbacks = callbacks;
    
    // Construct local WebSocket URL
    const loc = typeof window !== 'undefined' ? window.location : null;
    const host = loc ? loc.hostname : '127.0.0.1';
    this.url = `ws://${host}:8000/ws/avatar?client_id=${clientId}&conversation_id=${conversationId}`;
  }

  public connect(): void {
    if (typeof window === 'undefined') return;
    this.shouldReconnect = true;

    try {
      this.ws = new WebSocket(this.url);

      this.ws.onopen = () => {
        this.reconnectAttempts = 0;
        this.startHeartbeat();
      };

      this.ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          this.handleMessage(msg);
        } catch (e) {
          console.warn('[AvatarWS] Failed to parse message:', e);
        }
      };

      this.ws.onclose = () => {
        this.stopHeartbeat();
        if (this.callbacks.onDisconnected) {
          this.callbacks.onDisconnected();
        }
        if (this.shouldReconnect) {
          this.scheduleReconnect();
        }
      };

      this.ws.onerror = (err) => {
        if (this.callbacks.onError) {
          this.callbacks.onError(err);
        }
      };
    } catch (err) {
      console.error('[AvatarWS] Connection error:', err);
      this.scheduleReconnect();
    }
  }

  private handleMessage(msg: Record<string, unknown>): void {
    const type = String(msg.type || '');
    const payload = (typeof msg.payload === 'object' && msg.payload !== null
      ? msg.payload
      : msg) as Record<string, unknown>;

    switch (type) {
      case 'avatar.connected':
        if (this.callbacks.onConnected) {
          const sid = String(msg.session_id || payload.session_id || '');
          this.callbacks.onConnected(sid);
        }
        break;

      case 'avatar.visemes':
        if (this.callbacks.onVisemes) {
          const samples = Array.isArray(payload.samples) ? payload.samples : [];
          const trajectory: VisemeTrajectory = {
            chunk_id: String(payload.chunk_id || msg.chunk_id || 'chunk_0'),
            turn_id: payload.turn_id ? String(payload.turn_id) : msg.turn_id ? String(msg.turn_id) : undefined,
            fps: Number(payload.fps || 60.0),
            samples: samples as Array<Record<string, number>>,
            duration_seconds: Number(payload.duration || payload.duration_seconds || 0),
          };
          this.callbacks.onVisemes(trajectory);
        }
        break;

      case 'avatar.audio':
      case 'avatar.audio_chunk':
        if (this.callbacks.onAudioChunk) {
          const chunkId = String(payload.chunk_id || msg.chunk_id || '');
          const audioBase64 = String(payload.audio_base64 || '');
          const duration = Number(payload.duration_seconds || payload.duration || 0);
          this.callbacks.onAudioChunk(chunkId, audioBase64, duration);
        }
        break;

      case 'avatar.behavior':
        if (this.callbacks.onBehavior) {
          this.callbacks.onBehavior({
            clip: payload.clip ? String(payload.clip) : undefined,
            animation_id: payload.animation_id ? String(payload.animation_id) : undefined,
            fallback_clip: payload.fallback_clip ? String(payload.fallback_clip) : undefined,
            blend_time: Number(payload.blend_time || payload.transition_duration || 0.38),
            transition_duration: Number(payload.transition_duration || payload.blend_time || 0.38),
            loop: typeof payload.loop === 'boolean' ? payload.loop : undefined,
            priority: payload.priority ? String(payload.priority) : undefined,
            request_id: payload.request_id ? String(payload.request_id) : undefined,
            turn_id: payload.turn_id ? String(payload.turn_id) : undefined,
            blendshape_targets: payload.blendshape_targets as Record<string, number> | undefined,
            expression: payload.expression ? String(payload.expression) : undefined,
            gaze: payload.gaze ? String(payload.gaze) : undefined,
            head_action: payload.head_action ? String(payload.head_action) : undefined,
            camera_hint: payload.camera_hint ? String(payload.camera_hint) : undefined,
            phase: payload.phase ? String(payload.phase) : undefined,
            posture:
              payload.posture === 'seated' || payload.posture === 'standing'
                ? payload.posture
                : undefined,
            interaction_target:
              payload.interaction_target === 'chair'
                ? 'chair'
                : payload.interaction_target === null
                ? null
                : undefined,
            state: payload.state ? (String(payload.state) as import('../components/avatar/types').AvatarState) : undefined,
          });
        }
        break;

      case 'avatar.proactive':
        if (this.callbacks.onProactive) {
          this.callbacks.onProactive({
            clip: payload.clip ? String(payload.clip) : undefined,
            animation_id: payload.animation_id ? String(payload.animation_id) : undefined,
            blend_time: Number(payload.blend_time || 0.45),
            loop: typeof payload.loop === 'boolean' ? payload.loop : undefined,
            blendshape_targets: payload.blendshape_targets as Record<string, number> | undefined,
            expression: payload.expression ? String(payload.expression) : undefined,
            gaze: payload.gaze ? String(payload.gaze) : undefined,
            head_action: payload.head_action ? String(payload.head_action) : undefined,
            state: payload.state ? (String(payload.state) as import('../components/avatar/types').AvatarState) : 'IDLE',
          });
        }
        break;

      case 'avatar.interrupted':
        if (this.callbacks.onInterrupted) {
          const tid = payload.turn_id ? String(payload.turn_id) : undefined;
          this.callbacks.onInterrupted(tid);
        }
        break;

      case 'avatar.pong':
      case 'pong':
        // Heartbeat response
        break;

      default:
        break;
    }
  }

  public sendInterrupt(reason: string = 'user_barge_in'): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(
        JSON.stringify({
          type: 'avatar.interrupt',
          conversation_id: this.conversationId,
          payload: { reason, timestamp: Date.now() / 1000 },
        })
      );
    }
  }

  private startHeartbeat(): void {
    this.stopHeartbeat();
    this.pingInterval = setInterval(() => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: 'avatar.ping', timestamp: Date.now() / 1000 }));
      }
    }, 15000);
  }

  private stopHeartbeat(): void {
    if (this.pingInterval) {
      clearInterval(this.pingInterval);
      this.pingInterval = null;
    }
  }

  private scheduleReconnect(): void {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      console.warn('[AvatarWS] Max reconnect attempts reached');
      return;
    }
    const delay = Math.min(5000, 1000 * Math.pow(1.5, this.reconnectAttempts));
    this.reconnectAttempts++;
    this.reconnectTimer = setTimeout(() => {
      this.connect();
    }, delay);
  }

  public disconnect(): void {
    this.shouldReconnect = false;
    this.stopHeartbeat();
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }
}
