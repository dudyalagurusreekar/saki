import * as THREE from 'three';
import { AvatarPosture, ChairPostureState, EnvironmentInteractionAnchors } from './types';

export const ALLOWED_CHAIR_TRANSITIONS: Record<ChairPostureState, ReadonlySet<ChairPostureState>> = {
  STANDING: new Set(['STANDING', 'APPROACHING_CHAIR']),
  APPROACHING_CHAIR: new Set(['APPROACHING_CHAIR', 'ALIGNING_WITH_CHAIR', 'LEAVING_CHAIR', 'STANDING']),
  ALIGNING_WITH_CHAIR: new Set(['ALIGNING_WITH_CHAIR', 'SITTING_DOWN', 'LEAVING_CHAIR']),
  SITTING_DOWN: new Set(['SITTING_DOWN', 'SEATED_IDLE', 'SEATED_SPEAKING', 'STANDING_UP']),
  SEATED_IDLE: new Set(['SEATED_IDLE', 'SEATED_SPEAKING', 'PREPARING_TO_STAND']),
  SEATED_SPEAKING: new Set(['SEATED_SPEAKING', 'SEATED_IDLE', 'PREPARING_TO_STAND']),
  PREPARING_TO_STAND: new Set(['PREPARING_TO_STAND', 'STANDING_UP', 'SITTING_DOWN']),
  STANDING_UP: new Set(['STANDING_UP', 'LEAVING_CHAIR', 'SITTING_DOWN']),
  LEAVING_CHAIR: new Set(['LEAVING_CHAIR', 'STANDING', 'APPROACHING_CHAIR']),
};

export interface ChairWalkWaypoint {
  x: number;
  z: number;
}

export function normalizeAngleDiff(target: number, current: number): number {
  let diff = (target - current) % (Math.PI * 2);
  if (diff > Math.PI) diff -= Math.PI * 2;
  if (diff < -Math.PI) diff += Math.PI * 2;
  return diff;
}

export function stepAngle(current: number, target: number, maxStep: number): number {
  const diff = normalizeAngleDiff(target, current);
  if (Math.abs(diff) <= maxStep) return target;
  return current + Math.sign(diff) * maxStep;
}

export function smoothstep01(t: number): number {
  const c = Math.max(0, Math.min(1, t));
  return c * c * (3 - 2 * c);
}

/**
 * Computes obstacle-free XZ waypoints from `fromPos` to `toPos` avoiding the chair's
 * collision cylinder (`chairCenter`, `avoidanceRadius`). If the straight segment passes
 * inside the chair footprint, inserts a front/tangent detour waypoint along chair forward.
 */
export function buildChairSafePath(
  fromX: number,
  fromZ: number,
  toX: number,
  toZ: number,
  anchors: EnvironmentInteractionAnchors
): ChairWalkWaypoint[] {
  const [cx, , cz] = anchors.chairPosition;
  const yaw = anchors.chairYaw;
  const radius = anchors.calibration?.avoidanceRadius ?? 0.44;

  const dx = toX - fromX;
  const dz = toZ - fromZ;
  const segLenSq = dx * dx + dz * dz;
  if (segLenSq < 1e-5) {
    return [{ x: toX, z: toZ }];
  }

  // Projection parameter t of chairCenter onto segment from->to
  const t = Math.max(0.05, Math.min(0.95, ((cx - fromX) * dx + (cz - fromZ) * dz) / segLenSq));
  const closestX = fromX + t * dx;
  const closestZ = fromZ + t * dz;
  const distToChair = Math.hypot(closestX - cx, closestZ - cz);

  if (distToChair < radius) {
    // Route safely around the chair on its open side toward approach/front
    const fwdX = Math.sin(yaw);
    const fwdZ = Math.cos(yaw);
    const rightX = Math.cos(yaw);
    const rightZ = -Math.sin(yaw);
    const midX = (fromX + toX) * 0.5;
    const midZ = (fromZ + toZ) * 0.5;
    const sideSign = (midX - cx) * rightX + (midZ - cz) * rightZ >= 0 ? 1 : -1;
    const detourDist = radius + 0.28;
    const wpX = Number((cx + fwdX * (radius + 0.22) + sideSign * rightX * detourDist * 0.65).toFixed(4));
    const wpZ = Number((cz + fwdZ * (radius + 0.22) + sideSign * rightZ * detourDist * 0.65).toFixed(4));
    return [
      { x: wpX, z: wpZ },
      { x: toX, z: toZ },
    ];
  }

  return [{ x: toX, z: toZ }];
}

