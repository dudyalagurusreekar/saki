import * as THREE from 'three';
import { VisemeTrajectory, VisemeTrajectorySample } from './types';

export class AvatarVisemeController {
  private targetMesh: THREE.Mesh | null = null;
  private visemeIndices: Map<string, number> = new Map();
  private activeTrajectory: VisemeTrajectory | null = null;
  private playbackStartTime: number | null = null;
  private useAudioElementClock: boolean = true;
  private lastObservedElapsed: number = 0;
  private currentWeights: Map<string, number> = new Map();

  // Canonical viseme morph targets verified on Saki's GEO-body_female_realistic mesh
  private readonly CANONICAL_VISEMES = [
    'AA', 'EE', 'IH', 'OH', 'OU', 'FV', 'MBP', 'Rest', 'MouthOpen'
  ];

  // Rich phoneme/viseme blend recipes mapping all 11 backend visemes + ARPAbet tokens
  // onto the verified morph targets with distinct lip apertures, rounding, spreads, and closures.
  private readonly VISEME_BLENDS: Record<string, Array<[string, number]>> = {
    'viseme_aa': [['AA', 1.0]], 'aa': [['AA', 1.0]], 'ah': [['AA', 0.9]], 'a': [['AA', 0.9]],
    'viseme_e': [['EE', 1.0]], 'viseme_ee': [['EE', 1.0]], 'ee': [['EE', 1.0]],
    'viseme_i': [['IH', 1.0]], 'viseme_ih': [['IH', 1.0]], 'ih': [['IH', 1.0]],
    'viseme_o': [['OH', 1.0]], 'viseme_oh': [['OH', 1.0]], 'oh': [['OH', 1.0]],
    'viseme_u': [['OU', 1.0]], 'viseme_ou': [['OU', 1.0]], 'ou': [['OU', 1.0]], 'oo': [['OU', 1.0]],
    'viseme_ff': [['FV', 1.0]], 'viseme_fv': [['FV', 1.0]], 'ff': [['FV', 1.0]], 'fv': [['FV', 1.0]], 'f': [['FV', 1.0]], 'v': [['FV', 1.0]],
    'viseme_pp': [['MBP', 1.0]], 'viseme_mbp': [['MBP', 1.0]], 'pp': [['MBP', 1.0]], 'mbp': [['MBP', 1.0]], 'm': [['MBP', 1.0]], 'b': [['MBP', 1.0]], 'p': [['MBP', 1.0]],
    'viseme_sil': [['Rest', 1.0]], 'viseme_rest': [['Rest', 1.0]], 'sil': [['Rest', 1.0]], 'rest': [['Rest', 1.0]],
    // Distinct articulated blends for alveolar lateral (L), labiovelar glide (WQ), and dental/sibilant/stop (TH)
    'viseme_l': [['AA', 0.42], ['IH', 0.38]], 'l': [['AA', 0.42], ['IH', 0.38]],
    'viseme_wq': [['OU', 0.85], ['OH', 0.22]], 'wq': [['OU', 0.85], ['OH', 0.22]],
    'viseme_th': [['IH', 0.45], ['EE', 0.20]], 'th': [['IH', 0.45], ['EE', 0.20]],
    'viseme_dd': [['IH', 0.42], ['EE', 0.16]],
    'viseme_ss': [['EE', 0.45], ['IH', 0.30]],
    'viseme_ch': [['OH', 0.32], ['IH', 0.35]],
    'viseme_kk': [['MouthOpen', 0.65], ['IH', 0.20]],
    'viseme_nn': [['IH', 0.25], ['MBP', 0.35]],
    'viseme_rr': [['OU', 0.55], ['OH', 0.35]],
    'viseme_mouthopen': [['MouthOpen', 1.0]], 'mouthopen': [['MouthOpen', 1.0]],
  };

  constructor(mesh: THREE.Mesh | null) {
    if (mesh) {
      this.bindMesh(mesh);
    }
  }

