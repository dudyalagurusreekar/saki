'use client';

import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { AvatarAnimationController } from './AvatarAnimationController';
import { AvatarExpressionController } from './AvatarExpressionController';
import { AvatarVisemeController } from './AvatarVisemeController';
import { AvatarGazeController } from './AvatarGazeController';
import { AvatarRoomEnvironment } from './AvatarRoomEnvironment';
import {
  ChairPostureStateMachine,
  computeSitDownRootFraction,
  computeStandUpRootFraction,
  isChairTransitionState,
  normalizeAngleDiff,
  smoothstep01,
  stepAngle,
} from './ChairPostureStateMachine';
import { SakiVoicePlayer } from '../core/engine/SakiVoicePlayer';
import {
  AvatarBehaviorCommand,
  AvatarPosture,
  AvatarRuntimeMetrics,
  AvatarState,
  ChairPostureState,
  VisemeTrajectory,
  RoomEnvironmentPreset,
  CameraFramingPreset,
  LightingMoodPreset,
} from './types';

export interface SakiAvatarViewportProps {
  state?: AvatarState | string;
  currentAnimation?: string;
  behaviorCommand?: AvatarBehaviorCommand | null;
  posture?: AvatarPosture;
  audioEnergy?: number;
  currentAudioTime?: number;
  activeTrajectory?: VisemeTrajectory | null;
  environmentPreset?: RoomEnvironmentPreset | 'none';
  cameraFraming?: CameraFramingPreset;
  lightingMood?: LightingMoodPreset;
  useCandidateModel?: boolean;
  usePhase5cCandidate?: boolean;
  showFps?: boolean;
  onMetrics?: (metrics: AvatarRuntimeMetrics) => void;
  onReady?: () => void;
  className?: string;
}

const DEFAULT_USE_CANDIDATE_MODEL =
  typeof process !== 'undefined' && process.env.NEXT_PUBLIC_SAKI_USE_CANDIDATE_MODEL === 'false'
    ? false
    : true;

const SIT_ENTER_CLIP_SET = new Set(['SAKI_sit_down', 'ML_sit_enter', 'LIB_sitting_down']);
const SIT_IDLE_CLIP_SET = new Set(['SAKI_sit_idle', 'ML_sit_idle', 'ML_sit_talking', 'LIB_sitting_idle']);
const STAND_EXIT_CLIP_SET = new Set(['SAKI_stand_up', 'ML_stand_exit', 'LIB_standing_up']);
const WALK_CLIP_SET = new Set(['SAKI_walk', 'ML_walk_formal', 'LIB_walk']);
const TURN_CLIP_SET = new Set(['SAKI_turning', 'LIB_turning']);
const WALK_STOP_CLIP_SET = new Set(['SAKI_walk_stop', 'LIB_stop']);

const CAMERA_FRAMING_PRESETS: Record<CameraFramingPreset, { pos: [number, number, number]; target: [number, number, number] }> = {
  full_body: { pos: [0, 0.98, 3.45], target: [0, 0.84, 0] },
  conversational: { pos: [0, 1.32, 1.85], target: [0, 1.24, 0] },
  portrait: { pos: [0, 1.48, 1.18], target: [0, 1.45, 0] },
  cinematic: { pos: [0.18, 1.06, 3.28], target: [0.02, 0.84, -0.12] },
};

function normalizeAvatarState(rawState?: AvatarState | string): AvatarState {
  const s = String(rawState || 'IDLE').toUpperCase();
  if (
    s === 'SPEAKING' ||
    s === 'LISTENING' ||
    s === 'THINKING' ||
    s === 'PREPARING' ||
    s === 'INTERRUPTED' ||
    s === 'REACTING' ||
    s === 'GREETING' ||
    s === 'CELEBRATING' ||
    s === 'SITTING' ||
    s === 'STANDING'
  ) {
    return s as AvatarState;
  }
  if (s === 'PROCESSING' || s === 'SEARCHING' || s === 'VISION' || s === 'REMEMBERING' || s === 'ACTING') {
    return 'THINKING';
  }
  return 'IDLE';
}

