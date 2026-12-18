import * as THREE from 'three';
import { AvatarPosture, AvatarState, ChairPostureState, SakiAnimationName } from './types';

export type AnimationClipCategory =
  | 'idle'
  | 'conversation'
  | 'emotional'
  | 'interaction'
  | 'posture'
  | 'locomotion';

export interface AnimationRegistryEntry {
  clip: string;
  category: AnimationClipCategory;
  loop: boolean;
  oneShot: boolean;
  defaultFade: number;
  standingOnly?: boolean;
  fallbackLib: string;
}

/**
 * Authoritative registry of all 25 SAKI_* animations in the Phase 8 candidate GLB,
 * preserving loop vs one-shot behavior, fade defaults, standing-only guards, and LIB_* fallbacks.
 */
export const SAKI_ANIMATION_REGISTRY: Record<SakiAnimationName, AnimationRegistryEntry> = {
  // Idles
  SAKI_idle_breathing: { clip: 'SAKI_idle_breathing', category: 'idle', loop: true, oneShot: false, defaultFade: 0.45, fallbackLib: 'LIB_idle' },
  SAKI_idle_weight_shift: { clip: 'SAKI_idle_weight_shift', category: 'idle', loop: true, oneShot: false, defaultFade: 0.55, standingOnly: true, fallbackLib: 'LIB_idle_shift' },
  SAKI_relaxed_hands: { clip: 'SAKI_relaxed_hands', category: 'idle', loop: true, oneShot: false, defaultFade: 0.45, fallbackLib: 'LIB_idle' },
  SAKI_posture_adjust: { clip: 'SAKI_posture_adjust', category: 'idle', loop: false, oneShot: true, defaultFade: 0.50, standingOnly: true, fallbackLib: 'LIB_idle_shift' },
  SAKI_subtle_head_look: { clip: 'SAKI_subtle_head_look', category: 'idle', loop: false, oneShot: true, defaultFade: 0.45, standingOnly: true, fallbackLib: 'LIB_idle_shift' },

  // Conversation
  SAKI_listening_posture: { clip: 'SAKI_listening_posture', category: 'conversation', loop: true, oneShot: false, defaultFade: 0.35, fallbackLib: 'LIB_listening_nod' },
  SAKI_gentle_nod: { clip: 'SAKI_gentle_nod', category: 'conversation', loop: false, oneShot: true, defaultFade: 0.28, fallbackLib: 'LIB_listening_nod' },
  SAKI_agreement_nod: { clip: 'SAKI_agreement_nod', category: 'conversation', loop: false, oneShot: true, defaultFade: 0.32, fallbackLib: 'LIB_communication_thumbsup' },
  SAKI_explain_hands: { clip: 'SAKI_explain_hands', category: 'conversation', loop: false, oneShot: true, defaultFade: 0.36, fallbackLib: 'LIB_communication_explain' },
  SAKI_open_palm: { clip: 'SAKI_open_palm', category: 'conversation', loop: false, oneShot: true, defaultFade: 0.36, fallbackLib: 'LIB_communication_explain' },
  SAKI_emphasis_subtle: { clip: 'SAKI_emphasis_subtle', category: 'conversation', loop: false, oneShot: true, defaultFade: 0.35, standingOnly: true, fallbackLib: 'LIB_communication_point' },
  SAKI_thinking: { clip: 'SAKI_thinking', category: 'conversation', loop: true, oneShot: false, defaultFade: 0.40, fallbackLib: 'LIB_thinking' },

  // Emotional
  SAKI_calm_attentive: { clip: 'SAKI_calm_attentive', category: 'emotional', loop: true, oneShot: false, defaultFade: 0.45, fallbackLib: 'LIB_idle' },
  SAKI_thoughtful: { clip: 'SAKI_thoughtful', category: 'emotional', loop: true, oneShot: false, defaultFade: 0.42, fallbackLib: 'LIB_thinking' },
  SAKI_reassuring: { clip: 'SAKI_reassuring', category: 'emotional', loop: false, oneShot: true, defaultFade: 0.36, fallbackLib: 'LIB_communication_explain' },
  SAKI_concerned: { clip: 'SAKI_concerned', category: 'emotional', loop: false, oneShot: true, defaultFade: 0.36, fallbackLib: 'LIB_idle' },
  SAKI_surprised: { clip: 'SAKI_surprised', category: 'emotional', loop: false, oneShot: true, defaultFade: 0.25, fallbackLib: 'LIB_idle_shift' },

  // Interaction & Locomotion
  SAKI_greeting_wave: { clip: 'SAKI_greeting_wave', category: 'interaction', loop: false, oneShot: true, defaultFade: 0.35, fallbackLib: 'LIB_greeting_wave' },
  SAKI_greeting_namaste: { clip: 'SAKI_greeting_namaste', category: 'interaction', loop: false, oneShot: true, defaultFade: 0.38, fallbackLib: 'LIB_greeting_namaste' },
  SAKI_sit_down: { clip: 'SAKI_sit_down', category: 'posture', loop: false, oneShot: true, defaultFade: 0.40, fallbackLib: 'LIB_sitting_down' },
  SAKI_sit_idle: { clip: 'SAKI_sit_idle', category: 'posture', loop: true, oneShot: false, defaultFade: 0.40, fallbackLib: 'LIB_sitting_idle' },
  SAKI_stand_up: { clip: 'SAKI_stand_up', category: 'posture', loop: false, oneShot: true, defaultFade: 0.40, fallbackLib: 'LIB_standing_up' },
  SAKI_turning: { clip: 'SAKI_turning', category: 'locomotion', loop: false, oneShot: true, defaultFade: 0.35, fallbackLib: 'LIB_turning' },
  SAKI_walk: { clip: 'SAKI_walk', category: 'locomotion', loop: true, oneShot: false, defaultFade: 0.28, fallbackLib: 'LIB_walk' },
  SAKI_walk_stop: { clip: 'SAKI_walk_stop', category: 'locomotion', loop: false, oneShot: true, defaultFade: 0.32, fallbackLib: 'LIB_stop' },
};

