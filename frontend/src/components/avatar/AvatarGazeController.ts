import * as THREE from 'three';
import { AvatarState, GazeTarget } from './types';

/**
 * Coordinates natural eye tracking (DEF_eye_L, DEF_eye_R) and subtle additive
 * head orientation (DEF_head) on top of the active skeletal animation clip.
 * Restores pre-gaze pose cleanly before mixer updates so quaternions never accumulate.
 */
export class AvatarGazeController {
  private eyeL: THREE.Bone | null = null;
  private eyeR: THREE.Bone | null = null;
  private headBone: THREE.Bone | null = null;

  private baseEyeLQuat = new THREE.Quaternion();
  private baseEyeRQuat = new THREE.Quaternion();
  private prevHeadDelta = new THREE.Quaternion();
  private hasAppliedHeadDelta = false;

  private targetYaw: number = 0;   // radians (+ left/away, - right)
  private targetPitch: number = 0; // radians (+ up, - down)
  private currentEyeYaw: number = 0;
  private currentEyePitch: number = 0;
  private currentHeadYaw: number = 0;
  private currentHeadPitch: number = 0;

  private gazeMode: GazeTarget | string = 'user';
  private saccadeTimer: number = 0;
  private nextSaccadeAt: number = 2.6;
  private saccadeYaw: number = 0;
  private saccadePitch: number = 0;

  private readonly MAX_EYE_YAW = THREE.MathUtils.degToRad(6.0);
  private readonly MAX_EYE_PITCH = THREE.MathUtils.degToRad(4.0);
  private readonly MAX_HEAD_YAW = THREE.MathUtils.degToRad(5.0);
  private readonly MAX_HEAD_PITCH = THREE.MathUtils.degToRad(3.5);

  private readonly tmpQuatA = new THREE.Quaternion();
  private readonly tmpQuatB = new THREE.Quaternion();
  private readonly invQuat = new THREE.Quaternion();
  private readonly axisY = new THREE.Vector3(0, 1, 0);
  private readonly axisX = new THREE.Vector3(1, 0, 0);

  constructor(root: THREE.Object3D) {
    root.traverse((obj) => {
      if ((obj as THREE.Bone).isBone) {
        if (obj.name === 'DEF_eye_L') {
          this.eyeL = obj as THREE.Bone;
          this.baseEyeLQuat.copy(this.eyeL.quaternion);
        } else if (obj.name === 'DEF_eye_R') {
          this.eyeR = obj as THREE.Bone;
          this.baseEyeRQuat.copy(this.eyeR.quaternion);
        } else if (obj.name === 'DEF_head') {
          this.headBone = obj as THREE.Bone;
        }
      }
    });
  }

  public setGazeTarget(target: GazeTarget | string | undefined, state?: AvatarState): void {
    const resolved = target || (state === 'THINKING' ? 'thinking_away' : 'user');
    this.gazeMode = resolved;

    switch (resolved) {
      case 'thinking_away':
        this.targetYaw = THREE.MathUtils.degToRad(6.5);
        this.targetPitch = THREE.MathUtils.degToRad(3.5);
        break;
      case 'downward_reflective':
        this.targetYaw = THREE.MathUtils.degToRad(-1.5);
        this.targetPitch = THREE.MathUtils.degToRad(-3.8);
        break;
      case 'glance_left':
        this.targetYaw = THREE.MathUtils.degToRad(7.0);
        this.targetPitch = THREE.MathUtils.degToRad(0.8);
        break;
      case 'glance_right':
        this.targetYaw = THREE.MathUtils.degToRad(-7.0);
        this.targetPitch = THREE.MathUtils.degToRad(0.8);
        break;
      case 'user':
      default:
        this.targetYaw = 0;
        this.targetPitch = 0;
        break;
    }
  }

  public getGazeMode(): string {
    return String(this.gazeMode);
  }

  public hasEyeBones(): boolean {
    return Boolean(this.eyeL && this.eyeR);
  }