  public bindMesh(mesh: THREE.Mesh): void {
    this.targetMesh = mesh;
    this.visemeIndices.clear();
    if (mesh.morphTargetDictionary) {
      for (const v of this.CANONICAL_VISEMES) {
        if (mesh.morphTargetDictionary[v] !== undefined) {
          this.visemeIndices.set(v, mesh.morphTargetDictionary[v]);
          this.currentWeights.set(v, 0);
        }
      }
      this.sculptLipFocusedMorphs(mesh);
    }
  }

  /**
   * Resculpts in-memory facial morph target deltas ONLY as a fallback if an unmodified legacy GLB
   * (where AA moves 0 upper-lip vertices) is loaded. Candidate GLB already has sculpted lip morphs.
   */
  private sculptLipFocusedMorphs(mesh: THREE.Mesh): void {
    const geom = mesh.geometry;
    if (!geom || geom.userData?.__sakiLipSculpted) return;
    const posAttr = geom.attributes?.position as THREE.BufferAttribute | undefined;
    const morphPositions = geom.morphAttributes?.position as THREE.BufferAttribute[] | undefined;
    const dict = mesh.morphTargetDictionary;
    if (!posAttr || !morphPositions || !dict) return;

    const seamY = 1.4746;
    const vCount = posAttr.count;
    const aaIdx = dict['AA'];
    if (aaIdx !== undefined && morphPositions[aaIdx]) {
      const aaAttr = morphPositions[aaIdx];
      let upperMax = 0;
      for (let i = 0; i < vCount; i++) {
        const vy = posAttr.getY(i);
        const vz = posAttr.getZ(i);
        if (vy > seamY + 0.0005 && vy <= 1.490 && vz > 0.135 && Math.abs(posAttr.getX(i)) < 0.030) {
          upperMax = Math.max(upperMax, Math.abs(aaAttr.getY(i)));
        }
      }
      if (upperMax > 0.0015) {
        geom.userData.__sakiLipSculpted = true;
        return;
      }
    }

    const smoothCos = (t: number) => 0.5 * (1 + Math.cos(Math.PI * Math.min(1, Math.max(0, t))));

    const applyLipProfile = (
      morphName: string,
      opts: {
        chinAtten: number;
        lowerDrop: number;
        upperLift: number;
        puckerZ?: number;
        cornerWidenX?: number;
        sealSeam?: number;
      }
    ) => {
      const idx = dict[morphName];
      if (idx === undefined || !morphPositions[idx]) return;
      const attr = morphPositions[idx];
      for (let i = 0; i < vCount; i++) {
        const vx = posAttr.getX(i);
        const vy = posAttr.getY(i);
        const vz = posAttr.getZ(i);

        if (vz < 0.095 || Math.abs(vx) > 0.038 || vy < 1.416 || vy > 1.458) continue;

        let dx = attr.getX(i);
        let dy = attr.getY(i);
        let dz = attr.getZ(i);

        const latT = Math.abs(vx) / 0.032;
        const lipFalloffX = latT < 1.0 ? smoothCos(latT) : 0;

        // 1. Suppress excessive chin drop (y < 1.433) so chin stays steady
        if (vy < 1.433) {
          const chinT = Math.min(1, Math.max(0, (vy - 1.418) / 0.015));
          const scale = opts.chinAtten + (0.35 - opts.chinAtten) * chinT;
          dy *= scale;
          dz *= scale;
        } else if (vy <= seamY + 0.0008 && vz > 0.118) {
          // 2. Lower lip region (1.433..1.4438)
          const lowerWeight = smoothCos(Math.abs(vy - 1.440) / 0.008) * lipFalloffX;
          if (opts.sealSeam) {
            dy = opts.sealSeam * lowerWeight;
          } else {
            dy = -opts.lowerDrop * lowerWeight;
            if (opts.puckerZ) dz += opts.puckerZ * 0.7 * lowerWeight;
          }
        } else if (vy > seamY + 0.0008 && vy <= 1.454 && vz > 0.122) {
          // 3. Upper lip region (1.4438..1.454)
          const upperWeight = smoothCos((vy - 1.4445) / 0.0095) * lipFalloffX;
          if (opts.sealSeam) {
            dy = -opts.sealSeam * upperWeight;
          } else {
            dy = Math.max(dy, opts.upperLift * upperWeight);
            if (opts.puckerZ) dz += opts.puckerZ * upperWeight;
          }
        }

        if (opts.cornerWidenX && vy >= 1.435 && vy <= 1.451 && vz > 0.120 && Math.abs(vx) > 0.010) {
          const cornerWeight = smoothCos(Math.abs(vy - seamY) / 0.008) * Math.min(1, (Math.abs(vx) - 0.010) / 0.018);
          dx += Math.sign(vx) * opts.cornerWidenX * cornerWeight;
        }

        attr.setXYZ(i, dx, dy, dz);
      }
      attr.needsUpdate = true;
    };

    applyLipProfile('AA', { chinAtten: 0.10, lowerDrop: 0.0072, upperLift: 0.0040 });
    applyLipProfile('MouthOpen', { chinAtten: 0.10, lowerDrop: 0.0068, upperLift: 0.0038 });
    applyLipProfile('OH', { chinAtten: 0.08, lowerDrop: 0.0048, upperLift: 0.0026, puckerZ: 0.0045 });
    applyLipProfile('OU', { chinAtten: 0.06, lowerDrop: 0.0036, upperLift: 0.0020, puckerZ: 0.0055 });
    applyLipProfile('EE', { chinAtten: 0.05, lowerDrop: 0.0030, upperLift: 0.0026, cornerWidenX: 0.0032 });
    applyLipProfile('IH', { chinAtten: 0.06, lowerDrop: 0.0034, upperLift: 0.0024, cornerWidenX: 0.0020 });
    applyLipProfile('FV', { chinAtten: 0.05, lowerDrop: 0.0020, upperLift: 0.0022, puckerZ: -0.0020 });
    applyLipProfile('MBP', { chinAtten: 0.04, lowerDrop: 0.0, upperLift: 0.0, sealSeam: 0.0016 });
  }