/**
 * Synchronized biomechanical curve for pelvis root transfer during SAKI_sit_down (2.50s):
 * - Phase 1 (0..18%): feet planted, gentle knee unlock -> minimal root translation
 * - Phase 2 (18..86%): controlled hip flexion & backward pelvic lowering over seat
 * - Phase 3 (86..100%): settled contact atop seat surface
 */
export function computeSitDownRootFraction(normalizedTime: number): number {
  const u = Math.max(0, Math.min(1, normalizedTime));
  if (u <= 0.16) return 0.04 * smoothstep01(u / 0.16);
  if (u >= 0.88) return 0.96 + 0.04 * smoothstep01((u - 0.88) / 0.12);
  return 0.04 + 0.92 * smoothstep01((u - 0.16) / 0.72);
}

/**
 * Synchronized biomechanical curve for pelvis root transfer during PREPARING_TO_STAND -> STANDING_UP:
 * - Phase 1 (0..28%, PREPARING_TO_STAND): torso leans forward and feet stabilize on floor; pelvis stays at seat
 * - Phase 2 (28..92%, STANDING_UP): hips & knees extend smoothly toward approach standing anchor
 * - Phase 3 (92..100%): full upright balance at seatApproachPosition
 */
export function computeStandUpRootFraction(normalizedTime: number): number {
  const u = Math.max(0, Math.min(1, normalizedTime));
  if (u <= 0.28) return 0.0;
  if (u >= 0.92) return 1.0;
  return smoothstep01((u - 0.28) / 0.64);
}

export function isSeatedFamilyState(state: ChairPostureState): boolean {
  return (
    state === 'SITTING_DOWN' ||
    state === 'SEATED_IDLE' ||
    state === 'SEATED_SPEAKING' ||
    state === 'PREPARING_TO_STAND' ||
    state === 'STANDING_UP'
  );
}

export function isChairTransitionState(state: ChairPostureState): boolean {
  return (
    state !== 'STANDING' &&
    state !== 'SEATED_IDLE' &&
    state !== 'SEATED_SPEAKING'
  );
}

export class ChairPostureStateMachine {
  private state: ChairPostureState = 'STANDING';
  private desiredTarget: 'seated' | 'standing' = 'standing';
  private elapsed: number = 0;
  private alignSettledStop: boolean = false;
  private waypoints: ChairWalkWaypoint[] = [];
  private waypointIdx: number = 0;
  private sitProgress: number = 0; // 0 = standing at approach, 1 = seated in chair

  public getState(): ChairPostureState {
    return this.state;
  }

  public getPosture(): AvatarPosture {
    if (this.state === 'SEATED_IDLE' || this.state === 'SEATED_SPEAKING') {
      return 'seated';
    }
    if (this.state === 'STANDING' || this.state === 'APPROACHING_CHAIR' || this.state === 'LEAVING_CHAIR') {
      return 'standing';
    }
    return this.desiredTarget;
  }

  public getElapsed(): number {
    return this.elapsed;
  }

  public getSitProgress(): number {
    return this.sitProgress;
  }

  public getActiveWaypoint(fallback: ChairWalkWaypoint): ChairWalkWaypoint {
    return this.waypoints[this.waypointIdx] || fallback;
  }

  public advanceWaypoint(): boolean {
    if (this.waypointIdx + 1 < this.waypoints.length) {
      this.waypointIdx += 1;
      return true;
    }
    return false;
  }

  public canTransitionTo(next: ChairPostureState): boolean {
    return Boolean(ALLOWED_CHAIR_TRANSITIONS[this.state]?.has(next));
  }

