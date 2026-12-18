export type AvatarState =
  | 'IDLE'
  | 'LISTENING'
  | 'THINKING'
  | 'PREPARING'
  | 'SPEAKING'
  | 'INTERRUPTED'
  | 'REACTING'
  | 'GREETING'
  | 'CELEBRATING'
  | 'SITTING'
  | 'STANDING';

export type RoomEnvironmentPreset =
  | 'classic_parlor'
  | 'classic_library'
  | 'classic_veranda'
  | 'lounge'
  | 'study'
  | 'studio'
  | 'cyber_night';
export type CameraFramingPreset = 'full_body' | 'conversational' | 'portrait' | 'cinematic';
export type LightingMoodPreset = 'warm_dusk' | 'daylight' | 'night_glow';
export type SakiViewMode = 'chat' | 'voice' | 'avatar';
export type AvatarPosture = 'standing' | 'seated';
export type EnvironmentInteractionKind = 'sit_chair' | 'stand_up';

export type ChairPostureState =
  | 'STANDING'
  | 'APPROACHING_CHAIR'
  | 'ALIGNING_WITH_CHAIR'
  | 'SITTING_DOWN'
  | 'SEATED_IDLE'
  | 'SEATED_SPEAKING'
  | 'PREPARING_TO_STAND'
  | 'STANDING_UP'
  | 'LEAVING_CHAIR';

export interface ChairGeometryCalibration {
  chairModel: 'ArmChair_01' | 'WoodenChair_01';
  chairScale: [number, number, number];
  seatSurfaceCenterLocal: [number, number, number];
  seatHeightY: number;
  seatDepthZ: number;
  seatWidthX: number;
  seatFrontEdgeZLocal: number;
  backrestInnerZLocal: number;
  hasArmrests: boolean;
  armrestInnerXLocal: number;
  armrestTopYLocal: number;
  chairForwardLocal: [number, number, number];
  avoidanceRadius: number;
  sitRootOffsetZ: number;
  approachOffsetZ: number;
  calibrationNotes: string;
}

export interface EnvironmentInteractionAnchors {
  standPosition: [number, number, number];
  standYaw: number;
  chairPosition: [number, number, number];
  chairYaw: number;
  seatApproachPosition: [number, number, number];
  seatSitPosition: [number, number, number];
  seatSitYaw: number;
  camSitPos?: [number, number, number];
  camSitTarget?: [number, number, number];
  calibration?: ChairGeometryCalibration;
}

export type GazeTarget =
  | 'user'
  | 'thinking_away'
  | 'downward_reflective'
  | 'glance_left'
  | 'glance_right';

export interface VisemeFrame {
  timestamp_ms: number;
  visemes: Record<string, number>;
}

export interface VisemeTrajectorySampleObject {
  t: number;
  w: Record<string, number>;
}

export type VisemeTrajectorySample = VisemeTrajectorySampleObject | Record<string, number>;

export interface VisemeTrajectory {
  chunk_id: string;
  turn_id?: string;
  fps: number;
  samples: VisemeTrajectorySample[];
  duration_seconds: number;
  total_duration?: number;
}

export type SakiAnimationName =
  | 'SAKI_idle_breathing'
  | 'SAKI_idle_weight_shift'
  | 'SAKI_posture_adjust'
  | 'SAKI_subtle_head_look'
  | 'SAKI_relaxed_hands'
  | 'SAKI_explain_hands'
  | 'SAKI_open_palm'
  | 'SAKI_gentle_nod'
  | 'SAKI_agreement_nod'
  | 'SAKI_thinking'
  | 'SAKI_emphasis_subtle'
  | 'SAKI_listening_posture'
  | 'SAKI_concerned'
  | 'SAKI_reassuring'
  | 'SAKI_thoughtful'
  | 'SAKI_surprised'
  | 'SAKI_calm_attentive'
  | 'SAKI_greeting_wave'
  | 'SAKI_greeting_namaste'
  | 'SAKI_sit_down'
  | 'SAKI_sit_idle'
  | 'SAKI_stand_up'
  | 'SAKI_turning'
  | 'SAKI_walk'
  | 'SAKI_walk_stop';

export type MotionLibraryAnimationName =
  | 'ML_idle_relaxed'
  | 'ML_idle_weight_shift'
  | 'ML_gentle_nod'
  | 'ML_acknowledgement'
  | 'ML_explain_hands'
  | 'ML_open_palm_conversation'
  | 'ML_chatting_expressive'
  | 'ML_emphasis_point'
  | 'ML_thinking_look'
  | 'ML_head_turn'
  | 'ML_standing_transition'
  | 'ML_sit_enter'
  | 'ML_sit_idle'
  | 'ML_sit_talking'
  | 'ML_stand_exit'
  | 'ML_walk_formal';

export type CanonicalAnimationName =
  | SakiAnimationName
  | MotionLibraryAnimationName
  | 'LIB_idle'
  | 'LIB_idle_shift'
  | 'LIB_greeting_namaste'
  | 'LIB_namaste_hold'
  | 'LIB_greeting_wave'
  | 'LIB_communication_explain'
  | 'LIB_communication_point'
  | 'LIB_communication_thumbsup'
  | 'LIB_thinking'
  | 'LIB_listening_nod'
  | 'LIB_walk'
  | 'LIB_turning'
  | 'LIB_sitting_down'
  | 'LIB_sitting_idle'
  | 'LIB_standing_up'
  | 'LIB_reach'
  | 'LIB_pickup_place'
  | 'LIB_stop';

export interface AvatarBehaviorCommand {
  clip?: CanonicalAnimationName | string;
  animation_id?: CanonicalAnimationName | string;
  fallback_clip?: CanonicalAnimationName | string;
  blend_time?: number;
  transition_duration?: number;
  loop?: boolean;
  priority?: string;
  request_id?: string;
  conversation_id?: string;
  turn_id?: string;
  blendshape_targets?: Record<string, number>;
  expression?: string;
  gaze?: GazeTarget | string;
  head_action?: string;
  camera_hint?: CameraFramingPreset | string;
  phase?: string;
  state?: AvatarState;
  posture?: AvatarPosture | string;
  interaction_target?: string | null;
  status?: string;
}

export interface AvatarWebSocketMessage {
  type: string;
  payload?: Record<string, unknown>;
  chunk_id?: string;
  turn_id?: string;
  session_id?: string;
}

export interface AvatarRuntimeMetrics {
  fps: number;
  activeClip: string;
  state: AvatarState;
  gaze: string;
  expression: string;
  cameraFraming: CameraFramingPreset;
  modelVariant: 'candidate' | 'phase5c' | 'production_fallback';
}