  public loadTrajectory(trajectory: VisemeTrajectory): void {
    this.activeTrajectory = trajectory;
    this.lastObservedElapsed = 0;
  }

  public startPlayback(audioStartTimeSeconds: number = 0, useAudioElementClock: boolean = true): void {
    this.useAudioElementClock = useAudioElementClock;
    this.playbackStartTime = useAudioElementClock ? 0 : audioStartTimeSeconds;
    this.lastObservedElapsed = 0;
  }

  public stopPlayback(): void {
    this.playbackStartTime = null;
    this.activeTrajectory = null;
    this.lastObservedElapsed = 0;
  }

  public getCurrentWeights(): Record<string, number> {
    const out: Record<string, number> = {};
    for (const [k, v] of this.currentWeights.entries()) {
      out[k] = Number(v.toFixed(4));
    }
    return out;
  }

  public getActiveTrajectoryId(): string | null {
    return this.activeTrajectory?.chunk_id ?? null;
  }

  public neutralize(): void {
    this.stopPlayback();
    for (const v of this.CANONICAL_VISEMES) {
      this.currentWeights.set(v, 0);
      const idx = this.visemeIndices.get(v);
      if (idx !== undefined && this.targetMesh?.morphTargetInfluences) {
        this.targetMesh.morphTargetInfluences[idx] = 0;
      }
    }
  }

  private extractWeightRecord(sample: VisemeTrajectorySample): Record<string, number> {
    if (sample && typeof sample === 'object' && 'w' in sample && sample.w && typeof sample.w === 'object') {
      return sample.w as Record<string, number>;
    }
    return sample as Record<string, number>;
  }

  private getSampleTimestamp(sample: VisemeTrajectorySample, idx: number, sampleRate: number): number {
    if (sample && typeof sample === 'object' && 't' in sample && typeof sample.t === 'number') {
      return sample.t;
    }
    return idx / sampleRate;
  }