const ML_TO_SAKI_PREFERRED: Record<string, SakiAnimationName> = {
  ML_idle_relaxed: 'SAKI_idle_breathing',
  ML_idle_weight_shift: 'SAKI_idle_weight_shift',
  ML_gentle_nod: 'SAKI_gentle_nod',
  ML_acknowledgement: 'SAKI_agreement_nod',
  ML_explain_hands: 'SAKI_explain_hands',
  ML_open_palm_conversation: 'SAKI_open_palm',
  ML_chatting_expressive: 'SAKI_explain_hands',
  ML_emphasis_point: 'SAKI_emphasis_subtle',
  ML_thinking_look: 'SAKI_thinking',
  ML_head_turn: 'SAKI_subtle_head_look',
  ML_standing_transition: 'SAKI_posture_adjust',
  ML_sit_enter: 'SAKI_sit_down',
  ML_sit_idle: 'SAKI_sit_idle',
  ML_sit_talking: 'SAKI_sit_idle',
  ML_stand_exit: 'SAKI_stand_up',
  ML_walk_formal: 'SAKI_walk',
};

const LIB_TO_SAKI_PREFERRED: Record<string, SakiAnimationName> = {
  LIB_idle: 'SAKI_idle_breathing',
  LIB_idle_shift: 'SAKI_idle_weight_shift',
  LIB_listening_nod: 'SAKI_listening_posture',
  LIB_communication_thumbsup: 'SAKI_agreement_nod',
  LIB_communication_explain: 'SAKI_open_palm',
  LIB_communication_point: 'SAKI_emphasis_subtle',
  LIB_thinking: 'SAKI_thinking',
  LIB_greeting_wave: 'SAKI_greeting_wave',
  LIB_greeting_namaste: 'SAKI_greeting_namaste',
  LIB_namaste_hold: 'SAKI_greeting_namaste',
  LIB_sitting_down: 'SAKI_sit_down',
  LIB_sitting_idle: 'SAKI_sit_idle',
  LIB_standing_up: 'SAKI_stand_up',
  LIB_turning: 'SAKI_turning',
  LIB_walk: 'SAKI_walk',
  LIB_stop: 'SAKI_walk_stop',
};

const ML_TO_LIB_FALLBACK: Record<string, string> = {
  ML_idle_relaxed: 'LIB_idle',
  ML_idle_weight_shift: 'LIB_idle_shift',
  ML_gentle_nod: 'LIB_listening_nod',
  ML_acknowledgement: 'LIB_communication_thumbsup',
  ML_explain_hands: 'LIB_communication_explain',
  ML_open_palm_conversation: 'LIB_communication_explain',
  ML_chatting_expressive: 'LIB_communication_explain',
  ML_emphasis_point: 'LIB_communication_point',
  ML_thinking_look: 'LIB_thinking',
  ML_head_turn: 'LIB_idle_shift',
  ML_standing_transition: 'LIB_idle_shift',
  ML_sit_enter: 'LIB_sitting_down',
  ML_sit_idle: 'LIB_sitting_idle',
  ML_sit_talking: 'LIB_sitting_idle',
  ML_stand_exit: 'LIB_standing_up',
  ML_walk_formal: 'LIB_walk',
};

