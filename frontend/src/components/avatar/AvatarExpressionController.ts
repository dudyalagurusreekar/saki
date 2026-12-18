import * as THREE from 'three';
import { AvatarState } from './types';

export class AvatarExpressionController {
  private targetMesh: THREE.Mesh | null = null;
  private morphMap: Map<string, number> = new Map();
  private currentWeights: Map<string, number> = new Map();
  private targetWeights: Map<string, number> = new Map();
  private activeExpressionName: string = 'friendly_smile';

  // Visemes belong strictly to AvatarVisemeController so expressions never stomp speech
  private readonly EXPRESSION_KEYS = [
    'Smile', 'Happy', 'Laughing', 'Thinking', 'Surprise', 'Sad', 'Frown',
    'BrowUp', 'BrowDown', 'Blink_L', 'Blink_R', 'Wink_L', 'Wink_R',
  ];

  // Natural blink state (occasional double blink + randomized natural cadence)
  private blinkTimer: number = 0;
  private nextBlinkInterval: number = 3.2;
  private isBlinking: boolean = false;
  private blinkProgress: number = 0;
  private doubleBlinkPending: boolean = false;
  private readonly BLINK_DURATION: number = 0.15;

  constructor(root: THREE.Object3D) {
    this.bindMorphTargets(root);
  }

  private bindMorphTargets(root: THREE.Object3D): void {
    let preferredHeadMesh: THREE.Mesh | null = null;
    root.traverse((child) => {
      if (child instanceof THREE.Mesh && child.morphTargetDictionary) {
        if (child.name.includes('GEO-body_female_realistic') || child.name.includes('body')) {
          const matName = !Array.isArray(child.material) ? child.material?.name || '' : '';
          if (matName === 'M_Saki_Head' || child.name.endsWith('_1')) {
            preferredHeadMesh = child;
          } else if (!preferredHeadMesh) {
            preferredHeadMesh = child;
          }
        }
      }
    });
    if (preferredHeadMesh) {
      this.targetMesh = preferredHeadMesh;
      for (const [name, index] of Object.entries((preferredHeadMesh as THREE.Mesh).morphTargetDictionary || {})) {
        this.morphMap.set(name, index);
        this.currentWeights.set(name, 0);
        this.targetWeights.set(name, 0);
      }
    }

    // Apply gentle almond-eyelid base shape so eyes remain open, clear, and expressive
    if (this.morphMap.has('Saki_Eyelid_Almond')) {
      this.targetWeights.set('Saki_Eyelid_Almond', 0.30);
      this.currentWeights.set('Saki_Eyelid_Almond', 0.30);
      const idx = this.morphMap.get('Saki_Eyelid_Almond');
      if (idx !== undefined && this.targetMesh?.morphTargetInfluences) {
        this.targetMesh.morphTargetInfluences[idx] = 0.30;
      }
    }
  }

  public setEmotionTargets(targets: Record<string, number>, expressionName?: string): void {
    if (expressionName) {
      this.activeExpressionName = expressionName;
    }
    for (const k of this.EXPRESSION_KEYS) {
      this.targetWeights.set(k, 0);
    }
    for (const [name, val] of Object.entries(targets)) {
      if (this.morphMap.has(name) && name !== 'Blink') {
        // Gentle cap <= 0.65 for clean facial deformation without harsh creases
        const clamped = Math.max(0, Math.min(0.65, Number(val) || 0));
        this.targetWeights.set(name, clamped);
      }
    }
  }