export const SakiAvatarViewport: React.FC<SakiAvatarViewportProps> = ({
  state = 'IDLE',
  currentAnimation,
  behaviorCommand = null,
  posture,
  audioEnergy = 0,
  currentAudioTime = 0,
  activeTrajectory = null,
  environmentPreset = 'classic_parlor',
  cameraFraming = 'cinematic',
  lightingMood = 'warm_dusk',
  useCandidateModel = DEFAULT_USE_CANDIDATE_MODEL,
  usePhase5cCandidate = true,
  showFps = false,
  onMetrics,
  onReady,
  className = '',
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [fps, setFps] = useState<number>(60);
  const [canvasKey, setCanvasKey] = useState<number>(0);
  const [modelVariant, setModelVariant] = useState<'candidate' | 'phase5c' | 'production_fallback'>(
    useCandidateModel ? 'candidate' : 'phase5c'
  );

  const rawResolvedState: AvatarState = normalizeAvatarState(state);
  const isCurrentlyPlayingAudio = typeof window !== 'undefined' ? SakiVoicePlayer.getInstance().getIsPlaying() : false;
  // Strict rule: if sound is not coming out of speaker, consider it strictly THINKING
  const resolvedState: AvatarState =
    (rawResolvedState === 'SPEAKING' && !isCurrentlyPlayingAudio) ? 'THINKING' : rawResolvedState;
  const inferredPosture: AvatarPosture =
    posture ||
    (behaviorCommand?.posture === 'seated' ||
    (currentAnimation ? SIT_ENTER_CLIP_SET.has(currentAnimation) || SIT_IDLE_CLIP_SET.has(currentAnimation) : false)
      ? 'seated'
      : 'standing');

  const activeClipName =
    currentAnimation ||
    behaviorCommand?.animation_id ||
    behaviorCommand?.clip ||
    (useCandidateModel
      ? inferredPosture === 'seated'
        ? 'SAKI_sit_idle'
        : resolvedState === 'SPEAKING'
        ? 'SAKI_open_palm'
        : resolvedState === 'LISTENING'
        ? 'SAKI_listening_posture'
        : resolvedState === 'INTERRUPTED'
        ? 'SAKI_gentle_nod'
        : resolvedState === 'THINKING' || resolvedState === 'PREPARING'
        ? 'SAKI_thinking'
        : resolvedState === 'GREETING'
        ? 'SAKI_greeting_wave'
        : 'SAKI_idle_breathing'
      : inferredPosture === 'seated'
      ? resolvedState === 'SPEAKING'
        ? 'ML_sit_talking'
        : 'ML_sit_idle'
      : resolvedState === 'SPEAKING'
      ? 'ML_open_palm_conversation'
      : resolvedState === 'LISTENING' || resolvedState === 'INTERRUPTED'
      ? 'ML_gentle_nod'
      : resolvedState === 'THINKING' || resolvedState === 'PREPARING'
      ? 'ML_thinking_look'
      : 'ML_idle_relaxed');

  const resolvedStateRef = useRef<AvatarState>(resolvedState);
  const postureRef = useRef<AvatarPosture>(inferredPosture);
  const audioEnergyRef = useRef<number>(audioEnergy);
  const currentAudioTimeRef = useRef<number>(currentAudioTime);
  const lastTrajectoryIdRef = useRef<string | null>(null);
  const onMetricsRef = useRef<typeof onMetrics>(onMetrics);

  useEffect(() => {
    resolvedStateRef.current = resolvedState;
  }, [resolvedState]);

  useEffect(() => {
    postureRef.current = inferredPosture;
  }, [inferredPosture]);

  useEffect(() => {
    audioEnergyRef.current = audioEnergy;
    currentAudioTimeRef.current = currentAudioTime;
  }, [audioEnergy, currentAudioTime]);

  useEffect(() => {
    onMetricsRef.current = onMetrics;
  }, [onMetrics]);

  const appliedPostureRef = useRef<AvatarPosture>('standing');

  // Explicit 9-state chair posture state machine (replaces ad-hoc chair choreography)
  const chairMachineRef = useRef<ChairPostureStateMachine>(new ChairPostureStateMachine());
  const standTurnStartedRef = useRef<boolean>(false);

  // Smooth damped camera transition state
  const camTransitionRef = useRef<{
    active: boolean;
    desiredPos: THREE.Vector3;
    desiredTarget: THREE.Vector3;
  }>({
    active: false,
    desiredPos: new THREE.Vector3(...(CAMERA_FRAMING_PRESETS[cameraFraming] || CAMERA_FRAMING_PRESETS.cinematic).pos),
    desiredTarget: new THREE.Vector3(...(CAMERA_FRAMING_PRESETS[cameraFraming] || CAMERA_FRAMING_PRESETS.cinematic).target),
  });

  const modelRef = useRef<THREE.Group | null>(null);
  const kurtiSitTargetsRef = useRef<Array<{ mesh: THREE.Mesh; idx: number }>>([]);
  const animControllerRef = useRef<AvatarAnimationController | null>(null);
  const exprControllerRef = useRef<AvatarExpressionController | null>(null);
  const visemeControllerRef = useRef<AvatarVisemeController | null>(null);
  const debugVisemeOverrideRef = useRef<{ active: boolean; timeSec: number; energy: number }>({
    active: false,
    timeSec: 0,
    energy: 0,
  });
  const gazeControllerRef = useRef<AvatarGazeController | null>(null);
  const roomEnvRef = useRef<AvatarRoomEnvironment | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const sceneRef = useRef<THREE.Scene | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const reqIdRef = useRef<number | null>(null);
  const clockRef = useRef<THREE.Clock>(new THREE.Clock());

  const frameCountRef = useRef(0);
  const lastFpsUpdateRef = useRef(0);

  // Setup Three.js scene & renderer once on mount
  useEffect(() => {
    lastFpsUpdateRef.current = performance.now();
    if (!containerRef.current || !canvasRef.current) return;

    const container = containerRef.current;
    const canvas = canvasRef.current;
    const width = container.clientWidth || 640;
    const height = container.clientHeight || 480;

    const scene = new THREE.Scene();
    sceneRef.current = scene;

    const initialFraming = CAMERA_FRAMING_PRESETS[cameraFraming] || CAMERA_FRAMING_PRESETS.cinematic;
    const camera = new THREE.PerspectiveCamera(36, width / height, 0.1, 45);
    camera.position.set(...initialFraming.pos);
    cameraRef.current = camera;

    const hasRoom = environmentPreset !== 'none';

    // Context loss & recovery listeners
    const handleContextLost = (e: Event) => {
      e.preventDefault();
      console.warn('SakiAvatarViewport: WebGL context lost event fired. Pausing render loop.');
      if (reqIdRef.current) {
        cancelAnimationFrame(reqIdRef.current);
        reqIdRef.current = null;
      }
    };

    const handleContextRestored = () => {
      console.info('SakiAvatarViewport: WebGL context restored. Rebuilding canvas...');
      setCanvasKey((prev) => prev + 1);
    };

    canvas.addEventListener('webglcontextlost', handleContextLost, false);
    canvas.addEventListener('webglcontextrestored', handleContextRestored, false);

    let renderer: THREE.WebGLRenderer;
    try {
      // Primary tier: High-performance WebGL2
      renderer = new THREE.WebGLRenderer({
        canvas,
        antialias: true,
        alpha: !hasRoom,
        powerPreference: 'high-performance',
      });
    } catch (errHighPerf) {
      console.warn('SakiAvatarViewport: High-performance WebGL creation failed, attempting default power preference...', errHighPerf);
      try {
        // Fallback tier 1: Default power preference, antialias off
        renderer = new THREE.WebGLRenderer({
          canvas,
          antialias: false,
          alpha: !hasRoom,
          powerPreference: 'default',
        });
      } catch (errDefault) {
        console.warn('SakiAvatarViewport: Default WebGL creation failed, attempting basic context...', errDefault);
        try {
          // Fallback tier 2: Minimal WebGL context
          renderer = new THREE.WebGLRenderer({
            canvas,
            antialias: false,
            alpha: true,
          });
        } catch (errFinal) {
          console.error('SakiAvatarViewport: Fatal WebGL context creation failure:', errFinal);
          setTimeout(() => {
            setLoadError(
              'Unable to create WebGL context. Please check that Hardware Acceleration is enabled in your browser settings (chrome://settings/system) and reload.'
            );
            setIsLoading(false);
          }, 0);
          return () => {
            canvas.removeEventListener('webglcontextlost', handleContextLost);
            canvas.removeEventListener('webglcontextrestored', handleContextRestored);
          };
        }
      }
    }

    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = hasRoom ? 1.12 : 1.05;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    if (hasRoom) {
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    }
    rendererRef.current = renderer;

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.06;
    controls.target.set(...initialFraming.target);
    controls.minDistance = 0.72;
    controls.maxDistance = 5.5;
    controls.maxPolarAngle = Math.PI / 2 + 0.04;
    controls.addEventListener('start', () => {
      camTransitionRef.current.active = false;
    });
    controlsRef.current = controls;

    if (hasRoom) {
      try {
        const roomEnv = new AvatarRoomEnvironment(scene);
        roomEnv.buildRoom(environmentPreset);
        roomEnv.setLighting(lightingMood);
        roomEnvRef.current = roomEnv;
      } catch (errRoom) {
        console.warn('SakiAvatarViewport: Room environment failed to build, falling back to basic lighting:', errRoom);
        const ambientLight = new THREE.AmbientLight(0xfff8f0, 1.15);
        scene.add(ambientLight);
        const keyLight = new THREE.DirectionalLight(0xfffaed, 2.1);
        keyLight.position.set(1.5, 2.2, 2.0);
        scene.add(keyLight);
      }
    } else {
      const ambientLight = new THREE.AmbientLight(0xfff8f0, 1.15);
      scene.add(ambientLight);
      const keyLight = new THREE.DirectionalLight(0xfffaed, 2.1);
      keyLight.position.set(1.5, 2.2, 2.0);
      scene.add(keyLight);
      const fillLight = new THREE.DirectionalLight(0xedf2ff, 1.2);
      fillLight.position.set(-1.8, 1.8, 1.5);
      scene.add(fillLight);
      const rimLight = new THREE.DirectionalLight(0xd4e4ff, 1.75);
      rimLight.position.set(0, 2.2, -1.8);
      scene.add(rimLight);
    }

    const loader = new GLTFLoader();

    const loc = typeof window !== 'undefined' ? window.location : null;
    const backendHost = loc ? loc.hostname : '127.0.0.1';
    const candidateModelUrl = '/models/saki_avatar_candidate.glb';
    const phase5cUrl = `http://${backendHost}:8000/api/v1/saki/behavior/phase5c-model`;
    const primaryUrl = useCandidateModel
      ? candidateModelUrl
      : usePhase5cCandidate
      ? phase5cUrl
      : '/models/saki_avatar.glb';

    const attachModel = (
      gltf: { scene: THREE.Group; animations: THREE.AnimationClip[] },
      variant: 'candidate' | 'phase5c' | 'production_fallback'
    ) => {
      const model = gltf.scene;
      model.position.set(0, 0, 0);

      if (hasRoom) {
        model.traverse((child) => {
          if (child instanceof THREE.Mesh) {
            child.castShadow = true;
            child.receiveShadow = true;
          }
        });
      }
      scene.add(model);
      modelRef.current = model;

      kurtiSitTargetsRef.current = [];
      model.traverse((child) => {
        if (child instanceof THREE.Mesh && child.name.includes('KURTI') && child.morphTargetDictionary) {
          const sitIdx = child.morphTargetDictionary['Seated_Skirt_Fold'];
          if (sitIdx !== undefined) {
            kurtiSitTargetsRef.current.push({ mesh: child, idx: sitIdx });
          }
        }
      });

      const animCtrl = new AvatarAnimationController(model, gltf.animations);
      const exprCtrl = new AvatarExpressionController(model);
      const headMesh = exprCtrl.getMesh();
      if (headMesh && !headMesh.userData.__sakiTeethAttached) {
        headMesh.userData.__sakiTeethAttached = true;
        try {
          // Attach subtle recessed ivory-white upper & lower teeth inside the mouth cavity behind the lip seam
          // (invisible when lips are closed, naturally visible when lips part during speech/smile)
          let headBone: THREE.Object3D = model;
          model.traverse((node) => {
            if (node.name === 'DEF_head') headBone = node;
          });
          model.updateMatrixWorld(true);
          const seamWorld = new THREE.Vector3(0, 1.4746, 0.1490);
          const seamLocal = headBone.worldToLocal(seamWorld.clone());
          const modelWorldQuat = model.getWorldQuaternion(new THREE.Quaternion());
          const headWorldQuat = headBone.getWorldQuaternion(new THREE.Quaternion());

          const mouthGroup = new THREE.Group();
          mouthGroup.name = 'SAKI_RecessedTeethInterior';
          mouthGroup.position.copy(seamLocal);
          mouthGroup.quaternion.copy(headWorldQuat.clone().invert().multiply(modelWorldQuat));

          const teethMat = new THREE.MeshStandardMaterial({
            color: 0xf4efe6,
            roughness: 0.28,
            metalness: 0.02,
            side: THREE.DoubleSide,
          });
          const cavityMat = new THREE.MeshStandardMaterial({
            color: 0x160509,
            roughness: 0.96,
            metalness: 0.0,
            side: THREE.DoubleSide,
          });

          // Gently curved upper & lower teeth arches aligned in model upright space behind actual outer lips
          // (world front ~ Z 0.1509 vs closed outer lips Z 0.1579 at Y 1.4746)
          const upperTeethGeo = new THREE.CylinderGeometry(0.0145, 0.0150, 0.0046, 16, 1, true, -Math.PI * 0.35, Math.PI * 0.70);
          const upperTeeth = new THREE.Mesh(upperTeethGeo, teethMat);
          upperTeeth.position.set(0, 0.0024, -0.0085);
          upperTeeth.scale.set(1.0, 1.0, 0.72);
          mouthGroup.add(upperTeeth);

          const lowerTeethGeo = new THREE.CylinderGeometry(0.0135, 0.0135, 0.0036, 16, 1, true, -Math.PI * 0.32, Math.PI * 0.64);
          const lowerTeeth = new THREE.Mesh(lowerTeethGeo, teethMat);
          lowerTeeth.position.set(0, -0.0046, -0.0095);
          lowerTeeth.scale.set(1.0, 1.0, 0.70);
          mouthGroup.add(lowerTeeth);

          const cavityGeo = new THREE.CylinderGeometry(0.0135, 0.0135, 0.020, 16, 1, true, -Math.PI * 0.35, Math.PI * 0.70);
          const cavity = new THREE.Mesh(cavityGeo, cavityMat);
          cavity.position.set(0, -0.0005, -0.0135);
          cavity.scale.set(1.0, 1.0, 0.72);
          mouthGroup.add(cavity);

          headBone.add(mouthGroup);
        } catch (teethErr) {
          console.warn('SakiAvatarViewport: Could not attach recessed teeth interior:', teethErr);
        }
      }
      const visemeCtrl = new AvatarVisemeController(headMesh);
      const gazeCtrl = new AvatarGazeController(model);

      animControllerRef.current = animCtrl;
      exprControllerRef.current = exprCtrl;
      visemeControllerRef.current = visemeCtrl;
      gazeControllerRef.current = gazeCtrl;

      appliedPostureRef.current = postureRef.current;
      animCtrl.setPosture(postureRef.current);
      if (postureRef.current === 'seated' && roomEnvRef.current) {
        chairMachineRef.current.forceState('APPROACHING_CHAIR');
        chairMachineRef.current.forceState('ALIGNING_WITH_CHAIR');
        chairMachineRef.current.forceState('SITTING_DOWN');
        chairMachineRef.current.forceState('SEATED_IDLE');
        chairMachineRef.current.setSitProgress(1);
        animCtrl.setChairState('SEATED_IDLE');
        const anchors = roomEnvRef.current.getInteractionAnchors();
        model.position.set(...anchors.seatSitPosition);
        model.rotation.y = anchors.seatSitYaw;
      } else {
        animCtrl.setChairState('STANDING');
      }
      animCtrl.setAvatarState(resolvedStateRef.current);
      setModelVariant(variant);
      animCtrl.play(animCtrl.getPreferredIdleClip(), 0.25, true);
      exprCtrl.applyStateEmotion(resolvedStateRef.current);
      gazeCtrl.setGazeTarget('user', resolvedStateRef.current);

      setIsLoading(false);
      if (onReady) onReady();
    };

    const loadFallbackModel = (url: string, variant: 'phase5c' | 'production_fallback') => {
      loader.load(
        url,
        (gltf) => attachModel(gltf, variant),
        undefined,
        (err) => {
          console.error(`Failed to load Saki 3D model (${url}):`, err);
          if (url !== '/models/saki_avatar.glb') {
            loadFallbackModel('/models/saki_avatar.glb', 'production_fallback');
          } else {
            setLoadError('Failed to load Saki 3D avatar');
            setIsLoading(false);
          }
        }
      );
    };

    loader.load(
      primaryUrl,
      (gltf) =>
        attachModel(
          gltf,
          useCandidateModel ? 'candidate' : usePhase5cCandidate ? 'phase5c' : 'production_fallback'
        ),
      undefined,
      () => {
        if (useCandidateModel && usePhase5cCandidate) {
          loadFallbackModel(phase5cUrl, 'phase5c');
        } else if (primaryUrl !== '/models/saki_avatar.glb') {
          loadFallbackModel('/models/saki_avatar.glb', 'production_fallback');
        } else {
          setLoadError('Failed to load Saki 3D avatar');
          setIsLoading(false);
        }
      }
    );

    clockRef.current.start();
    const animate = () => {
      reqIdRef.current = requestAnimationFrame(animate);
      const delta = Math.min(0.1, clockRef.current.getDelta());

      // Smooth damped camera preset tween
      if (camTransitionRef.current.active && cameraRef.current && controlsRef.current) {
        const k = 1 - Math.exp(-delta * 5.2);
        cameraRef.current.position.lerp(camTransitionRef.current.desiredPos, k);
        controlsRef.current.target.lerp(camTransitionRef.current.desiredTarget, k);
        if (
          cameraRef.current.position.distanceTo(camTransitionRef.current.desiredPos) < 0.005 &&
          controlsRef.current.target.distanceTo(camTransitionRef.current.desiredTarget) < 0.005
        ) {
          cameraRef.current.position.copy(camTransitionRef.current.desiredPos);
          controlsRef.current.target.copy(camTransitionRef.current.desiredTarget);
          camTransitionRef.current.active = false;
        }
      }

      // Read live audio state first so chair & speaking states sync in the same frame
      let liveTime = currentAudioTimeRef.current;
      let liveEnergy = audioEnergyRef.current;
      let isAudioPlaying = false;
      if (debugVisemeOverrideRef.current.active) {
        liveTime = debugVisemeOverrideRef.current.timeSec;
        isAudioPlaying = true;
        liveEnergy = debugVisemeOverrideRef.current.energy;
      } else {
        try {
          const vp = SakiVoicePlayer.getInstance();
          if (vp.getIsPlaying()) {
            isAudioPlaying = true;
            liveTime = vp.getCurrentTime();
            const metrics = vp.getMetrics();
            liveEnergy = metrics.smoothedVolume || metrics.rawVolume || liveEnergy;
          }
        } catch {
          // Fallback to props
        }
      }
      const isSpeakingActive = isAudioPlaying;

      // Advance explicit 9-state Chair Posture State Machine & Root Trajectory
      const model = modelRef.current;
      const roomEnv = roomEnvRef.current;
      const animCtrl = animControllerRef.current;
      const cm = chairMachineRef.current;

      if (model && roomEnv && animCtrl) {
        const anchors = roomEnv.getInteractionAnchors();
        const approachPos = new THREE.Vector3(...anchors.seatApproachPosition);
        const seatPos = new THREE.Vector3(...anchors.seatSitPosition);
        const standPos = new THREE.Vector3(...anchors.standPosition);
        const walkClip = animCtrl.getPreferredWalkClip();
        const walkStopClip = animCtrl.getPreferredWalkStopClip();
        const turnClip = animCtrl.getPreferredTurningClip();
        const sitEnterClip = animCtrl.getPreferredSitEnterClip();
        const standExitClip = animCtrl.getPreferredStandExitClip();
        const sitDuration = animCtrl.getClipDuration(sitEnterClip);
        const standDuration = animCtrl.getClipDuration(standExitClip);
        const idleStandClip = animCtrl.getPreferredClipForState('IDLE');

        cm.tick(delta);
        const cState = cm.getState();

        if (cState === 'APPROACHING_CHAIR') {
          const wp = cm.getActiveWaypoint({ x: approachPos.x, z: approachPos.z });
          const dx = wp.x - model.position.x;
          const dz = wp.z - model.position.z;
          const dist = Math.hypot(dx, dz);
          if (dist > 0.032) {
            const walkYaw = Math.atan2(dx, dz);
            model.rotation.y = stepAngle(model.rotation.y, walkYaw, 6.8 * delta);
            const step = Math.min(dist, 0.90 * delta);
            model.position.x += (dx / dist) * step;
            model.position.z += (dz / dist) * step;
            model.position.y = 0;
            if (!WALK_CLIP_SET.has(animCtrl.getCurrentClip())) {
              animCtrl.play(walkClip, 0.22, true);
            }
          } else if (cm.advanceWaypoint()) {
            // Continue seamlessly along next obstacle-free waypoint
          } else {
            model.position.copy(approachPos);
            cm.resetAlignStop();
            cm.forceState('ALIGNING_WITH_CHAIR');
            animCtrl.setChairState('ALIGNING_WITH_CHAIR');
            animCtrl.play(animCtrl.hasSakiClips() ? walkStopClip : idleStandClip, 0.22, false);
          }
        } else if (cState === 'ALIGNING_WITH_CHAIR') {
          const elapsed = cm.getElapsed();
          const curClip = animCtrl.getCurrentClip();
          // Let SAKI_walk_stop finish initial deceleration settle (~0.28s) before pivoting body
          if (!cm.isAlignStopDone() && elapsed >= 0.28) {
            cm.markAlignStopDone();
            if (Math.abs(normalizeAngleDiff(anchors.seatSitYaw, model.rotation.y)) > 0.14 && !TURN_CLIP_SET.has(curClip)) {
              animCtrl.play(turnClip, 0.24, false);
            }
          }
          if (cm.isAlignStopDone()) {
            model.rotation.y = stepAngle(model.rotation.y, anchors.seatSitYaw, 5.2 * delta);
          }
          const yawDiff = Math.abs(normalizeAngleDiff(anchors.seatSitYaw, model.rotation.y));
          if ((cm.isAlignStopDone() && yawDiff < 0.035 && elapsed >= 0.50) || elapsed > 1.35) {
            model.rotation.y = anchors.seatSitYaw;
            model.position.copy(approachPos);
            cm.setSitProgress(0);
            cm.forceState('SITTING_DOWN');
            animCtrl.setChairState('SITTING_DOWN');
            animCtrl.play(sitEnterClip, 0.22, false);
          }
        } else if (cState === 'SITTING_DOWN') {
          const u = Math.min(1, cm.getElapsed() / Math.max(0.5, sitDuration));
          cm.setSitProgress(u);
          const rootFrac = computeSitDownRootFraction(u);
          model.position.lerpVectors(approachPos, seatPos, rootFrac);
          model.rotation.y = anchors.seatSitYaw;
          const curClip = animCtrl.getCurrentClip();
          if (SIT_IDLE_CLIP_SET.has(curClip) || u >= 1.0 || cm.getElapsed() > sitDuration + 0.35) {
            model.position.copy(seatPos);
            cm.setSitProgress(1);
            const seatedTarget: ChairPostureState =
              resolvedStateRef.current === 'SPEAKING' && isSpeakingActive ? 'SEATED_SPEAKING' : 'SEATED_IDLE';
            cm.forceState(seatedTarget);
            animCtrl.setChairState(seatedTarget);
            animCtrl.play(animCtrl.getPreferredIdleClip(), 0.28, true);
          }
        } else if (cState === 'SEATED_IDLE' || cState === 'SEATED_SPEAKING') {
          cm.syncSeatedSpeaking(resolvedStateRef.current === 'SPEAKING' && isSpeakingActive);
          const synced = cm.getState();
          animCtrl.setChairState(synced);
          // Zero pelvis drift: keep seated root locked strictly to calibrated seatPos & seatSitYaw
          model.position.lerp(seatPos, 1 - Math.exp(-delta * 12.0));
          model.rotation.y = stepAngle(model.rotation.y, anchors.seatSitYaw, 8.0 * delta);
          const curClip = animCtrl.getCurrentClip();
          if (!SIT_IDLE_CLIP_SET.has(curClip)) {
            animCtrl.play(animCtrl.getPreferredIdleClip(), 0.30, true);
          }
        } else if (cState === 'PREPARING_TO_STAND') {
          const u = Math.min(1, cm.getElapsed() / Math.max(0.5, standDuration));
          cm.setSitProgress(1 - computeStandUpRootFraction(u));
          model.position.copy(seatPos);
          model.rotation.y = anchors.seatSitYaw;
          if (!STAND_EXIT_CLIP_SET.has(animCtrl.getCurrentClip()) && cm.getElapsed() < 0.15) {
            animCtrl.play(standExitClip, 0.22, false);
          }
          if (u >= 0.28) {
            cm.forceState('STANDING_UP');
            animCtrl.setChairState('STANDING_UP');
          }
        } else if (cState === 'STANDING_UP') {
          // Account for continuous elapsed offset after PREPARING_TO_STAND (~0.70s inside 2.50s clip)
          const totalElapsed = Math.max(cm.getElapsed() + standDuration * 0.28, standDuration * 0.28);
          const u = Math.min(1, totalElapsed / Math.max(0.5, standDuration));
          const rootFrac = computeStandUpRootFraction(u);
          cm.setSitProgress(1 - rootFrac);
          model.position.lerpVectors(seatPos, approachPos, rootFrac);
          model.rotation.y = anchors.seatSitYaw;
          const curClip = animCtrl.getCurrentClip();
          const exitDone = totalElapsed >= standDuration * 0.96 || (!STAND_EXIT_CLIP_SET.has(curClip) && cm.getElapsed() > 0.35);
          if (exitDone || cm.getElapsed() > standDuration + 0.5) {
            model.position.copy(approachPos);
            cm.setSitProgress(0);
            standTurnStartedRef.current = false;
            cm.setWaypoints([{ x: standPos.x, z: standPos.z }]);
            cm.forceState('LEAVING_CHAIR');
            animCtrl.setChairState('LEAVING_CHAIR');
            animCtrl.play(walkClip, 0.24, true);
          }
        } else if (cState === 'LEAVING_CHAIR') {
          const wp = cm.getActiveWaypoint({ x: standPos.x, z: standPos.z });
          const dx = wp.x - model.position.x;
          const dz = wp.z - model.position.z;
          const dist = Math.hypot(dx, dz);
          if (!standTurnStartedRef.current && dist > 0.032) {
            const backYaw = Math.atan2(dx, dz);
            model.rotation.y = stepAngle(model.rotation.y, backYaw, 6.8 * delta);
            const step = Math.min(dist, 0.90 * delta);
            model.position.x += (dx / dist) * step;
            model.position.z += (dz / dist) * step;
            model.position.y = 0;
            if (!WALK_CLIP_SET.has(animCtrl.getCurrentClip())) {
              animCtrl.play(walkClip, 0.22, true);
            }
          } else if (!standTurnStartedRef.current && cm.advanceWaypoint()) {
            // Advance to next obstacle-clear waypoint
          } else {
            if (!standTurnStartedRef.current) {
              standTurnStartedRef.current = true;
              model.position.copy(standPos);
              if (animCtrl.hasSakiClips() && resolvedStateRef.current !== 'SPEAKING') {
                animCtrl.play(walkStopClip, 0.22, false);
              } else {
                const endClip = animCtrl.getPreferredClipForState(resolvedStateRef.current);
                animCtrl.play(endClip, 0.28, resolvedStateRef.current !== 'SPEAKING');
              }
            }
            model.rotation.y = stepAngle(model.rotation.y, anchors.standYaw, 6.2 * delta);
            const yawDiff = Math.abs(normalizeAngleDiff(anchors.standYaw, model.rotation.y));
            if ((yawDiff < 0.035 && !WALK_CLIP_SET.has(animCtrl.getCurrentClip())) || cm.getElapsed() > 3.5) {
              model.rotation.y = anchors.standYaw;
              model.position.copy(standPos);
              standTurnStartedRef.current = false;
              cm.forceState('STANDING');
              animCtrl.setChairState('STANDING');
              animCtrl.setPosture('standing');
              const settleClip = animCtrl.getPreferredClipForState(resolvedStateRef.current);
              animCtrl.play(settleClip, 0.35, resolvedStateRef.current !== 'SPEAKING' && resolvedStateRef.current !== 'GREETING');
            }
          }
        } else {
          // STANDING resting cleanly at stand anchor
          animCtrl.setChairState('STANDING');
          model.position.lerp(standPos, 1 - Math.exp(-delta * 10.0));
          model.rotation.y = stepAngle(model.rotation.y, anchors.standYaw, 8.0 * delta);
        }

        roomEnv.setContactShadowPosition(model.position.x, model.position.z);
      }

      // Smoothly fold/unfold KURTI_Saki Seated_Skirt_Fold synchronized directly with biomechanical sitProgress
      if (kurtiSitTargetsRef.current.length > 0 && animCtrl) {
        const cState = cm.getState();
        let skirtTarget = 0;
        if (cState === 'SEATED_IDLE' || cState === 'SEATED_SPEAKING' || cState === 'PREPARING_TO_STAND') {
          skirtTarget = 1;
        } else if (cState === 'SITTING_DOWN') {
          skirtTarget = smoothstep01((cm.getSitProgress() - 0.24) / 0.64);
        } else if (cState === 'STANDING_UP') {
          skirtTarget = smoothstep01(cm.getSitProgress());
        }
        for (const { mesh: kMesh, idx } of kurtiSitTargetsRef.current) {
          if (!kMesh.morphTargetInfluences) continue;
          const curW = kMesh.morphTargetInfluences[idx] || 0;
          kMesh.morphTargetInfluences[idx] = curW + (skirtTarget - curW) * Math.min(1, delta * 12);
        }
      }

      controlsRef.current?.update();

      // 0. Undo previous frame's additive eye/head and seated-speaking upper-body offsets
      gazeControllerRef.current?.restoreBeforeMixer();
      animControllerRef.current?.restoreSeatedSpeakingLayer();

      // 1. Advance skeletal animation + cyclic speaking / seated transitions
      animControllerRef.current?.update(delta);
      animControllerRef.current?.applySeatedSpeakingLayer(delta, liveEnergy);

      // 2. Additive eye/head gaze (disabled during walking/aligning locomotion so eyes stay steady)
      if (!isChairTransitionState(cm.getState())) {
        gazeControllerRef.current?.update(delta, resolvedStateRef.current);
      }

      exprControllerRef.current?.update(delta, isSpeakingActive);
      visemeControllerRef.current?.update(liveTime, delta, liveEnergy, isAudioPlaying);

      roomEnvRef.current?.update(delta);

      const collectActiveMorphs = () => {
        const hm = exprControllerRef.current?.getMesh();
        const out: Record<string, number> = {};
        if (hm?.morphTargetDictionary && hm.morphTargetInfluences) {
          for (const [mName, mIdx] of Object.entries(hm.morphTargetDictionary)) {
            const val = hm.morphTargetInfluences[mIdx] || 0;
            if (val > 0.001) out[mName] = Number(val.toFixed(4));
          }
        }
        return out;
      };

      if (typeof window !== 'undefined') {
        const dbgMorphs = collectActiveMorphs();
        const cmState = chairMachineRef.current.getState();
        const anchors = roomEnvRef.current?.getInteractionAnchors();
        (window as unknown as Record<string, unknown>).__sakiAvatarDebug = {
          activeClip: animControllerRef.current?.getCurrentClip() || '',
          posture: chairMachineRef.current.getPosture(),
          chairState: cmState,
          chairStage: isChairTransitionState(cmState) ? cmState : 'none',
          sitProgress: Number(chairMachineRef.current.getSitProgress().toFixed(4)),
          chairCalibration: anchors?.calibration || null,
          modelPos: model ? [Number(model.position.x.toFixed(4)), Number(model.position.y.toFixed(4)), Number(model.position.z.toFixed(4))] : null,
          modelYaw: model ? Number(model.rotation.y.toFixed(4)) : 0,
          setDebugCameraView: (pos: [number, number, number], target: [number, number, number]) => {
            if (!cameraRef.current || !controlsRef.current) return;
            camTransitionRef.current.active = false;
            cameraRef.current.position.set(...pos);
            controlsRef.current.target.set(...target);
            controlsRef.current.update();
            if (rendererRef.current && sceneRef.current) {
              rendererRef.current.render(sceneRef.current, cameraRef.current);
            }
          },
          getBoneWorldPositions: () => {
            const out: Record<string, [number, number, number]> = {};
            if (!model) return out;
            model.updateMatrixWorld(true);
            const wp = new THREE.Vector3();
            model.traverse((n) => {
              if ((n as THREE.Bone).isBone && (
                n.name.includes('hips') || n.name.includes('thigh') || n.name.includes('shin') ||
                n.name.includes('foot') || n.name.includes('toes') || n.name.includes('hand') || n.name.includes('head')
              )) {
                n.getWorldPosition(wp);
                out[n.name] = [Number(wp.x.toFixed(4)), Number(wp.y.toFixed(4)), Number(wp.z.toFixed(4))];
              }
            });
            return out;
          },
          activeTrajectoryId: visemeControllerRef.current?.getActiveTrajectoryId() || null,
          visemeWeights: visemeControllerRef.current?.getCurrentWeights() || {},
          morphsActive: dbgMorphs,
          debugMeshInfo: (() => {
            const info: Array<Record<string, unknown>> = [];
            if (model) {
              model.traverse((ch) => {
                if (ch instanceof THREE.Mesh) {
                  const mat = Array.isArray(ch.material) ? ch.material.map((m) => m.name) : ch.material?.name;
                  const aaArr = ch.geometry?.morphAttributes?.position?.[0];
                  const posA = ch.geometry?.attributes?.position;
                  let upMax = 0, loMin = 0, chMin = 0;
                  if (aaArr && posA && ch.name === 'GEO-body_female_realistic_2') {
                    for (let vi = 0; vi < posA.count; vi++) {
                      const py = posA.getY(vi);
                      const dy = aaArr.getY(vi);
                      if (py > 1.4435 && py < 1.456) upMax = Math.max(upMax, dy);
                      else if (py >= 1.427 && py <= 1.4435) loMin = Math.min(loMin, dy);
                      else if (py >= 1.400 && py < 1.427) chMin = Math.min(chMin, dy);
                    }
                  }
                  info.push({
                    name: ch.name,
                    mat,
                    verts: ch.geometry?.attributes?.position?.count || 0,
                    morphKeys: ch.morphTargetDictionary ? Object.keys(ch.morphTargetDictionary).length : 0,
                    aaNonZero: aaArr ? Array.from(aaArr.array as Float32Array).filter((v) => Math.abs(v) > 1e-4).length : 0,
                    aaUpMax: Number(upMax.toFixed(4)),
                    aaLoMin: Number(loMin.toFixed(4)),
                    aaChMin: Number(chMin.toFixed(4)),
                    aaIdxDict: ch.morphTargetDictionary?.['AA'] ?? null,
                    aaInf: ch.morphTargetInfluences ? ch.morphTargetInfluences[0] : null,
                    isExprTarget: ch === exprControllerRef.current?.getMesh(),
                    morphTargetsRelative: ch.geometry?.morphTargetsRelative,
                    threeRev: THREE.REVISION,
                  });
                }
              });
            }
            return info;
          })(),
          injectTestTrajectory: (traj: VisemeTrajectory | null) => {
            if (!visemeControllerRef.current) return;
            if (!traj) {
              debugVisemeOverrideRef.current = { active: false, timeSec: 0, energy: 0 };
              visemeControllerRef.current.neutralize();
              return;
            }
            debugVisemeOverrideRef.current = { active: true, timeSec: 0, energy: 0 };
            visemeControllerRef.current.loadTrajectory(traj);
            visemeControllerRef.current.startPlayback(0, true);
          },
          stepTestTime: (tSec: number, dtSec: number = 0.016, testEnergy: number = 0) => {
            debugVisemeOverrideRef.current = { active: true, timeSec: tSec, energy: testEnergy };
            exprControllerRef.current?.update(dtSec, true);
            visemeControllerRef.current?.update(tSec, dtSec, testEnergy, true);
            const dbgObj = (window as unknown as Record<string, Record<string, unknown>>).__sakiAvatarDebug;
            if (dbgObj) {
              dbgObj.morphsActive = collectActiveMorphs();
              dbgObj.visemeWeights = visemeControllerRef.current?.getCurrentWeights() || {};
            }
            if (rendererRef.current && sceneRef.current && cameraRef.current) {
              rendererRef.current.render(sceneRef.current, cameraRef.current);
            }
          },
        };
      }

      if (rendererRef.current && sceneRef.current && cameraRef.current) {
        rendererRef.current.render(sceneRef.current, cameraRef.current);
      }

      frameCountRef.current++;
      const now = performance.now();
      if (now - lastFpsUpdateRef.current >= 1000) {
        const measuredFps = Math.round((frameCountRef.current * 1000) / (now - lastFpsUpdateRef.current));
        setFps(measuredFps);
        if (onMetricsRef.current && animControllerRef.current) {
          onMetricsRef.current({
            fps: measuredFps,
            activeClip: animControllerRef.current.getCurrentClip() || animControllerRef.current.getPreferredIdleClip(),
            state: resolvedStateRef.current,
            gaze: gazeControllerRef.current?.getGazeMode() || 'user',
            expression: exprControllerRef.current?.getExpressionName() || 'friendly_smile',
            cameraFraming,
            modelVariant,
          });
        }
        frameCountRef.current = 0;
        lastFpsUpdateRef.current = now;
      }
    };
    animate();

    const handleResize = () => {
      if (!container || !renderer || !camera) return;
      const w = container.clientWidth;
      const h = container.clientHeight;
      if (w === 0 || h === 0) return;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };

    const resizeObserver = new ResizeObserver(handleResize);
    resizeObserver.observe(container);

    return () => {
      if (reqIdRef.current) cancelAnimationFrame(reqIdRef.current);
      resizeObserver.disconnect();
      canvas.removeEventListener('webglcontextlost', handleContextLost);
      canvas.removeEventListener('webglcontextrestored', handleContextRestored);
      animControllerRef.current?.dispose();
      roomEnvRef.current?.dispose();
      if (rendererRef.current) {
        rendererRef.current.dispose();
        // Note: Do NOT call forceContextLoss(): it causes WEBGL_lose_context and poisons the canvas node across React remounts/Strict Mode!
        rendererRef.current = null;
      }
    };
  }, [canvasKey]); // eslint-disable-line react-hooks/exhaustive-deps

  // Apply coordinated backend behavior, posture walk sequence & state transitions
  useEffect(() => {
    const animCtrl = animControllerRef.current;
    const exprCtrl = exprControllerRef.current;
    const visemeCtrl = visemeControllerRef.current;
    if (!animCtrl || !exprCtrl || !visemeCtrl) return;

    const cm = chairMachineRef.current;
    const reqClip = currentAnimation || behaviorCommand?.animation_id || behaviorCommand?.clip || '';
    const isSitEnter = SIT_ENTER_CLIP_SET.has(reqClip);
    const isSitClip = isSitEnter || SIT_IDLE_CLIP_SET.has(reqClip);
    const isStandExit = STAND_EXIT_CLIP_SET.has(reqClip);

    const desiredPosture: AvatarPosture = isStandExit
      ? 'standing'
      : isSitClip || inferredPosture === 'seated'
      ? 'seated'
      : 'standing';

    const prevAppliedPosture = appliedPostureRef.current;
    const postureChanged = desiredPosture !== prevAppliedPosture;

    animCtrl.setPosture(desiredPosture);
    animCtrl.setAvatarState(resolvedState);

    if (behaviorCommand?.blendshape_targets && Object.keys(behaviorCommand.blendshape_targets).length > 0) {
      exprCtrl.setEmotionTargets(behaviorCommand.blendshape_targets, behaviorCommand.expression);
    } else {
      exprCtrl.applyStateEmotion(resolvedState);
    }

    if (gazeControllerRef.current) {
      gazeControllerRef.current.setGazeTarget(behaviorCommand?.gaze, resolvedState);
    }

    // Safely handle voice interruption: never hijack locomotion or sit/stand clips mid-chair-transfer
    if (resolvedState === 'INTERRUPTED') {
      visemeCtrl.neutralize();
      if (!isChairTransitionState(cm.getState())) {
        animCtrl.interrupt();
      }
      return;
    }

    // Coordinate seated posture transitions (STANDING -> APPROACHING_CHAIR -> ALIGNING -> SITTING_DOWN, or mid-stand reversal)
    if ((isSitEnter || desiredPosture === 'seated') && postureChanged && prevAppliedPosture !== 'seated') {
      appliedPostureRef.current = 'seated';
      const anchors = roomEnvRef.current?.getInteractionAnchors();
      const model = modelRef.current;
      if (anchors && model) {
        const res = cm.requestSit(model.position, anchors);
        if (res.started) {
          animCtrl.setChairState(res.nextState);
          if (res.nextState === 'SITTING_DOWN' && res.reverseTimeFrac !== undefined) {
            const sitClip = animCtrl.getPreferredSitEnterClip();
            animCtrl.playAtTime(sitClip, res.reverseTimeFrac * animCtrl.getClipDuration(sitClip), 0.25, false);
          } else {
            animCtrl.play(animCtrl.getPreferredWalkClip(), 0.22, true);
          }
          if (anchors.camSitPos && anchors.camSitTarget) {
            camTransitionRef.current.desiredPos.set(...anchors.camSitPos);
            camTransitionRef.current.desiredTarget.set(...anchors.camSitTarget);
            camTransitionRef.current.active = true;
          }
        }
      }
      return;
    }

    // Coordinate standing transitions (SEATED -> PREPARING_TO_STAND -> STANDING_UP -> LEAVING_CHAIR -> STANDING, or mid-sit reversal)
    if ((isStandExit || desiredPosture === 'standing') && postureChanged && prevAppliedPosture !== 'standing') {
      appliedPostureRef.current = 'standing';
      const anchors = roomEnvRef.current?.getInteractionAnchors();
      const model = modelRef.current;
      if (anchors && model) {
        const res = cm.requestStand(model.position, anchors);
        if (res.started) {
          animCtrl.setChairState(res.nextState);
          if (res.nextState === 'STANDING_UP' && res.reverseTimeFrac !== undefined) {
            const standClip = animCtrl.getPreferredStandExitClip();
            animCtrl.playAtTime(standClip, (0.28 + res.reverseTimeFrac * 0.72) * animCtrl.getClipDuration(standClip), 0.25, false);
          } else if (res.nextState === 'PREPARING_TO_STAND') {
            animCtrl.play(animCtrl.getPreferredStandExitClip(), 0.22, false);
          } else if (res.nextState === 'LEAVING_CHAIR') {
            standTurnStartedRef.current = false;
            animCtrl.play(animCtrl.getPreferredWalkClip(), 0.22, true);
          }
          const defPreset = CAMERA_FRAMING_PRESETS[cameraFraming] || CAMERA_FRAMING_PRESETS.cinematic;
          camTransitionRef.current.desiredPos.set(...defPreset.pos);
          camTransitionRef.current.desiredTarget.set(...defPreset.target);
          camTransitionRef.current.active = true;
        }
      }
      return;
    }

    // Do not interrupt active walk/align/sit/stand choreography mid-step with idle or gesture updates
    if (isChairTransitionState(cm.getState())) {
      return;
    }

    // Keep SEATED_IDLE / SEATED_SPEAKING locked onto seated pose (additive layer drives seated speaking gestures)
    if (desiredPosture === 'seated') {
      const targetSeated: ChairPostureState = resolvedState === 'SPEAKING' ? 'SEATED_SPEAKING' : 'SEATED_IDLE';
      cm.syncSeatedSpeaking(resolvedState === 'SPEAKING');
      animCtrl.setChairState(targetSeated);
      const sitClip = animCtrl.getPreferredClipForState(resolvedState);
      animCtrl.play(sitClip, 0.35, true);
      return;
    }

    // Ignore stale one-shot sit/stand clip names once standing posture is active
    if (isSitEnter || isStandExit) {
      const targetClip = animCtrl.getPreferredClipForState(resolvedState);
      animCtrl.play(
        targetClip,
        0.38,
        resolvedState !== 'SPEAKING' && resolvedState !== 'GREETING'
      );
      return;
    }

    if (behaviorCommand && (behaviorCommand.animation_id || behaviorCommand.clip)) {
      animCtrl.playCommand(behaviorCommand);
    } else if (resolvedState === 'LISTENING') {
      animCtrl.play(animCtrl.getPreferredClipForState('LISTENING'), 0.35, true);
    } else if (resolvedState === 'THINKING' || resolvedState === 'PREPARING') {
      animCtrl.play(animCtrl.getPreferredClipForState('THINKING'), 0.40, true);
    } else if (resolvedState === 'SPEAKING') {
      const speakClip = currentAnimation || animCtrl.getPreferredClipForState('SPEAKING');
      animCtrl.play(speakClip, 0.36, false);
    } else if (resolvedState === 'REACTING' || resolvedState === 'CELEBRATING') {
      animCtrl.play(animCtrl.getPreferredClipForState('REACTING'), 0.35, false);
    } else if (resolvedState === 'GREETING') {
      animCtrl.play(animCtrl.getPreferredClipForState('GREETING'), 0.35, false);
    } else {
      animCtrl.play(animCtrl.getPreferredIdleClip(), 0.45, true);
    }
  }, [resolvedState, currentAnimation, behaviorCommand, inferredPosture]);

  // Environment & Lighting updates
  useEffect(() => {
    if (roomEnvRef.current && environmentPreset !== 'none') {
      roomEnvRef.current.buildRoom(environmentPreset);
      roomEnvRef.current.setLighting(lightingMood);
    }
  }, [environmentPreset, lightingMood]);

  // Smooth damped camera transition state
  useEffect(() => {
    if (appliedPostureRef.current === 'seated' && roomEnvRef.current) {
      const anchors = roomEnvRef.current.getInteractionAnchors();
      if (cameraFraming === 'portrait') {
        const [sx, , sz] = anchors.seatSitPosition;
        camTransitionRef.current.desiredPos.set(sx + 0.14, 1.24, sz + 1.05);
        camTransitionRef.current.desiredTarget.set(sx, 1.08, sz);
        camTransitionRef.current.active = true;
        return;
      }
      if (cameraFraming === 'cinematic' && anchors.camSitPos && anchors.camSitTarget) {
        camTransitionRef.current.desiredPos.set(...anchors.camSitPos);
        camTransitionRef.current.desiredTarget.set(...anchors.camSitTarget);
        camTransitionRef.current.active = true;
        return;
      }
    }
    const preset = CAMERA_FRAMING_PRESETS[cameraFraming] || CAMERA_FRAMING_PRESETS.cinematic;
    camTransitionRef.current.desiredPos.set(...preset.pos);
    camTransitionRef.current.desiredTarget.set(...preset.target);
    camTransitionRef.current.active = true;
  }, [cameraFraming]);

  // Viseme Trajectory Injection (starts playback clock ONCE per new chunk_id synced to audio t=0)
  useEffect(() => {
    if (!visemeControllerRef.current) return;
    if (activeTrajectory) {
      if (lastTrajectoryIdRef.current !== activeTrajectory.chunk_id) {
        lastTrajectoryIdRef.current = activeTrajectory.chunk_id;
        visemeControllerRef.current.loadTrajectory(activeTrajectory);
        const vp = SakiVoicePlayer.getInstance();
        visemeControllerRef.current.startPlayback(vp.getIsPlaying() ? 0 : currentAudioTimeRef.current, vp.getIsPlaying());
      }
    } else {
      lastTrajectoryIdRef.current = null;
      visemeControllerRef.current.neutralize();
    }
  }, [activeTrajectory]);

  return (
    <div
      ref={containerRef}
      className={`relative w-full h-full select-none overflow-hidden ${className}`}
    >
      <canvas
        key={canvasKey}
        ref={canvasRef}
        className="w-full h-full block cursor-grab active:cursor-grabbing outline-none"
      />

      {isLoading && (
        <div className="absolute inset-0 z-20 flex flex-col items-center justify-center bg-slate-950/80 backdrop-blur-md text-white transition-opacity duration-200">
          <div className="w-12 h-12 border-3 border-cyan-500/20 border-t-cyan-400 rounded-full animate-spin mb-4" />
          <p className="text-xs font-mono tracking-wider text-cyan-300">
            Materializing Saki 3D Companion...
          </p>
          <span className="text-[10px] text-slate-400 mt-1 font-mono">
            Loading Repaired Rig, Classic Rooms &amp; Motion Library
          </span>
        </div>
      )}

      {loadError && (
        <div className="absolute inset-0 z-20 flex flex-col items-center justify-center bg-slate-950/90 text-rose-400 p-6 text-center">
          <div className="text-3xl mb-2">⚠️</div>
          <p className="text-sm font-bold font-mono">{loadError}</p>
          <span className="text-xs text-slate-400 mt-2 max-w-sm">
            If hardware acceleration is disabled, enable &quot;Use graphics acceleration when available&quot; in Chrome settings (chrome://settings/system) and click below to retry.
          </span>
          <button
            onClick={() => {
              setLoadError(null);
              setIsLoading(true);
              setCanvasKey((prev) => prev + 1);
            }}
            className="mt-4 px-4 py-2 text-xs font-mono font-semibold rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white transition-colors shadow-lg cursor-pointer"
          >
            Retry 3D Initialization
          </button>
        </div>
      )}

      {showFps && !isLoading && (
        <div
          data-testid="avatar-hud-telemetry"
          className="absolute top-3 left-3 z-10 pointer-events-none flex items-center gap-2 px-2.5 py-1 rounded-md bg-slate-950/75 border border-slate-800 text-[10px] font-mono text-cyan-300"
        >
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
          <span>{fps} FPS</span>
          <span className="text-slate-500">|</span>
          <span className="text-slate-300">{activeClipName}</span>
          <span className="text-slate-500">|</span>
          <span className="text-slate-400">{resolvedState}</span>
        </div>
      )}
    </div>
  );
};

export default SakiAvatarViewport;