const LIB_TO_ML_PREFERRED: Record<string, string> = {
  LIB_idle: 'ML_idle_relaxed',
  LIB_idle_shift: 'ML_idle_weight_shift',
  LIB_listening_nod: 'ML_gentle_nod',
  LIB_communication_thumbsup: 'ML_acknowledgement',
  LIB_communication_explain: 'ML_open_palm_conversation',
  LIB_communication_point: 'ML_emphasis_point',
  LIB_thinking: 'ML_thinking_look',
  LIB_sitting_down: 'ML_sit_enter',
  LIB_sitting_idle: 'ML_sit_idle',
  LIB_standing_up: 'ML_stand_exit',
  LIB_walk: 'ML_walk_formal',
};

const SAKI_SPEAKING_GESTURE_CYCLE: SakiAnimationName[] = [
  'SAKI_open_palm',
  'SAKI_explain_hands',
  'SAKI_emphasis_subtle',
  'SAKI_agreement_nod',
];

const ML_SPEAKING_GESTURE_CYCLE: string[] = [
  'ML_open_palm_conversation',
  'ML_explain_hands',
  'ML_chatting_expressive',
  'ML_emphasis_point',
];

// One-shot clips that must play once and crossfade cleanly on finish (never loop indefinitely)
const ONE_SHOT_ONLY_CLIPS = new Set<string>([
  ...Object.values(SAKI_ANIMATION_REGISTRY)
    .filter((entry) => entry.oneShot)
    .map((entry) => entry.clip),
  'ML_open_palm_conversation',
  'ML_explain_hands',
  'ML_chatting_expressive',
  'ML_emphasis_point',
  'ML_head_turn',
  'ML_acknowledgement',
  'ML_standing_transition',
  'ML_sit_enter',
  'ML_stand_exit',
  'LIB_greeting_wave',
  'LIB_greeting_namaste',
  'LIB_communication_point',
  'LIB_communication_thumbsup',
  'LIB_idle_shift',
  'LIB_sitting_down',
  'LIB_standing_up',
  'LIB_turning',
  'LIB_stop',
  'LIB_reach',
  'LIB_pickup_place',
]);

const IDLE_LOOP_CLIPS = new Set<string>([
  'SAKI_idle_breathing',
  'SAKI_relaxed_hands',
  'SAKI_calm_attentive',
  'ML_idle_relaxed',
  'LIB_idle',
]);

const IDLE_SHIFT_CLIPS = new Set<string>([
  'SAKI_idle_weight_shift',
  'SAKI_posture_adjust',
  'ML_idle_weight_shift',
  'LIB_idle_shift',
]);

const SIT_ENTER_CLIPS = new Set<string>(['SAKI_sit_down', 'ML_sit_enter', 'LIB_sitting_down']);
const STAND_EXIT_CLIPS = new Set<string>(['SAKI_stand_up', 'ML_stand_exit', 'LIB_standing_up']);

export class AvatarAnimationController {
  private mixer: THREE.AnimationMixer;
  private actions: Map<string, THREE.AnimationAction> = new Map();
  private canonicalNames: string[] = [];
  private currentAction: THREE.AnimationAction | null = null;
  private currentClipName: string = '';
  private standingIdleClip: string = 'LIB_idle';
  private seatedIdleClip: string = 'LIB_sitting_idle';
  private hasSakiLibrary: boolean = false;

  private posture: AvatarPosture = 'standing';
  private chairState: ChairPostureState = 'STANDING';
  private avatarState: AvatarState = 'IDLE';
  private speakingPoolIndex: number = 0;
  private idleShiftPoolIndex: number = 0;

  // Idempotent additive upper-body conversational gesture state for SEATED_SPEAKING
  // (strictly restricted to chest & forearms/wrists so pelvis/thighs/knees/feet stay rock-solid)
  private seatedChestBone: THREE.Bone | null = null;
  private seatedForearmL: THREE.Bone | null = null;
  private seatedForearmR: THREE.Bone | null = null;
  private seatedHandL: THREE.Bone | null = null;
  private seatedHandR: THREE.Bone | null = null;
  private seatedOverlayTime: number = 0;
  private seatedOverlayBlend: number = 0;
  private seatedOverlayApplied: Array<{ bone: THREE.Bone; invDelta: THREE.Quaternion }> = [];

  private _currentLooping: boolean = true;
  private _autoReturning: boolean = false;
  private onAutoReturnCallback?: (idleClip: string) => void;

  // Natural idle weight shift tracking
  private idleTimeCounter: number = 0;
  private nextIdleShiftInterval: number = 20.0;
  private isShiftingIdle: boolean = false;