  public applyStateEmotion(state: AvatarState): void {
    for (const key of this.EXPRESSION_KEYS) {
      this.targetWeights.set(key, 0);
    }

    switch (state) {
      case 'IDLE':
        this.activeExpressionName = 'friendly_smile';
        this.targetWeights.set('Smile', 0.16);
        break;
      case 'LISTENING':
        this.activeExpressionName = 'attentive_listening';
        this.targetWeights.set('BrowUp', 0.16);
        this.targetWeights.set('Smile', 0.20);
        break;
      case 'THINKING':
      case 'PREPARING':
        this.activeExpressionName = 'thinking_brow';
        this.targetWeights.set('Thinking', 0.34);
        this.targetWeights.set('BrowDown', 0.20);
        break;
      case 'SPEAKING':
        this.activeExpressionName = 'friendly_smile';
        this.targetWeights.set('Smile', 0.28);
        this.targetWeights.set('Happy', 0.10);
        this.targetWeights.set('BrowUp', 0.06);
        break;
      case 'INTERRUPTED':
        this.activeExpressionName = 'surprised';
        this.targetWeights.set('Surprise', 0.24);
        this.targetWeights.set('BrowUp', 0.24);
        break;
      case 'GREETING':
        this.activeExpressionName = 'warm_smile';
        this.targetWeights.set('Smile', 0.40);
        this.targetWeights.set('Happy', 0.20);
        this.targetWeights.set('BrowUp', 0.08);
        break;
      case 'REACTING':
      case 'CELEBRATING':
        this.activeExpressionName = 'celebrating';
        this.targetWeights.set('Happy', 0.38);
        this.targetWeights.set('Smile', 0.42);
        this.targetWeights.set('Laughing', 0.18);
        this.targetWeights.set('BrowUp', 0.12);
        break;
    }
  }

  public getExpressionName(): string {
    return this.activeExpressionName;
  }

  public update(deltaSeconds: number, isSpeakingActive: boolean = false): void {
    if (!this.targetMesh || !this.targetMesh.morphTargetInfluences) return;
    const dt = Math.min(0.1, Math.max(0.001, deltaSeconds));

    // 1. Natural Blink Animation
    this.blinkTimer += dt;
    if (!this.isBlinking && this.blinkTimer >= this.nextBlinkInterval) {
      this.isBlinking = true;
      this.blinkProgress = 0;
      this.blinkTimer = 0;
      if (!this.doubleBlinkPending && Math.random() < 0.16) {
        this.doubleBlinkPending = true;
        this.nextBlinkInterval = 0.24;
      } else {
        this.doubleBlinkPending = false;
        this.nextBlinkInterval = 2.6 + Math.random() * 3.2;
      }
    }

    let blinkWeight = 0;
    if (this.isBlinking) {
      this.blinkProgress += dt / this.BLINK_DURATION;
      if (this.blinkProgress >= 1.0) {
        this.isBlinking = false;
        blinkWeight = 0;
      } else {
        blinkWeight = Math.sin(this.blinkProgress * Math.PI);
      }
    }

    const blinkIdx = this.morphMap.get('Blink');
    if (blinkIdx !== undefined) {
      this.targetMesh.morphTargetInfluences[blinkIdx] = blinkWeight;
    }

    // 2. Smooth frame-rate independent exponential smoothing
    // Keep upper-face expressions & outer corner smile blended while yielding central mouth aperture during speech
    const lerpFactor = 1 - Math.exp(-dt * 8.5);
    for (const [name, rawTarget] of this.targetWeights.entries()) {
      if (name === 'Blink') continue;
      const idx = this.morphMap.get(name);
      if (idx !== undefined) {
        let targetVal = rawTarget;
        if (isSpeakingActive && (name === 'Laughing' || name === 'Surprise' || name === 'Frown' || name === 'Sad')) {
          targetVal *= 0.35;
        }
        const cur = this.currentWeights.get(name) || 0;
        const updated = cur + (targetVal - cur) * lerpFactor;
        this.currentWeights.set(name, updated);
        this.targetMesh.morphTargetInfluences[idx] = updated;
      }
    }
  }

  public getMorphIndex(name: string): number | undefined {
    return this.morphMap.get(name);
  }

  public getAvailableMorphs(): string[] {
    return Array.from(this.morphMap.keys());
  }

  public getMesh(): THREE.Mesh | null {
    return this.targetMesh;
  }
}