  public forceState(next: ChairPostureState): boolean {
    if (!this.canTransitionTo(next)) {
      return false;
    }
    this.state = next;
    this.elapsed = 0;
    return true;
  }

  public setWaypoints(wps: ChairWalkWaypoint[]): void {
    this.waypoints = wps;
    this.waypointIdx = 0;
  }

  public isAlignStopDone(): boolean {
    return this.alignSettledStop;
  }

  public markAlignStopDone(): void {
    this.alignSettledStop = true;
  }

  public resetAlignStop(): void {
    this.alignSettledStop = false;
  }

  public tick(delta: number): void {
    this.elapsed += delta;
  }

  public setSitProgress(p: number): void {
    this.sitProgress = Math.max(0, Math.min(1, p));
  }

  public getDesiredTarget(): 'seated' | 'standing' {
    return this.desiredTarget;
  }

  public requestSit(
    modelPos: THREE.Vector3,
    anchors: EnvironmentInteractionAnchors
  ): { started: boolean; nextState: ChairPostureState; reverseTimeFrac?: number } {
    this.desiredTarget = 'seated';
    const [ax, , az] = anchors.seatApproachPosition;

    switch (this.state) {
      case 'SEATED_IDLE':
      case 'SEATED_SPEAKING':
      case 'APPROACHING_CHAIR':
      case 'ALIGNING_WITH_CHAIR':
      case 'SITTING_DOWN':
        return { started: false, nextState: this.state };

      case 'STANDING':
      case 'LEAVING_CHAIR': {
        this.state = 'APPROACHING_CHAIR';
        this.elapsed = 0;
        this.alignSettledStop = false;
        this.setWaypoints(buildChairSafePath(modelPos.x, modelPos.z, ax, az, anchors));
        return { started: true, nextState: this.state };
      }

      case 'PREPARING_TO_STAND':
      case 'STANDING_UP': {
        // Reversal mid-stand-up -> blend smoothly back down into SITTING_DOWN
        const sitFrac = this.sitProgress;
        this.state = 'SITTING_DOWN';
        this.elapsed = sitFrac * 2.5;
        return { started: true, nextState: this.state, reverseTimeFrac: sitFrac };
      }
    }
  }

  public requestStand(
    modelPos: THREE.Vector3,
    anchors: EnvironmentInteractionAnchors
  ): { started: boolean; nextState: ChairPostureState; reverseTimeFrac?: number } {
    this.desiredTarget = 'standing';
    const [sx, , sz] = anchors.standPosition;

    switch (this.state) {
      case 'STANDING':
      case 'PREPARING_TO_STAND':
      case 'STANDING_UP':
      case 'LEAVING_CHAIR':
        return { started: false, nextState: this.state };

      case 'SEATED_IDLE':
      case 'SEATED_SPEAKING': {
        this.state = 'PREPARING_TO_STAND';
        this.elapsed = 0;
        this.sitProgress = 1;
        return { started: true, nextState: this.state };
      }

      case 'SITTING_DOWN': {
        // Reversal mid-sit-down -> blend smoothly back upward via STANDING_UP from current crouch fraction
        const standFrac = 1 - this.sitProgress;
        this.state = 'STANDING_UP';
        this.elapsed = 0.70 + standFrac * 1.8;
        return { started: true, nextState: this.state, reverseTimeFrac: standFrac };
      }

      case 'APPROACHING_CHAIR':
      case 'ALIGNING_WITH_CHAIR': {
        // Cancel approach smoothly -> return to standing anchor without sitting
        this.state = 'LEAVING_CHAIR';
        this.elapsed = 0;
        this.sitProgress = 0;
        this.setWaypoints(buildChairSafePath(modelPos.x, modelPos.z, sx, sz, anchors));
        return { started: true, nextState: this.state };
      }
    }
  }

  public syncSeatedSpeaking(isSpeaking: boolean): void {
    if (this.state === 'SEATED_IDLE' && isSpeaking) {
      this.state = 'SEATED_SPEAKING';
      this.elapsed = 0;
    } else if (this.state === 'SEATED_SPEAKING' && !isSpeaking) {
      this.state = 'SEATED_IDLE';
      this.elapsed = 0;
    }
  }
}