  constructor(
    root: THREE.Object3D,
    animations: THREE.AnimationClip[],
    onAutoReturn?: (idleClip: string) => void
  ) {
    this.mixer = new THREE.AnimationMixer(root);
    this.onAutoReturnCallback = onAutoReturn;
    this.indexAnimations(animations);
    this.bindSeatedGestureBones(root);
    this.hasSakiLibrary = this.actions.has('SAKI_idle_breathing');

    if (this.hasSakiLibrary) {
      this.standingIdleClip = 'SAKI_idle_breathing';
      this.seatedIdleClip = this.actions.has('SAKI_sit_idle') ? 'SAKI_sit_idle' : 'LIB_sitting_idle';
    } else {
      this.standingIdleClip = this.actions.has('ML_idle_relaxed') ? 'ML_idle_relaxed' : 'LIB_idle';
      this.seatedIdleClip = this.actions.has('ML_sit_idle') ? 'ML_sit_idle' : 'LIB_sitting_idle';
    }
  }

  private bindSeatedGestureBones(root: THREE.Object3D): void {
    root.traverse((obj) => {
      if ((obj as THREE.Bone).isBone) {
        if (obj.name === 'DEF_chest') this.seatedChestBone = obj as THREE.Bone;
        else if (obj.name === 'DEF_lower_arm_L') this.seatedForearmL = obj as THREE.Bone;
        else if (obj.name === 'DEF_lower_arm_R') this.seatedForearmR = obj as THREE.Bone;
        else if (obj.name === 'DEF_hand_L') this.seatedHandL = obj as THREE.Bone;
        else if (obj.name === 'DEF_hand_R') this.seatedHandR = obj as THREE.Bone;
      }
    });
  }

  private indexAnimations(animations: THREE.AnimationClip[]): void {
    const namesSet = new Set<string>();
    for (const clip of animations) {
      const action = this.mixer.clipAction(clip);
      this.actions.set(clip.name, action);
      this.actions.set(clip.name.toLowerCase(), action);
      if (clip.name.startsWith('SAKI_') || clip.name.startsWith('ML_') || clip.name.startsWith('LIB_')) {
        namesSet.add(clip.name);
      }
      if (clip.name.startsWith('LIB_') && !this.actions.has(clip.name.substring(4))) {
        this.actions.set(clip.name.substring(4), action);
      }
      if (clip.name.startsWith('ML_') && !this.actions.has(clip.name.substring(3))) {
        this.actions.set(clip.name.substring(3), action);
      }
      if (clip.name.startsWith('SAKI_') && !this.actions.has(clip.name.substring(5))) {
        this.actions.set(clip.name.substring(5), action);
      }
    }
    this.canonicalNames = Array.from(namesSet);
  }

  public hasSakiClips(): boolean {
    return this.hasSakiLibrary;
  }

  public getRegistry(): Record<SakiAnimationName, AnimationRegistryEntry> {
    return SAKI_ANIMATION_REGISTRY;
  }

  public setPosture(posture: AvatarPosture): void {
    this.posture = posture;
  }

  public getPosture(): AvatarPosture {
    return this.posture;
  }

  public setChairState(chairState: ChairPostureState): void {
    this.chairState = chairState;
    if (chairState === 'SEATED_IDLE' || chairState === 'SEATED_SPEAKING') {
      this.posture = 'seated';
    } else if (chairState === 'STANDING' || chairState === 'APPROACHING_CHAIR' || chairState === 'LEAVING_CHAIR') {
      this.posture = 'standing';
    }
  }

  public getChairState(): ChairPostureState {
    return this.chairState;
  }

  public getClipDuration(name: string): number {
    const resolved = this.resolveClip(name) || name;
    const action = this.actions.get(resolved);
    return action ? action.getClip().duration : 2.5;
  }

  public playAtTime(name: string, timeSeconds: number, crossfadeDuration: number = 0.25, loop: boolean = false): boolean {
    const ok = this.play(name, crossfadeDuration, loop);
    if (!ok || !this.currentAction) return false;
    const dur = this.currentAction.getClip().duration || 2.5;
    this.currentAction.time = Math.max(0, Math.min(dur - 0.01, timeSeconds));
    return true;
  }

  public restoreSeatedSpeakingLayer(): void {
    for (let i = this.seatedOverlayApplied.length - 1; i >= 0; i--) {
      const { bone, invDelta } = this.seatedOverlayApplied[i];
      bone.quaternion.multiply(invDelta);
    }
    this.seatedOverlayApplied = [];
  }

