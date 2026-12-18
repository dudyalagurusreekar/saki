import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import {
  EnvironmentInteractionAnchors,
  LightingMoodPreset,
  RoomEnvironmentPreset,
} from './types';

interface RoomStyleConfig {
  isClassic: boolean;
  floorMode: 'wood' | 'stone' | 'slate';
  floorColor: string;
  wallColor: number;
  dadoColor: number;
  trimColor: number;
  rugPrimary: string;
  rugAccent: string;
  furnitureColor: number;
  chairModel: 'ArmChair_01' | 'WoodenChair_01';
  consoleModel: 'ClassicConsole_01' | null;
  includeShelves: boolean;
  skyMode: 'dusk' | 'daylight' | 'night' | 'garden';
}

const ROOM_STYLE_MAP: Record<RoomEnvironmentPreset, RoomStyleConfig> = {
  classic_parlor: {
    isClassic: true,
    floorMode: 'wood',
    floorColor: '#4c3220',
    wallColor: 0xd8cfc2,
    dadoColor: 0x3b2416,
    trimColor: 0xe6dccd,
    rugPrimary: '#6d1f26',
    rugAccent: '#c7a052',
    furnitureColor: 0x3f2618,
    chairModel: 'ArmChair_01',
    consoleModel: 'ClassicConsole_01',
    includeShelves: false,
    skyMode: 'dusk',
  },
  classic_library: {
    isClassic: true,
    floorMode: 'wood',
    floorColor: '#362215',
    wallColor: 0x26352e,
    dadoColor: 0x2b190f,
    trimColor: 0x8f7146,
    rugPrimary: '#1d362d',
    rugAccent: '#c8a45c',
    furnitureColor: 0x2a180e,
    chairModel: 'ArmChair_01',
    consoleModel: null,
    includeShelves: true,
    skyMode: 'dusk',
  },
  classic_veranda: {
    isClassic: true,
    floorMode: 'stone',
    floorColor: '#b99c7b',
    wallColor: 0xede5d7,
    dadoColor: 0xcabca6,
    trimColor: 0xf7f2e8,
    rugPrimary: '#7c5d3b',
    rugAccent: '#d9c5a0',
    furnitureColor: 0x5c3e26,
    chairModel: 'ArmChair_01',
    consoleModel: 'ClassicConsole_01',
    includeShelves: false,
    skyMode: 'garden',
  },
  lounge: {
    isClassic: false,
    floorMode: 'wood',
    floorColor: '#543d2b',
    wallColor: 0x242226,
    dadoColor: 0x1b191e,
    trimColor: 0x825434,
    rugPrimary: '#2b3242',
    rugAccent: '#94a3b8',
    furnitureColor: 0x3d271d,
    chairModel: 'ArmChair_01',
    consoleModel: null,
    includeShelves: false,
    skyMode: 'dusk',
  },
  study: {
    isClassic: false,
    floorMode: 'wood',
    floorColor: '#3a2618',
    wallColor: 0x1f1d24,
    dadoColor: 0x16141a,
    trimColor: 0x5c3318,
    rugPrimary: '#4a1f24',
    rugAccent: '#b48a46',
    furnitureColor: 0x2c170d,
    chairModel: 'WoodenChair_01',
    consoleModel: null,
    includeShelves: true,
    skyMode: 'dusk',
  },
  studio: {
    isClassic: false,
    floorMode: 'slate',
    floorColor: '#b7afa4',
    wallColor: 0xe2e8f0,
    dadoColor: 0xcbd5e1,
    trimColor: 0xa38560,
    rugPrimary: '#475569',
    rugAccent: '#cbd5e1',
    furnitureColor: 0x475569,
    chairModel: 'ArmChair_01',
    consoleModel: null,
    includeShelves: false,
    skyMode: 'daylight',
  },
  cyber_night: {
    isClassic: false,
    floorMode: 'slate',
    floorColor: '#161324',
    wallColor: 0x0f0e17,
    dadoColor: 0x171429,
    trimColor: 0x38bdf8,
    rugPrimary: '#1e1b4b',
    rugAccent: '#22d3ee',
    furnitureColor: 0x1c1730,
    chairModel: 'ArmChair_01',
    consoleModel: null,
    includeShelves: false,
    skyMode: 'night',
  },
};

const SAKI_RIG_CALF_BACK_Z = 0.0585; // Measured in Blender from LEGGINGS_Saki behind knee (SAKI_sit_idle)
const SAKI_CALF_CLEARANCE_M = 0.028; // Minimum air gap between rear calves and chair front edge

interface ChairSpec {
  chairScale: [number, number, number];
  rawSeatCrownY: number;
  rawSeatFrontZ: number;
  rawBackrestInnerZ: number;
  rawSeatHalfWidthX: number;
  hasArmrests: boolean;
  rawArmrestInnerX: number;
  rawArmrestTopY: number;
  avoidanceRadius: number;
  approachOffsetZ: number;
  notes: string;
}