  public update(currentAudioTimeSeconds: number, deltaSeconds: number, audioEnergy = 0, isAudioPlaying = true): void {
    if (!this.targetMesh || !this.targetMesh.morphTargetInfluences) return;
    const dt = Math.min(0.1, Math.max(0.001, deltaSeconds));

    const targets: Record<string, number> = {};
    for (const v of this.CANONICAL_VISEMES) {
      targets[v] = 0;
    }

    if (this.activeTrajectory && this.playbackStartTime !== null && this.activeTrajectory.samples.length > 0) {
      const sampleRate = this.activeTrajectory.fps || 60.0;
      const samples = this.activeTrajectory.samples;
      const totalDur =
        this.activeTrajectory.duration_seconds ||
        this.activeTrajectory.total_duration ||
        samples.length / sampleRate;

      let elapsed: number;
      if (this.useAudioElementClock) {
        if (!isAudioPlaying && this.lastObservedElapsed > 0.05) {
          // Audio finished before React cleared activeTrajectory: prevent 1-frame snap back to t=0
          this.activeTrajectory = null;
          elapsed = totalDur + 1.0;
        } else {
          elapsed = Math.max(0, currentAudioTimeSeconds);
          this.lastObservedElapsed = Math.max(this.lastObservedElapsed, elapsed);
        }
      } else {
        elapsed = Math.max(0, currentAudioTimeSeconds - this.playbackStartTime);
      }

      if (this.activeTrajectory && elapsed <= totalDur + 0.06) {
        let i0 = Math.min(samples.length - 1, Math.max(0, Math.floor(elapsed * sampleRate)));
        let i1 = Math.min(samples.length - 1, i0 + 1);
        // Support sparse/variable timestamps when sample.t deviates from index * (1/fps)
        if (samples[0] && typeof samples[0] === 'object' && 't' in samples[0] && typeof samples[0].t === 'number') {
          let lo = 0;
          let hi = samples.length - 1;
          while (lo < hi - 1) {
            const mid = (lo + hi) >> 1;
            const mt = this.getSampleTimestamp(samples[mid], mid, sampleRate);
            if (mt <= elapsed) lo = mid;
            else hi = mid;
          }
          i0 = lo;
          i1 = Math.min(samples.length - 1, lo + 1);
        }
        const t0 = this.getSampleTimestamp(samples[i0], i0, sampleRate);
        const t1 = this.getSampleTimestamp(samples[i1], i1, sampleRate);
        const span = t1 - t0;
        const alpha = i1 > i0 && span > 1e-5 ? Math.max(0, Math.min(1, (elapsed - t0) / span)) : 0;

        const w0 = this.extractWeightRecord(samples[i0]);
        const w1 = this.extractWeightRecord(samples[i1]);
        const keys = new Set([...Object.keys(w0), ...Object.keys(w1)]);

        for (const key of keys) {
          const val0 = typeof w0[key] === 'number' ? w0[key] : 0;
          const val1 = typeof w1[key] === 'number' ? w1[key] : 0;
          const interp = val0 + (val1 - val0) * alpha;
          if (interp <= 0.005) continue;

          const blend = this.VISEME_BLENDS[key.toLowerCase()];
          if (blend) {
            for (const [morphName, scale] of blend) {
              if (targets[morphName] !== undefined) {
                targets[morphName] = Math.min(0.92, Math.max(targets[morphName], interp * scale));
              }
            }
          } else if (targets[key] !== undefined) {
            targets[key] = Math.min(0.92, Math.max(targets[key], interp));
          }
        }
        // Avoid double-driving AA + MouthOpen simultaneously unless MouthOpen wasn't accompanied by AA
        if ((targets['AA'] || 0) > 0.05) {
          targets['MouthOpen'] = 0;
        }
      } else if (elapsed > totalDur + 0.12) {
        this.activeTrajectory = null;
      }
    } else if (audioEnergy > 0.015) {
      const norm = Math.min(0.85, audioEnergy * 2.8);
      targets['AA'] = norm * 0.56;
      targets['OH'] = norm * 0.24;
      targets['EE'] = norm * 0.18;
    }

    const lerpRate = 1 - Math.exp(-dt * 28.0);
    for (const v of this.CANONICAL_VISEMES) {
      const idx = this.visemeIndices.get(v);
      if (idx !== undefined) {
        const cur = this.currentWeights.get(v) || 0;
        const target = targets[v] || 0;
        let updated = cur + (target - cur) * lerpRate;
        if (target === 0 && Math.abs(updated) < 0.002) {
          updated = 0;
        }
        this.currentWeights.set(v, updated);
        this.targetMesh.morphTargetInfluences[idx] = updated;
      }
    }
  }
}