  public applySeatedSpeakingLayer(deltaSeconds: number, audioEnergy: number = 0): void {
    const dt = Math.min(0.1, Math.max(0.001, deltaSeconds));
    const isSeatedSpeak = this.chairState === 'SEATED_SPEAKING' && this.posture === 'seated';
    const targetBlend = isSeatedSpeak ? 1.0 : 0.0;
    this.seatedOverlayBlend += (targetBlend - this.seatedOverlayBlend) * (1 - Math.exp(-dt * 6.5));
    if (this.seatedOverlayBlend < 0.002) {
      this.seatedOverlayBlend = 0;
      if (!isSeatedSpeak) this.seatedOverlayTime = 0;
      return;
    }

    this.seatedOverlayTime += dt * (1.0 + Math.min(0.45, audioEnergy * 0.6));
    const amp = this.seatedOverlayBlend * (0.65 + Math.min(0.55, audioEnergy * 0.8));
    const t = this.seatedOverlayTime;

    const applyDelta = (bone: THREE.Bone | null, eulerX: number, eulerY: number, eulerZ: number) => {
      if (!bone) return;
      const qDelta = new THREE.Quaternion().setFromEuler(new THREE.Euler(eulerX, eulerY, eulerZ, 'XYZ'));
      bone.quaternion.multiply(qDelta);
      this.seatedOverlayApplied.push({ bone, invDelta: qDelta.clone().invert() });
    };

    // Subtle chest conversational breath/sway + upward non-penetrating forearm/palm conversational inflection
    // (Positive upward forearm lift keeps hands strictly above lap/thighs and clear of armrests)
    const liftL = Math.max(0, 0.5 + 0.5 * Math.sin(t * 2.1)) * 0.14 * amp;
    const liftR = Math.max(0, 0.5 + 0.5 * Math.sin(t * 1.85 + 1.4)) * 0.12 * amp;
    applyDelta(this.seatedChestBone, 0.022 * Math.sin(t * 1.4) * amp, 0.018 * Math.sin(t * 0.9) * amp, 0);
    applyDelta(this.seatedForearmL, -liftL, 0.04 * Math.sin(t * 1.7) * amp, 0);
    applyDelta(this.seatedForearmR, -liftR, -0.04 * Math.sin(t * 1.5 + 1.1) * amp, 0);
    applyDelta(this.seatedHandL, 0, -0.08 * Math.sin(t * 2.1) * amp, 0.06 * Math.cos(t * 1.9) * amp);
    applyDelta(this.seatedHandR, 0, 0.08 * Math.sin(t * 1.85 + 1.4) * amp, -0.06 * Math.cos(t * 1.6) * amp);
  }

  public setAvatarState(state: AvatarState): void {
    this.avatarState = state;
  }

  public getPreferredIdleClip(): string {
    return this.posture === 'seated' ? this.seatedIdleClip : this.standingIdleClip;
  }

  public getPreferredClipForState(state: AvatarState): string {
    if (this.posture === 'seated') {
      if (this.hasSakiLibrary && this.actions.has('SAKI_sit_idle')) return 'SAKI_sit_idle';
      if (state === 'SPEAKING' && this.actions.has('ML_sit_talking')) return 'ML_sit_talking';
      return this.seatedIdleClip;
    }

    if (this.hasSakiLibrary) {
      switch (state) {
        case 'LISTENING':
          return this.actions.has('SAKI_listening_posture') ? 'SAKI_listening_posture' : 'LIB_listening_nod';
        case 'INTERRUPTED':
          return this.actions.has('SAKI_gentle_nod') ? 'SAKI_gentle_nod' : 'SAKI_listening_posture';
        case 'THINKING':
        case 'PREPARING':
          return this.actions.has('SAKI_thinking') ? 'SAKI_thinking' : 'LIB_thinking';
        case 'SPEAKING':
          return this.actions.has('SAKI_open_palm') ? 'SAKI_open_palm' : 'LIB_communication_explain';
        case 'GREETING':
          return this.actions.has('SAKI_greeting_wave') ? 'SAKI_greeting_wave' : 'LIB_greeting_wave';
        case 'REACTING':
        case 'CELEBRATING':
          return this.actions.has('SAKI_agreement_nod') ? 'SAKI_agreement_nod' : 'LIB_communication_thumbsup';
        case 'SITTING':
          return this.seatedIdleClip;
        default:
          return this.standingIdleClip;
      }
    }

    switch (state) {
      case 'LISTENING':
      case 'INTERRUPTED':
        return this.actions.has('ML_gentle_nod') ? 'ML_gentle_nod' : 'LIB_listening_nod';
      case 'THINKING':
      case 'PREPARING':
        return this.actions.has('ML_thinking_look') ? 'ML_thinking_look' : 'LIB_thinking';
      case 'SPEAKING':
        return this.actions.has('ML_open_palm_conversation') ? 'ML_open_palm_conversation' : 'LIB_communication_explain';
      case 'GREETING':
        return 'LIB_greeting_wave';
      case 'REACTING':
      case 'CELEBRATING':
        return this.actions.has('ML_acknowledgement') ? 'ML_acknowledgement' : 'LIB_communication_thumbsup';
      case 'SITTING':
        return this.seatedIdleClip;
      default:
        return this.standingIdleClip;
    }
  }