const CHAIR_SPEC_MAP: Record<'ArmChair_01' | 'WoodenChair_01', ChairSpec> = {
  ArmChair_01: {
    // Unscaled depth is 0.766m (seat 0.618m vs Saki femur 0.278m). Scaling Z=0.74 gives ergonomic 0.473m usable seat
    // while Y=0.99 places cushion crown at 0.495m to match Saki's 0.500m seated thigh/buttock underside at Y=0 floor contact.
    chairScale: [0.98, 0.99, 0.74],
    rawSeatCrownY: 0.5,
    rawSeatFrontZ: 0.371,
    rawBackrestInnerZ: -0.267,
    rawSeatHalfWidthX: 0.26,
    hasArmrests: true,
    rawArmrestInnerX: 0.26,
    rawArmrestTopY: 0.68,
    avoidanceRadius: 0.52,
    approachOffsetZ: 0.46,
    notes: 'ArmChair_01 calibrated to 0.495m seat height and 0.473m usable depth; calves clear +0.275m lip by 2.8cm with feet grounded at y=0.',
  },
  WoodenChair_01: {
    chairScale: [1.08, 1.09, 1.04],
    rawSeatCrownY: 0.451,
    rawSeatFrontZ: 0.237,
    rawBackrestInnerZ: -0.179,
    rawSeatHalfWidthX: 0.248,
    hasArmrests: false,
    rawArmrestInnerX: 0,
    rawArmrestTopY: 0,
    avoidanceRadius: 0.38,
    approachOffsetZ: 0.42,
    notes: 'WoodenChair_01 calibrated to 0.492m seat height and 0.432m seat depth; calves clear +0.246m edge cleanly with feet grounded at y=0.',
  },
};

function computeAnchors(preset: RoomEnvironmentPreset): EnvironmentInteractionAnchors {
  const cfg = ROOM_STYLE_MAP[preset] || ROOM_STYLE_MAP.classic_parlor;
  const spec = CHAIR_SPEC_MAP[cfg.chairModel];
  const [sx, sy, sz] = spec.chairScale;
  const seatHeightY = Number((spec.rawSeatCrownY * sy).toFixed(4));
  const seatFrontEdgeZLocal = Number((spec.rawSeatFrontZ * sz).toFixed(4));
  const backrestInnerZLocal = Number((spec.rawBackrestInnerZ * sz).toFixed(4));
  const sitRootOffsetZ = Number((seatFrontEdgeZLocal - SAKI_RIG_CALF_BACK_Z + SAKI_CALF_CLEARANCE_M).toFixed(4));

  const isVeranda = preset === 'classic_veranda';
  const chairX = isVeranda ? 0.78 : 0.84;
  const chairZ = -0.34;
  const chairYaw = -0.44;
  const approachPosX = Number((chairX + spec.approachOffsetZ * Math.sin(chairYaw)).toFixed(4));
  const approachPosZ = Number((chairZ + spec.approachOffsetZ * Math.cos(chairYaw)).toFixed(4));
  const sitPosX = Number((chairX + sitRootOffsetZ * Math.sin(chairYaw)).toFixed(4));
  const sitPosZ = Number((chairZ + sitRootOffsetZ * Math.cos(chairYaw)).toFixed(4));

  return {
    standPosition: [0, 0, 0],
    standYaw: 0,
    chairPosition: [chairX, 0, chairZ],
    chairYaw,
    seatApproachPosition: [approachPosX, 0, approachPosZ],
    seatSitPosition: [sitPosX, 0, sitPosZ],
    seatSitYaw: chairYaw,
    camSitPos: [0.30, 1.02, 2.86],
    camSitTarget: [sitPosX * 0.65, 0.72, sitPosZ * 0.65],
    calibration: {
      chairModel: cfg.chairModel,
      chairScale: spec.chairScale,
      seatSurfaceCenterLocal: [0, seatHeightY, Number(((seatFrontEdgeZLocal + backrestInnerZLocal) * 0.5).toFixed(4))],
      seatHeightY,
      seatDepthZ: Number((seatFrontEdgeZLocal - backrestInnerZLocal).toFixed(4)),
      seatWidthX: Number((spec.rawSeatHalfWidthX * 2 * sx).toFixed(4)),
      seatFrontEdgeZLocal,
      backrestInnerZLocal,
      hasArmrests: spec.hasArmrests,
      armrestInnerXLocal: Number((spec.rawArmrestInnerX * sx).toFixed(4)),
      armrestTopYLocal: Number((spec.rawArmrestTopY * sy).toFixed(4)),
      chairForwardLocal: [0, 0, 1],
      avoidanceRadius: spec.avoidanceRadius,
      sitRootOffsetZ,
      approachOffsetZ: spec.approachOffsetZ,
      calibrationNotes: spec.notes,
    },
  };
}

/**
 * Interactive Architectural 3D Room Environment for Saki Virtual Human.
 * Combines classic & modern architectural geometry with cached CC0 Poly Haven GLB props
 * (armchairs, wooden chairs, tables, consoles, bookcases, ceramic/brass vases)
 * and calibrated furniture interaction anchors for seated and table-reach actions.
 */
export class AvatarRoomEnvironment {
  private scene: THREE.Scene;
  private roomGroup: THREE.Group = new THREE.Group();
  private lightsGroup: THREE.Group = new THREE.Group();
  private currentPreset: RoomEnvironmentPreset = 'classic_parlor';
  private currentMood: LightingMoodPreset = 'warm_dusk';
  private currentAnchors: EnvironmentInteractionAnchors = computeAnchors('classic_parlor');