  /**
   * Call BEFORE AnimationMixer.update() so bone quaternions start clean without
   * accumulating offsets across frames.
   */
  public restoreBeforeMixer(): void {
    if (this.eyeL) {
      this.eyeL.quaternion.copy(this.baseEyeLQuat);
    }
    if (this.eyeR) {
      this.eyeR.quaternion.copy(this.baseEyeRQuat);
    }
    if (this.headBone && this.hasAppliedHeadDelta) {
      this.invQuat.copy(this.prevHeadDelta).invert();
      this.headBone.quaternion.multiply(this.invQuat);
      this.hasAppliedHeadDelta = false;
    }
  }

  /**
   * Call immediately AFTER AnimationMixer.update(delta) so eye & head offsets
   * apply once idempotently per frame.
   */
  public update(deltaSeconds: number, state: AvatarState = 'IDLE'): void {
    const dt = Math.min(0.1, Math.max(0.001, deltaSeconds));

    this.saccadeTimer += dt;
    if (this.saccadeTimer >= this.nextSaccadeAt) {
      this.saccadeTimer = 0;
      this.nextSaccadeAt = state === 'THINKING' ? 1.6 + Math.random() * 1.6 : 2.4 + Math.random() * 2.8;
      if (this.gazeMode === 'user') {
        this.saccadeYaw = THREE.MathUtils.degToRad((Math.random() - 0.5) * 2.2);
        this.saccadePitch = THREE.MathUtils.degToRad((Math.random() - 0.5) * 1.4);
      } else {
        this.saccadeYaw = 0;
        this.saccadePitch = 0;
      }
    }

    const desiredEyeYaw = THREE.MathUtils.clamp(
      this.targetYaw + this.saccadeYaw,
      -this.MAX_EYE_YAW,
      this.MAX_EYE_YAW
    );
    const desiredEyePitch = THREE.MathUtils.clamp(
      this.targetPitch + this.saccadePitch,
      -this.MAX_EYE_PITCH,
      this.MAX_EYE_PITCH
    );

    const desiredHeadYaw = THREE.MathUtils.clamp(
      this.targetYaw * 0.45,
      -this.MAX_HEAD_YAW,
      this.MAX_HEAD_YAW
    );
    const desiredHeadPitch = THREE.MathUtils.clamp(
      this.targetPitch * 0.45 + (state === 'LISTENING' ? THREE.MathUtils.degToRad(-1.2) : 0),
      -this.MAX_HEAD_PITCH,
      this.MAX_HEAD_PITCH
    );

    const eyeFactor = 1 - Math.exp(-dt * 9.0);
    const headFactor = 1 - Math.exp(-dt * 4.5);

    this.currentEyeYaw += (desiredEyeYaw - this.currentEyeYaw) * eyeFactor;
    this.currentEyePitch += (desiredEyePitch - this.currentEyePitch) * eyeFactor;
    this.currentHeadYaw += (desiredHeadYaw - this.currentHeadYaw) * headFactor;
    this.currentHeadPitch += (desiredHeadPitch - this.currentHeadPitch) * headFactor;

    if (this.headBone) {
      this.tmpQuatA.setFromAxisAngle(this.axisY, this.currentHeadYaw);
      this.tmpQuatB.setFromAxisAngle(this.axisX, -this.currentHeadPitch);
      this.prevHeadDelta.copy(this.tmpQuatA).multiply(this.tmpQuatB);
      this.headBone.quaternion.multiply(this.prevHeadDelta);
      this.hasAppliedHeadDelta = true;
    }

    const eyeRemYaw = THREE.MathUtils.clamp(
      this.currentEyeYaw - this.currentHeadYaw * 0.55,
      -this.MAX_EYE_YAW,
      this.MAX_EYE_YAW
    );
    const eyeRemPitch = THREE.MathUtils.clamp(
      this.currentEyePitch - this.currentHeadPitch * 0.55,
      -this.MAX_EYE_PITCH,
      this.MAX_EYE_PITCH
    );
    this.tmpQuatA.setFromAxisAngle(this.axisY, eyeRemYaw);
    this.tmpQuatB.setFromAxisAngle(this.axisX, -eyeRemPitch);

    if (this.eyeL) {
      this.eyeL.quaternion.copy(this.baseEyeLQuat).multiply(this.tmpQuatA).multiply(this.tmpQuatB);
    }
    if (this.eyeR) {
      this.eyeR.quaternion.copy(this.baseEyeRQuat).multiply(this.tmpQuatA).multiply(this.tmpQuatB);
    }
  }
}