  public getPreferredSitEnterClip(): string {
    if (this.hasSakiLibrary && this.actions.has('SAKI_sit_down')) return 'SAKI_sit_down';
    if (this.actions.has('ML_sit_enter')) return 'ML_sit_enter';
    return 'LIB_sitting_down';
  }

  public getPreferredStandExitClip(): string {
    if (this.hasSakiLibrary && this.actions.has('SAKI_stand_up')) return 'SAKI_stand_up';
    if (this.actions.has('ML_stand_exit')) return 'ML_stand_exit';
    return 'LIB_standing_up';
  }

  public getPreferredWalkClip(): string {
    if (this.hasSakiLibrary && this.actions.has('SAKI_walk')) return 'SAKI_walk';
    if (this.actions.has('ML_walk_formal')) return 'ML_walk_formal';
    return 'LIB_walk';
  }

  public getPreferredWalkStopClip(): string {
    if (this.hasSakiLibrary && this.actions.has('SAKI_walk_stop')) return 'SAKI_walk_stop';
    if (this.actions.has('LIB_stop')) return 'LIB_stop';
    return this.getPreferredIdleClip();
  }

  public getPreferredTurningClip(): string {
    if (this.hasSakiLibrary && this.actions.has('SAKI_turning')) return 'SAKI_turning';
    if (this.actions.has('LIB_turning')) return 'LIB_turning';
    return this.getPreferredIdleClip();
  }

  public getAvailableClips(): string[] {
    return [...this.canonicalNames];
  }

  public resolveClip(name: string): string | null {
    const idleFallback = this.getPreferredIdleClip();
    if (!name) return this.actions.has(idleFallback) ? idleFallback : null;

    // Preserve explicit LIB_* / SAKI_* / ML_* clips directly when present in loaded GLB
    if (this.actions.has(name)) {
      if (this.posture === 'seated') {
        const reg = SAKI_ANIMATION_REGISTRY[name as SakiAnimationName];
        if (reg?.standingOnly) return this.seatedIdleClip;
      }
      return name;
    }

    // If running on production GLB (no SAKI_* clips loaded), map SAKI_* cleanly to LIB_* fallback
    if (!this.hasSakiLibrary && name in SAKI_ANIMATION_REGISTRY) {
      const libFromSaki = SAKI_ANIMATION_REGISTRY[name as SakiAnimationName].fallbackLib;
      if (this.actions.has(libFromSaki)) return libFromSaki;
    }

    // Upgrade Phase 5C ML_* requests seamlessly to SAKI_* when candidate GLB is active
    if (this.hasSakiLibrary) {
      const sakiFromMl = ML_TO_SAKI_PREFERRED[name];
      if (sakiFromMl && this.actions.has(sakiFromMl)) {
        const reg = SAKI_ANIMATION_REGISTRY[sakiFromMl];
        if (this.posture === 'seated' && reg?.standingOnly) return this.seatedIdleClip;
        return sakiFromMl;
      }
      const sakiFromLib = LIB_TO_SAKI_PREFERRED[name];
      if (sakiFromLib && this.actions.has(sakiFromLib)) return sakiFromLib;
    }

    const mlUpgrade = LIB_TO_ML_PREFERRED[name];
    if (mlUpgrade && this.actions.has(mlUpgrade)) return mlUpgrade;

    const libFallback = ML_TO_LIB_FALLBACK[name];
    if (libFallback && this.actions.has(libFallback)) return libFallback;

    const lower = name.toLowerCase();
    if (this.actions.has(lower)) {
      const exactCanonical = this.canonicalNames.find((c) => c.toLowerCase() === lower);
      return exactCanonical || lower;
    }

    for (const canonical of this.canonicalNames) {
      if (canonical.toLowerCase().includes(lower)) return canonical;
    }
    return this.actions.has(idleFallback) ? idleFallback : null;
  }

  public isValidClip(name: string): boolean {
    if (!name) return false;
    if (this.actions.has(name) || this.actions.has(name.toLowerCase())) return true;
    const sakiAlias = ML_TO_SAKI_PREFERRED[name];
    if (this.hasSakiLibrary && sakiAlias && this.actions.has(sakiAlias)) return true;
    const libAlias = ML_TO_LIB_FALLBACK[name];
    return Boolean(libAlias && this.actions.has(libAlias));
  }