  // Shared GLTF asset cache across room rebuilds
  private gltfLoader = new GLTFLoader();
  private static assetCache: Map<string, Promise<THREE.Group | null>> = new Map();
  private buildGen: number = 0;

  // Dynamic light references
  private ambientLight!: THREE.AmbientLight;
  private keyLight!: THREE.DirectionalLight;
  private fillLight!: THREE.DirectionalLight;
  private rimLight!: THREE.DirectionalLight;
  private lampLight!: THREE.PointLight;

  constructor(scene: THREE.Scene) {
    this.scene = scene;
    this.roomGroup.name = 'SakiRoomEnvironment';
    this.lightsGroup.name = 'SakiRoomLighting';
    this.scene.add(this.roomGroup);
    this.scene.add(this.lightsGroup);

    this.setupLighting();
    this.buildRoom('classic_parlor');
  }

  public getInteractionAnchors(): EnvironmentInteractionAnchors {
    return this.currentAnchors;
  }

  public getPreset(): RoomEnvironmentPreset {
    return this.currentPreset;
  }

  public setContactShadowPosition(x: number, z: number): void {
    const shadow = this.roomGroup.getObjectByName('SakiContactShadow');
    if (shadow) {
      shadow.position.x = x;
      shadow.position.z = z + 0.02;
    }
  }

  // ============================================================================
  // 1. LIGHTING RIG
  // ============================================================================
  private setupLighting(): void {
    this.ambientLight = new THREE.AmbientLight(0xfff3e6, 0.95);
    this.lightsGroup.add(this.ambientLight);

    this.keyLight = new THREE.DirectionalLight(0xfff5ea, 2.2);
    this.keyLight.position.set(-2.6, 3.6, 2.2);
    this.keyLight.castShadow = true;
    this.keyLight.shadow.mapSize.width = 1024;
    this.keyLight.shadow.mapSize.height = 1024;
    this.keyLight.shadow.camera.near = 0.5;
    this.keyLight.shadow.camera.far = 12;
    this.keyLight.shadow.camera.left = -2.4;
    this.keyLight.shadow.camera.right = 2.4;
    this.keyLight.shadow.camera.top = 2.4;
    this.keyLight.shadow.camera.bottom = -0.3;
    this.keyLight.shadow.bias = -0.0003;
    this.keyLight.shadow.normalBias = 0.02;
    this.lightsGroup.add(this.keyLight);

    this.fillLight = new THREE.DirectionalLight(0xffeedb, 1.15);
    this.fillLight.position.set(2.4, 2.2, 2.0);
    this.lightsGroup.add(this.fillLight);

    this.rimLight = new THREE.DirectionalLight(0xdde8ff, 1.75);
    this.rimLight.position.set(0, 2.6, -2.2);
    this.lightsGroup.add(this.rimLight);

    this.lampLight = new THREE.PointLight(0xffb74d, 2.2, 5.5, 1.2);
    this.lampLight.position.set(1.85, 1.65, -1.35);
    this.lightsGroup.add(this.lampLight);
  }

  // ============================================================================
  // 2. PROCEDURAL ARCHITECTURAL TEXTURES
  // ============================================================================
  private createFloorTexture(cfg: RoomStyleConfig): THREE.CanvasTexture {
    if (typeof document === 'undefined') {
      return new THREE.CanvasTexture(new OffscreenCanvas(256, 256) as unknown as HTMLCanvasElement);
    }
    const canvas = document.createElement('canvas');
    canvas.width = 1024;
    canvas.height = 1024;
    const ctx = canvas.getContext('2d');
    if (!ctx) return new THREE.CanvasTexture(canvas);

    ctx.fillStyle = cfg.floorColor;
    ctx.fillRect(0, 0, 1024, 1024);

    if (cfg.floorMode === 'wood') {
      const plankHeight = 102.4;
      for (let i = 0; i < 10; i++) {
        const y = i * plankHeight;
        const alphaVariation = Math.sin(i * 1.7) * 0.08;
        ctx.fillStyle =
          alphaVariation > 0
            ? `rgba(255,255,255,${alphaVariation})`
            : `rgba(0,0,0,${Math.abs(alphaVariation)})`;
        ctx.fillRect(0, y, 1024, plankHeight);
        ctx.fillStyle = 'rgba(20, 12, 8, 0.45)';
        ctx.fillRect(0, y, 1024, 3);
        for (let g = 0; g < 26; g++) {
          const grainY = y + Math.random() * plankHeight;
          const grainAlpha = 0.02 + Math.random() * 0.05;
          ctx.fillStyle = Math.random() > 0.5 ? `rgba(255,255,255,${grainAlpha})` : `rgba(0,0,0,${grainAlpha})`;
          ctx.fillRect(0, grainY, 1024, 1 + Math.random() * 2);
        }
      }
    } else {
      // Classic tile grid
      const tile = 256;
      for (let gx = 0; gx < 4; gx++) {
        for (let gy = 0; gy < 4; gy++) {
          const shade = ((gx + gy) % 2 === 0) ? 'rgba(255,255,255,0.04)' : 'rgba(0,0,0,0.05)';
          ctx.fillStyle = shade;
          ctx.fillRect(gx * tile, gy * tile, tile, tile);
          ctx.strokeStyle = 'rgba(20,20,24,0.28)';
          ctx.lineWidth = 4;
          ctx.strokeRect(gx * tile, gy * tile, tile, tile);
        }
      }
    }

    const texture = new THREE.CanvasTexture(canvas);
    texture.wrapS = THREE.RepeatWrapping;
    texture.wrapT = THREE.RepeatWrapping;
    texture.repeat.set(3.5, 3.5);
    texture.colorSpace = THREE.SRGBColorSpace;
    return texture;
  }

