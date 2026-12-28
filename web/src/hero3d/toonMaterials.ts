import * as THREE from "three";

export const PALETTE = {
  skyTop: 0x7faec3,
  skyMid: 0xc8d8d6,
  skyHorizon: 0xefead9,
  cloud: 0xf4efe2,
  fog: 0xd8e3df,

  asphalt: 0x636976,
  asphaltDark: 0x525866,
  concrete: 0xd7d2c7,
  median: 0xbcb6aa,
  guardrail: 0x8e95a2,
  terracotta: 0xd95626,
  vermilion: 0xe85222,
  ochre: 0xe3ae3d,
  laneWhite: 0xf3f0e8,

  hillWarm: 0xb6be52,
  hillSage: 0x89a85b,
  hillDeep: 0x3e6744,
  treeDark: 0x2f5a3a,
  treeLight: 0x7da157,
  trunk: 0x6d5846,
  river: 0x6f97ba,
  skyline: 0x8c9db2,
  skylineLight: 0xaab8c7,

  suvWhite: 0xf6f4ef,
  cabinDark: 0x232933,
  glassTint: 0xa9c5d3,
  wheelDark: 0x242933,
  rimLight: 0xcbd0d8,
  lidarBody: 0x2f3744,
  lidarRing: 0x3d8da8,
  nhGreen: 0x1f7a54,
  ircRed: 0xd93e30,
  ircBlue: 0x1f5d9e,
  signPostDark: 0x2b313c,
} as const;

export interface MaterialRegistry {
  ramp: THREE.DataTexture;
  toon: (color: number, opts?: { side?: THREE.Side; transparent?: boolean; opacity?: number }) => THREE.MeshToonMaterial;
  basic: (color: number, opts?: { side?: THREE.Side; transparent?: boolean; opacity?: number; depthWrite?: boolean }) => THREE.MeshBasicMaterial;
  track: <T extends THREE.Material | THREE.Texture>(item: T) => T;
  dispose: () => void;
}

/**
 * 3-band nearest-filtered ramp matching flat-shaded gouache editorial illustration steps
 * (cool slate shadow -> clean midtone -> crisp warm daylight highlight).
 */
export function createMaterialRegistry(): MaterialRegistry {
  const data = new Uint8Array([
    138, 146, 162, 255, // Shadow band tinted cool slate
    208, 210, 212, 255, // Midtone band
    255, 252, 244, 255, // Sunlit highlight band
  ]);
  const ramp = new THREE.DataTexture(data, 3, 1, THREE.RGBAFormat);
  ramp.minFilter = THREE.NearestFilter;
  ramp.magFilter = THREE.NearestFilter;
  ramp.generateMipmaps = false;
  ramp.needsUpdate = true;

  const mats: THREE.Material[] = [];
  const textures: THREE.Texture[] = [ramp];
  const toonCache = new Map<string, THREE.MeshToonMaterial>();
  const basicCache = new Map<string, THREE.MeshBasicMaterial>();

  return {
    ramp,
    toon(color, opts = {}) {
      const key = `${color}|${opts.side ?? 0}|${opts.transparent ? 1 : 0}|${opts.opacity ?? 1}`;
      const hit = toonCache.get(key);
      if (hit) return hit;
      const m = new THREE.MeshToonMaterial({
        color,
        gradientMap: ramp,
        side: opts.side ?? THREE.FrontSide,
        transparent: opts.transparent ?? false,
        opacity: opts.opacity ?? 1,
      });
      toonCache.set(key, m);
      mats.push(m);
      return m;
    },
    basic(color, opts = {}) {
      const key = `${color}|${opts.side ?? 0}|${opts.transparent ? 1 : 0}|${opts.opacity ?? 1}|${opts.depthWrite ?? true}`;
      const hit = basicCache.get(key);
      if (hit) return hit;
      const m = new THREE.MeshBasicMaterial({
        color,
        side: opts.side ?? THREE.FrontSide,
        transparent: opts.transparent ?? false,
        opacity: opts.opacity ?? 1,
        depthWrite: opts.depthWrite ?? true,
      });
      basicCache.set(key, m);
      mats.push(m);
      return m;
    },
    track<T extends THREE.Material | THREE.Texture>(item: T): T {
      if (item instanceof THREE.Texture) textures.push(item);
      else mats.push(item);
      return item;
    },
    dispose() {
      mats.forEach((m) => m.dispose());
      textures.forEach((t) => t.dispose());
      mats.length = 0;
      textures.length = 0;
      toonCache.clear();
      basicCache.clear();
    },
  };
}