  private stopStaleActions(exceptA: THREE.AnimationAction | null, exceptB: THREE.AnimationAction | null): void {
    const visited = new Set<THREE.AnimationAction>();
    for (const act of this.actions.values()) {
      if (visited.has(act)) continue;
      visited.add(act);
      if (act === exceptA || act === exceptB) continue;
      if (act.isRunning() || act.getEffectiveWeight() > 0) {
        act.stop();
        act.enabled = false;
      }
    }
  }

  public play(name: string, crossfadeDuration?: number, loop?: boolean): boolean {
    const resolvedName = this.resolveClip(name) || this.getPreferredIdleClip();
    const action = this.actions.get(resolvedName);
    if (!action) return false;

    const regEntry = SAKI_ANIMATION_REGISTRY[resolvedName as SakiAnimationName];
    const requestedLoop = loop ?? (regEntry ? regEntry.loop : true);
    const safeLoop = ONE_SHOT_ONLY_CLIPS.has(resolvedName) ? false : requestedLoop;
    const fadeSec = crossfadeDuration ?? regEntry?.defaultFade ?? 0.38;

    if (this.currentAction === action && action.isRunning() && this._currentLooping === safeLoop) {
      return true;
    }

    const prevAction = this.currentAction && this.currentAction !== action ? this.currentAction : null;
    this.stopStaleActions(action, prevAction);

    action.enabled = true;
    action.reset();
    action.setLoop(safeLoop ? THREE.LoopRepeat : THREE.LoopOnce, safeLoop ? Infinity : 1);
    action.clampWhenFinished = !safeLoop;

    if (prevAction && fadeSec > 0 && prevAction.enabled) {
      action.crossFadeFrom(prevAction, fadeSec, true);
    } else if (prevAction) {
      prevAction.stop();
    }
    action.play();

    this.currentAction = action;
    this.currentClipName = resolvedName;
    this._currentLooping = safeLoop;
    this._autoReturning = false;
    this.isShiftingIdle = IDLE_SHIFT_CLIPS.has(resolvedName) && !safeLoop;

    if (IDLE_LOOP_CLIPS.has(resolvedName)) {
      this.idleTimeCounter = 0;
      this.nextIdleShiftInterval = 18.0 + Math.random() * 10.0;
    }
    return true;
  }

  public playCommand(command: {
    clip?: string;
    animation_id?: string;
    fallback_clip?: string;
    blend_time?: number;
    transition_duration?: number;
    loop?: boolean;
  }): boolean {
    const requested = command.animation_id || command.clip || command.fallback_clip;
    if (!requested) return false;
    const resolved =
      this.resolveClip(requested) ||
      (command.fallback_clip ? this.resolveClip(command.fallback_clip) : null);
    if (!resolved) return false;
    const regEntry = SAKI_ANIMATION_REGISTRY[resolved as SakiAnimationName];
    const loop = command.loop ?? regEntry?.loop ?? true;
    const blendTime = command.blend_time ?? command.transition_duration ?? regEntry?.defaultFade ?? 0.38;
    return this.play(resolved, blendTime, loop);
  }

  public interrupt(): void {
    this._autoReturning = false;
    this.isShiftingIdle = false;
    if (this.posture === 'seated') {
      this.avatarState = 'LISTENING';
      this.play(this.seatedIdleClip, 0.25, true);
      return;
    }
    this.avatarState = 'LISTENING';
    if (this.hasSakiLibrary) {
      // Gentle listening nod one-shot -> cleanly settles into SAKI_listening_posture via update()
      const nodClip = this.actions.has('SAKI_gentle_nod') ? 'SAKI_gentle_nod' : 'SAKI_listening_posture';
      this.play(nodClip, 0.22, nodClip === 'SAKI_listening_posture');
      return;
    }
    const nodClip = this.actions.has('ML_gentle_nod') ? 'ML_gentle_nod' : 'LIB_listening_nod';
    this.play(nodClip, 0.22, true);
  }

  public cancel(): void {
    this.stopAll();
    this._currentLooping = true;
    this._autoReturning = false;
    this.isShiftingIdle = false;
  }

  public stopAll(): void {
    this.mixer.stopAllAction();
    this.currentAction = null;
    this.currentClipName = '';
  }

  private getSpeakingPool(): string[] {
    if (this.hasSakiLibrary) {
      return SAKI_SPEAKING_GESTURE_CYCLE.filter((clip) => {
        if (!this.actions.has(clip)) return false;
        const entry = SAKI_ANIMATION_REGISTRY[clip];
        if (this.posture === 'seated' && entry?.standingOnly) return false;
        return true;
      });
    }
    return ML_SPEAKING_GESTURE_CYCLE.filter((clip) => this.actions.has(clip));
  }