  private createRugTexture(primaryHex: string, accentHex: string): THREE.CanvasTexture {
    if (typeof document === 'undefined') {
      return new THREE.CanvasTexture(new OffscreenCanvas(256, 256) as unknown as HTMLCanvasElement);
    }
    const canvas = document.createElement('canvas');
    canvas.width = 512;
    canvas.height = 512;
    const ctx = canvas.getContext('2d');
    if (!ctx) return new THREE.CanvasTexture(canvas);

    ctx.fillStyle = primaryHex;
    ctx.fillRect(0, 0, 512, 512);

    // Nested ornamental border
    ctx.strokeStyle = accentHex;
    ctx.lineWidth = 14;
    ctx.strokeRect(22, 22, 468, 468);
    ctx.lineWidth = 4;
    ctx.strokeRect(44, 44, 424, 424);

    // Center medallion diamond + motifs
    ctx.save();
    ctx.translate(256, 256);
    ctx.strokeStyle = accentHex;
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(0, -110);
    ctx.lineTo(135, 0);
    ctx.lineTo(0, 110);
    ctx.lineTo(-135, 0);
    ctx.closePath();
    ctx.stroke();
    ctx.fillStyle = 'rgba(255, 255, 255, 0.08)';
    ctx.fill();
    ctx.restore();

    // Fine woven texture lines
    for (let y = 0; y < 512; y += 4) {
      ctx.fillStyle = y % 8 === 0 ? 'rgba(255,255,255,0.03)' : 'rgba(0,0,0,0.04)';
      ctx.fillRect(0, y, 512, 2);
    }

    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }

  private createPaintingTexture(variant: 'landscape' | 'botanical'): THREE.CanvasTexture {
    if (typeof document === 'undefined') {
      return new THREE.CanvasTexture(new OffscreenCanvas(128, 128) as unknown as HTMLCanvasElement);
    }
    const canvas = document.createElement('canvas');
    canvas.width = 256;
    canvas.height = 320;
    const ctx = canvas.getContext('2d');
    if (!ctx) return new THREE.CanvasTexture(canvas);

    const g = ctx.createLinearGradient(0, 0, 0, 320);
    if (variant === 'landscape') {
      g.addColorStop(0, '#c79c6d');
      g.addColorStop(0.45, '#e8cfa6');
      g.addColorStop(0.7, '#51644b');
      g.addColorStop(1, '#263425');
    } else {
      g.addColorStop(0, '#eae1d0');
      g.addColorStop(1, '#d3c5ad');
    }
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 256, 320);

    if (variant === 'landscape') {
      ctx.fillStyle = '#3c4a3a';
      ctx.beginPath();
      ctx.moveTo(0, 220);
      ctx.quadraticCurveTo(95, 165, 256, 215);
      ctx.lineTo(256, 320);
      ctx.lineTo(0, 320);
      ctx.fill();
    } else {
      ctx.strokeStyle = '#3b5241';
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.moveTo(128, 270);
      ctx.quadraticCurveTo(118, 175, 134, 75);
      ctx.stroke();
      ctx.fillStyle = '#8b3e3b';
      ctx.beginPath();
      ctx.arc(134, 72, 16, 0, Math.PI * 2);
      ctx.fill();
    }

    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }

  private createSkylineTexture(skyMode: RoomStyleConfig['skyMode']): THREE.CanvasTexture {
    if (typeof document === 'undefined') {
      return new THREE.CanvasTexture(new OffscreenCanvas(256, 256) as unknown as HTMLCanvasElement);
    }
    const canvas = document.createElement('canvas');
    canvas.width = 1024;
    canvas.height = 1024;
    const ctx = canvas.getContext('2d');
    if (!ctx) return new THREE.CanvasTexture(canvas);

    const grad = ctx.createLinearGradient(0, 0, 0, 1024);
    if (skyMode === 'night') {
      grad.addColorStop(0, '#0a0a1a');
      grad.addColorStop(0.6, '#18122b');
      grad.addColorStop(1, '#391b5c');
    } else if (skyMode === 'daylight') {
      grad.addColorStop(0, '#7dd3fc');
      grad.addColorStop(0.55, '#bae6fd');
      grad.addColorStop(1, '#f0f9ff');
    } else if (skyMode === 'garden') {
      grad.addColorStop(0, '#60a5fa');
      grad.addColorStop(0.45, '#fde68a');
      grad.addColorStop(0.75, '#4d7c4f');
      grad.addColorStop(1, '#1e3a24');
    } else {
      grad.addColorStop(0, '#1e1b4b');
      grad.addColorStop(0.45, '#431407');
      grad.addColorStop(0.75, '#ea580c');
      grad.addColorStop(1, '#fed7aa');
    }
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 1024, 1024);

    if (skyMode === 'garden') {
      // Soft courtyard cypress/foliage silhouettes
      ctx.fillStyle = 'rgba(22, 48, 28, 0.72)';
      for (let x = 40; x < 980; x += 130) {
        const radius = 58 + (x % 3) * 18;
        ctx.beginPath();
        ctx.arc(x, 760, radius, 0, Math.PI * 2);
        ctx.fill();
      }
    } else {
      ctx.fillStyle = skyMode === 'daylight' ? 'rgba(148, 163, 184, 0.4)' : 'rgba(15, 23, 42, 0.85)';
      const buildingWidth = 32;
      for (let x = 0; x < 1024; x += buildingWidth + 6) {
        const h = 180 + Math.abs(Math.sin(x * 0.05)) * 320;
        ctx.fillRect(x, 1024 - h, buildingWidth, h);
        if (skyMode !== 'daylight') {
          ctx.fillStyle = Math.random() > 0.4 ? 'rgba(253, 224, 71, 0.7)' : 'rgba(147, 197, 253, 0.5)';
          for (let wy = 1024 - h + 15; wy < 1000; wy += 22) {
            if (Math.random() > 0.3) ctx.fillRect(x + 6, wy, 8, 12);
            if (Math.random() > 0.3) ctx.fillRect(x + 18, wy, 8, 12);
          }
          ctx.fillStyle = 'rgba(15, 23, 42, 0.85)';
        }
      }
    }

    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }

  // ============================================================================
  // 3. CACHED CC0 FURNITURE GLB LOADER
  // ============================================================================
  private loadPropModel(modelName: string): Promise<THREE.Group | null> {
    if (!AvatarRoomEnvironment.assetCache.has(modelName)) {
      const url = `/models/env/${modelName}.glb`;
      const prom = new Promise<THREE.Group | null>((resolve) => {
        this.gltfLoader.load(
          url,
          (gltf) => {
            const grp = gltf.scene;
            grp.traverse((child) => {
              if (child instanceof THREE.Mesh) {
                child.castShadow = true;
                child.receiveShadow = true;
              }
            });
            resolve(grp);
          },
          undefined,
          (err) => {
            console.warn(`[AvatarRoomEnvironment] Could not load CC0 prop ${url}:`, err);
            resolve(null);
          }
        );
      });
      AvatarRoomEnvironment.assetCache.set(modelName, prom);
    }
    return AvatarRoomEnvironment.assetCache.get(modelName)!;
  }

  private async placeProp(
    genId: number,
    modelName: string,
    pos: [number, number, number],
    rotY = 0,
    scale: [number, number, number] = [1, 1, 1],
    tag?: string
  ): Promise<void> {
    const template = await this.loadPropModel(modelName);
    if (!template || genId !== this.buildGen) return;
    const inst = template.clone(true);
    inst.name = tag || `CC0_${modelName}`;
    inst.position.set(pos[0], pos[1], pos[2]);
    inst.rotation.set(0, rotY, 0);
    inst.scale.set(scale[0], scale[1], scale[2]);
    this.roomGroup.add(inst);
  }

  // ============================================================================
  // 4. ROOM CONSTRUCTION
  // ============================================================================
  public buildRoom(preset: RoomEnvironmentPreset = 'classic_parlor'): void {
    this.currentPreset = preset;
    this.buildGen += 1;
    const genId = this.buildGen;
    const cfg = ROOM_STYLE_MAP[preset] || ROOM_STYLE_MAP.classic_parlor;
    const anchors = computeAnchors(preset);
    this.currentAnchors = anchors;

    // Clear existing objects cleanly (only dispose procedural geometries/materials, leave shared CC0 cache intact)
    while (this.roomGroup.children.length > 0) {
      const obj = this.roomGroup.children[0];
      this.roomGroup.remove(obj);
      if (!obj.name.startsWith('CC0_') && obj instanceof THREE.Mesh) {
        if (obj.geometry) obj.geometry.dispose();
        if (Array.isArray(obj.material)) obj.material.forEach((m) => m.dispose());
        else if (obj.material) obj.material.dispose();
      }
    }

    // 1. Hardwood / Stone Floor
    const floorGeo = new THREE.PlaneGeometry(12, 12);
    const floorTex = this.createFloorTexture(cfg);
    const floorMat = new THREE.MeshStandardMaterial({
      map: floorTex,
      roughness: cfg.floorMode === 'wood' ? 0.36 : 0.62,
      metalness: 0.04,
    });
    const floor = new THREE.Mesh(floorGeo, floorMat);
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    this.roomGroup.add(floor);

    // 1b. Classic Woven Area Rug Under Seating & Standing Zone
    const rugGeo = new THREE.PlaneGeometry(3.15, 2.35);
    const rugTex = this.createRugTexture(cfg.rugPrimary, cfg.rugAccent);
    const rugMat = new THREE.MeshStandardMaterial({
      map: rugTex,
      roughness: 0.92,
      metalness: 0.0,
    });
    const rug = new THREE.Mesh(rugGeo, rugMat);
    rug.rotation.x = -Math.PI / 2;
    rug.position.set(0.0, 0.004, -0.35);
    rug.receiveShadow = true;
    this.roomGroup.add(rug);

    // 1c. Grounded Contact Shadow Decal
    if (typeof document !== 'undefined') {
      const csCanvas = document.createElement('canvas');
      csCanvas.width = 256;
      csCanvas.height = 256;
      const csCtx = csCanvas.getContext('2d');
      if (csCtx) {
        const rg = csCtx.createRadialGradient(128, 128, 12, 128, 128, 120);
        rg.addColorStop(0, 'rgba(8, 10, 18, 0.42)');
        rg.addColorStop(0.55, 'rgba(8, 10, 18, 0.16)');
        rg.addColorStop(1, 'rgba(8, 10, 18, 0.0)');
        csCtx.fillStyle = rg;
        csCtx.fillRect(0, 0, 256, 256);
        const csTex = new THREE.CanvasTexture(csCanvas);
        const csMat = new THREE.MeshBasicMaterial({ map: csTex, transparent: true, depthWrite: false });
        const csMesh = new THREE.Mesh(new THREE.PlaneGeometry(0.95, 0.72), csMat);
        csMesh.rotation.x = -Math.PI / 2;
        csMesh.position.set(0, 0.006, 0.02);
        csMesh.name = 'SakiContactShadow';
        this.roomGroup.add(csMesh);
      }
    }

    // 2. Back & Side Architectural Walls
    const backWallMat = new THREE.MeshStandardMaterial({ color: cfg.wallColor, roughness: 0.86, metalness: 0.02 });
    const backWall = new THREE.Mesh(new THREE.PlaneGeometry(12, 5.5), backWallMat);
    backWall.position.set(0, 2.5, -2.42);
    backWall.receiveShadow = true;
    this.roomGroup.add(backWall);

    const rightWall = new THREE.Mesh(new THREE.PlaneGeometry(8, 5.5), backWallMat);
    rightWall.position.set(3.4, 2.5, 0);
    rightWall.rotation.y = -Math.PI / 2;
    rightWall.receiveShadow = true;
    this.roomGroup.add(rightWall);

    // 3. Classic Wainscot Paneling OR Acoustic Slats
    if (cfg.isClassic) {
      const dadoMat = new THREE.MeshStandardMaterial({ color: cfg.dadoColor, roughness: 0.55, metalness: 0.06 });
      const trimMat = new THREE.MeshStandardMaterial({ color: cfg.trimColor, roughness: 0.45, metalness: 0.05 });

      const dadoWall = new THREE.Mesh(new THREE.BoxGeometry(7.2, 0.98, 0.04), dadoMat);
      dadoWall.position.set(0, 0.49, -2.39);
      dadoWall.receiveShadow = true;
      this.roomGroup.add(dadoWall);

      const chairRail = new THREE.Mesh(new THREE.BoxGeometry(7.3, 0.06, 0.07), trimMat);
      chairRail.position.set(0, 1.0, -2.37);
      chairRail.castShadow = true;
      this.roomGroup.add(chairRail);

      const crownMolding = new THREE.Mesh(new THREE.BoxGeometry(7.4, 0.11, 0.1), trimMat);
      crownMolding.position.set(0, 3.65, -2.36);
      this.roomGroup.add(crownMolding);

      // Decorative wall panels along wainscot
      for (let i = -3; i <= 3; i++) {
        const panel = new THREE.Mesh(new THREE.BoxGeometry(0.76, 0.62, 0.02), trimMat);
        panel.position.set(i * 0.96, 0.5, -2.365);
        this.roomGroup.add(panel);
      }

      // Framed classic artwork on back wall
      const frameMat = new THREE.MeshStandardMaterial({ color: 0xb08d47, roughness: 0.32, metalness: 0.65 });
      const frameSpecs: Array<{ x: number; variant: 'landscape' | 'botanical'; w: number; h: number }> = cfg.includeShelves
        ? [{ x: 0.0, variant: 'landscape', w: 0.92, h: 0.68 }]
        : [
            { x: -0.78, variant: 'landscape', w: 0.68, h: 0.84 },
            { x: 0.78, variant: 'botanical', w: 0.68, h: 0.84 },
          ];

      for (const spec of frameSpecs) {
        const artGroup = new THREE.Group();
        artGroup.position.set(spec.x, 1.85, -2.36);
        const outerFrame = new THREE.Mesh(new THREE.BoxGeometry(spec.w + 0.08, spec.h + 0.08, 0.04), frameMat);
        outerFrame.castShadow = true;
        artGroup.add(outerFrame);
        const canvasPlane = new THREE.Mesh(
          new THREE.PlaneGeometry(spec.w, spec.h),
          new THREE.MeshStandardMaterial({ map: this.createPaintingTexture(spec.variant), roughness: 0.65 })
        );
        canvasPlane.position.z = 0.022;
        artGroup.add(canvasPlane);
        this.roomGroup.add(artGroup);
      }
    } else {
      const slatMat = new THREE.MeshStandardMaterial({ color: cfg.trimColor, roughness: 0.55, metalness: 0.08 });
      const slatCount = 28;
      const slatSpacing = 0.095;
      const startX = -((slatCount - 1) * slatSpacing) / 2;
      for (let i = 0; i < slatCount; i++) {
        const slat = new THREE.Mesh(new THREE.BoxGeometry(0.045, 3.8, 0.025), slatMat);
        slat.position.set(startX + i * slatSpacing, 2.0, -2.37);
        slat.castShadow = true;
        slat.receiveShadow = true;
        this.roomGroup.add(slat);
      }
    }

    // 4. Panoramic Picture Window (Left Wall) with Classic Muntin Bars
    const winFrameMat = new THREE.MeshStandardMaterial({
      color: cfg.isClassic ? cfg.dadoColor : 0x111115,
      roughness: 0.4,
      metalness: cfg.isClassic ? 0.1 : 0.6,
    });
    const windowGlass = new THREE.Mesh(
      new THREE.PlaneGeometry(3.6, 2.8),
      new THREE.MeshPhysicalMaterial({ color: 0xffffff, transmission: 0.85, opacity: 1.0, transparent: true, roughness: 0.1, ior: 1.5 })
    );
    windowGlass.position.set(-3.2, 2.1, -0.2);
    windowGlass.rotation.y = Math.PI / 2;
    this.roomGroup.add(windowGlass);

    const frameLeft = new THREE.Mesh(new THREE.BoxGeometry(0.08, 2.9, 0.1), winFrameMat);
    frameLeft.position.set(-3.2, 2.1, -1.6);
    this.roomGroup.add(frameLeft);
    const frameRight = new THREE.Mesh(new THREE.BoxGeometry(0.08, 2.9, 0.1), winFrameMat);
    frameRight.position.set(-3.2, 2.1, 1.2);
    this.roomGroup.add(frameRight);
    const frameTop = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.08, 2.9), winFrameMat);
    frameTop.position.set(-3.2, 3.5, -0.2);
    this.roomGroup.add(frameTop);
    const frameBottom = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.08, 2.9), winFrameMat);
    frameBottom.position.set(-3.2, 0.7, -0.2);
    this.roomGroup.add(frameBottom);

    if (cfg.isClassic) {
      // Mullion grid bars for classic pane windows
      for (const mz of [-0.67, 0.27]) {
        const vBar = new THREE.Mesh(new THREE.BoxGeometry(0.04, 2.8, 0.045), winFrameMat);
        vBar.position.set(-3.18, 2.1, mz);
        this.roomGroup.add(vBar);
      }
      const hBar = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.045, 2.8), winFrameMat);
      hBar.position.set(-3.18, 2.15, -0.2);
      this.roomGroup.add(hBar);
    }

    const skyPlane = new THREE.Mesh(
      new THREE.PlaneGeometry(6.0, 4.5),
      new THREE.MeshBasicMaterial({ map: this.createSkylineTexture(cfg.skyMode) })
    );
    skyPlane.position.set(-4.2, 2.3, -0.2);
    skyPlane.rotation.y = Math.PI / 2;
    this.roomGroup.add(skyPlane);

    // 5. Standing Brass Floor Lamp (Right Rear)
    const lampGroup = new THREE.Group();
    lampGroup.position.set(1.85, 0, -1.42);
    const brassMat = new THREE.MeshStandardMaterial({ color: 0xd4af37, roughness: 0.3, metalness: 0.85 });
    const lampBase = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.20, 0.035, 32), brassMat);
    lampBase.position.y = 0.0175;
    lampGroup.add(lampBase);
    const lampStem = new THREE.Mesh(new THREE.CylinderGeometry(0.016, 0.018, 1.62, 16), brassMat);
    lampStem.position.y = 0.81;
    lampGroup.add(lampStem);
    const lampShade = new THREE.Mesh(
      new THREE.CylinderGeometry(0.19, 0.28, 0.36, 32, 1, true),
      new THREE.MeshStandardMaterial({
        color: 0xffedd5,
        roughness: 0.88,
        side: THREE.DoubleSide,
        emissive: 0xffa040,
        emissiveIntensity: 0.48,
      })
    );
    lampShade.position.y = 1.62;
    lampGroup.add(lampShade);
    this.roomGroup.add(lampGroup);

    // 6. Real CC0 Poly Haven Interactive Chair & Architectural Background Props
    // (Table removed per user preference so the foreground and walking path stay open)
    const chairScale: [number, number, number] =
      anchors.calibration?.chairScale || CHAIR_SPEC_MAP[cfg.chairModel].chairScale;
    void this.placeProp(genId, cfg.chairModel, anchors.chairPosition, anchors.chairYaw, chairScale, 'CC0_InteractiveChair');

    // Classic Console OR Credenza Behind Saki
    if (cfg.consoleModel) {
      void this.placeProp(genId, 'ClassicConsole_01', [0.0, 0, -2.02], 0.0, [1.05, 0.96, 0.95], 'CC0_BackConsole');
      void this.placeProp(genId, 'brass_vase_01', [0.46, 0.91, -2.0], 0.0, [0.75, 0.75, 0.75], 'CC0_ConsoleVase');
    } else {
      const credenza = new THREE.Mesh(
        new THREE.BoxGeometry(2.5, 0.45, 0.42),
        new THREE.MeshStandardMaterial({ color: cfg.furnitureColor, roughness: 0.45, metalness: 0.1 })
      );
      credenza.position.set(0, 0.225, -2.1);
      credenza.castShadow = true;
      credenza.receiveShadow = true;
      this.roomGroup.add(credenza);
    }

    // 6d. Classic Bookcases (library & study) or Extra Veranda Chair
    if (cfg.includeShelves) {
      void this.placeProp(genId, 'Shelf_01', [-1.42, 0, -2.16], 0.0, [1.0, 1.0, 1.0], 'CC0_ShelfLeft');
      void this.placeProp(genId, 'Shelf_01', [1.42, 0, -2.16], 0.0, [1.0, 1.0, 1.0], 'CC0_ShelfRight');
    } else if (preset === 'classic_veranda') {
      void this.placeProp(genId, 'WoodenChair_01', [-1.52, 0, -1.45], 0.62, [1.0, 0.95, 1.0], 'CC0_VerandaChair');
    }

    // 7. Potted Plant (Left Corner)
    const plantGroup = new THREE.Group();
    plantGroup.position.set(-2.25, 0, -1.65);
    const pot = new THREE.Mesh(
      new THREE.CylinderGeometry(0.21, 0.15, 0.48, 24),
      new THREE.MeshStandardMaterial({ color: cfg.isClassic ? 0xb47b56 : 0xf1f5f9, roughness: 0.65 })
    );
    pot.position.y = 0.24;
    pot.castShadow = true;
    plantGroup.add(pot);
    const leafMat = new THREE.MeshStandardMaterial({ color: 0x1b4332, roughness: 0.35, side: THREE.DoubleSide });
    for (let l = 0; l < 5; l++) {
      const angle = (l / 5) * Math.PI * 2;
      const leafStem = new THREE.Mesh(new THREE.CylinderGeometry(0.01, 0.01, 0.6), leafMat);
      leafStem.position.set(Math.cos(angle) * 0.08, 0.5 + l * 0.06, Math.sin(angle) * 0.08);
      leafStem.rotation.z = Math.cos(angle) * 0.45;
      leafStem.rotation.x = Math.sin(angle) * 0.45;
      plantGroup.add(leafStem);
      const leafBlade = new THREE.Mesh(new THREE.SphereGeometry(0.18, 12, 12), leafMat);
      leafBlade.scale.set(0.8, 1.4, 0.05);
      leafBlade.position.set(Math.cos(angle) * 0.28, 0.85 + l * 0.06, Math.sin(angle) * 0.28);
      leafBlade.rotation.y = angle;
      plantGroup.add(leafBlade);
    }
    this.roomGroup.add(plantGroup);

    this.setLighting(this.currentMood);
  }

  // ============================================================================
  // 5. LIGHTING ATMOSPHERE
  // ============================================================================
  public setLighting(mood: LightingMoodPreset): void {
    this.currentMood = mood;

    if (mood === 'daylight') {
      this.ambientLight.color.setHex(0xf4f9ff);
      this.ambientLight.intensity = 1.25;
      this.keyLight.color.setHex(0xffffff);
      this.keyLight.intensity = 2.4;
      this.fillLight.color.setHex(0xe0f2fe);
      this.fillLight.intensity = 1.3;
      this.rimLight.color.setHex(0xffffff);
      this.rimLight.intensity = 1.4;
      this.lampLight.intensity = 0.65;
    } else if (mood === 'night_glow') {
      this.ambientLight.color.setHex(0x1e1b4b);
      this.ambientLight.intensity = 0.48;
      this.keyLight.color.setHex(0x818cf8);
      this.keyLight.intensity = 1.1;
      this.fillLight.color.setHex(0x4338ca);
      this.fillLight.intensity = 0.72;
      this.rimLight.color.setHex(0xc084fc);
      this.rimLight.intensity = 2.2;
      this.lampLight.intensity = 3.2;
      this.lampLight.color.setHex(0xffb74d);
    } else {
      this.ambientLight.color.setHex(0xffedd5);
      this.ambientLight.intensity = 0.98;
      this.keyLight.color.setHex(0xffedd5);
      this.keyLight.intensity = 2.15;
      this.fillLight.color.setHex(0xfed7aa);
      this.fillLight.intensity = 1.15;
      this.rimLight.color.setHex(0xdbeafe);
      this.rimLight.intensity = 1.85;
      this.lampLight.intensity = 2.45;
      this.lampLight.color.setHex(0xffa726);
    }
  }

  public update(deltaSeconds: number): void {
    if (deltaSeconds > 0) {
      // no-op tick
    }
  }

  public dispose(): void {
    this.buildGen += 1;
    while (this.roomGroup.children.length > 0) {
      const obj = this.roomGroup.children[0];
      this.roomGroup.remove(obj);
      if (!obj.name.startsWith('CC0_') && obj instanceof THREE.Mesh) {
        if (obj.geometry) obj.geometry.dispose();
        if (Array.isArray(obj.material)) obj.material.forEach((m) => m.dispose());
        else if (obj.material) obj.material.dispose();
      }
    }
    this.scene.remove(this.roomGroup);
    this.scene.remove(this.lightsGroup);
  }
}