  public update(deltaSeconds: number): void {
    const dt = Math.min(0.1, Math.max(0.0, deltaSeconds));
    this.mixer.update(dt);

    // Subtle idle variation cadence when standing passively
    const isIdleLoop = this.posture === 'standing' && IDLE_LOOP_CLIPS.has(this.currentClipName);

    if (isIdleLoop && this.avatarState === 'IDLE') {
      this.idleTimeCounter += dt;
      if (this.idleTimeCounter >= this.nextIdleShiftInterval) {
        this.idleTimeCounter = 0;
        this.nextIdleShiftInterval = 18.0 + Math.random() * 12.0;
        if (this.hasSakiLibrary) {
          const shiftOptions = ['SAKI_idle_weight_shift', 'SAKI_posture_adjust'].filter((c) =>
            this.actions.has(c)
          );
          if (shiftOptions.length > 0) {
            const chosen = shiftOptions[this.idleShiftPoolIndex % shiftOptions.length];
            this.idleShiftPoolIndex += 1;
            this.play(chosen, 0.55, false);
          }
        } else {
          const shiftClip = this.actions.has('ML_idle_weight_shift')
            ? 'ML_idle_weight_shift'
            : 'LIB_idle_shift';
          this.play(shiftClip, 0.55, false);
        }
      }
    } else if (this.isShiftingIdle && this.currentAction && !this.currentAction.isRunning()) {
      this.isShiftingIdle = false;
      this.play(this.getPreferredIdleClip(), 0.55, true);
      return;
    }

    // Handle one-shot completion cleanly (posture transitions, listening settle, speaking gesture chaining, idle return)
    if (this.currentAction && !this._currentLooping && !this.currentAction.isRunning()) {
      if (SIT_ENTER_CLIPS.has(this.currentClipName)) {
        this.posture = 'seated';
        const sitTarget =
          this.avatarState === 'SPEAKING' && !this.hasSakiLibrary && this.actions.has('ML_sit_talking')
            ? 'ML_sit_talking'
            : this.seatedIdleClip;
        this.play(sitTarget, 0.30, true);
        return;
      }

      if (STAND_EXIT_CLIPS.has(this.currentClipName)) {
        this.posture = 'standing';
        if (this.avatarState === 'SPEAKING') {
          const pool = this.getSpeakingPool();
          const firstSpeak = pool[0] || this.getPreferredClipForState('SPEAKING');
          this.play(firstSpeak, 0.36, pool.length === 0);
        } else if (this.avatarState === 'LISTENING') {
          this.play(this.getPreferredClipForState('LISTENING'), 0.36, true);
        } else {
          this.play(this.standingIdleClip, 0.36, true);
        }
        return;
      }

      if (this.avatarState === 'SPEAKING') {
        if (this.posture === 'seated') {
          const seatedSpeak =
            !this.hasSakiLibrary && this.actions.has('ML_sit_talking') ? 'ML_sit_talking' : this.seatedIdleClip;
          this.play(seatedSpeak, 0.32, true);
        } else if (this.hasSakiLibrary && this.actions.has('SAKI_calm_attentive')) {
          // Return cleanly to poised calm attentive speaking hold after a one-shot gesture finishes
          // instead of triggering continuous back-to-back hand gestures on every sentence.
          this.play('SAKI_calm_attentive', 0.45, true);
        } else {
          const pool = this.getSpeakingPool();
          if (pool.length > 0) {
            this.speakingPoolIndex = (this.speakingPoolIndex + 1) % pool.length;
            this.play(pool[this.speakingPoolIndex], 0.38, false);
          } else {
            this.play(this.getPreferredClipForState('SPEAKING'), 0.38, true);
          }
        }
        return;
      }

      if (this.avatarState === 'LISTENING' || this.avatarState === 'THINKING' || this.avatarState === 'PREPARING') {
        const stateHoldClip = this.getPreferredClipForState(this.avatarState);
        if (this.currentClipName !== stateHoldClip) {
          this.play(stateHoldClip, 0.38, true);
        }
        return;
      }

      if (!this._autoReturning) {
        const targetIdle = this.getPreferredIdleClip();
        if (this.currentClipName !== targetIdle) {
          this._autoReturning = true;
          this.play(targetIdle, 0.45, true);
          if (this.onAutoReturnCallback) {
            this.onAutoReturnCallback(targetIdle);
          }
        }
      }
    }
  }

  public getCurrentClip(): string {
    return this.currentClipName;
  }

  public dispose(): void {
    this.mixer.stopAllAction();
    this.mixer.uncacheRoot(this.mixer.getRoot());
    this.actions.clear();
    this.canonicalNames = [];
  }
}
