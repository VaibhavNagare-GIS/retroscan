import * as THREE from "three";
import { PALETTE, type MaterialRegistry } from "./toonMaterials";

export const ROAD_WIDTH = 17.0;
export const LANE_OFFSETS = [-6.0, -2.4, 2.4, 6.0] as const; // Left-hand Indian traffic: 0,1 forward; 2,3 reverse

export interface RoadWorld {
  group: THREE.Group;
  curve: THREE.CatmullRomCurve3;
  loopLength: number;
  treeCountMax: number;
  setFoliageScale: (fraction: number) => void;
  getFrame: (u: number, outPos: THREE.Vector3, outTan: THREE.Vector3, outRight: THREE.Vector3) => void;
  dispose: () => void;
}

function buildRibbonGeometry(
  curve: THREE.CatmullRomCurve3,
  segments: number,
  xLeft: number,
  xRight: number,
  yOffsetLeft: number,
  yOffsetRight: number,
  vRepeat = 1
): THREE.BufferGeometry {
  const positions = new Float32Array((segments + 1) * 2 * 3);
  const uvs = new Float32Array((segments + 1) * 2 * 2);
  const indices: number[] = [];
  const up = new THREE.Vector3(0, 1, 0);
  const p = new THREE.Vector3();
  const t = new THREE.Vector3();
  const right = new THREE.Vector3();

  for (let i = 0; i <= segments; i++) {
    const u = i / segments;
    curve.getPointAt(u, p);
    curve.getTangentAt(u, t).normalize();
    right.crossVectors(t, up).normalize();

    const vi = i * 6;
    positions[vi + 0] = p.x + right.x * xLeft;
    positions[vi + 1] = p.y + yOffsetLeft;
    positions[vi + 2] = p.z + right.z * xLeft;
    positions[vi + 3] = p.x + right.x * xRight;
    positions[vi + 4] = p.y + yOffsetRight;
    positions[vi + 5] = p.z + right.z * xRight;

    const ui = i * 4;
    uvs[ui + 0] = 0;
    uvs[ui + 1] = u * vRepeat;
    uvs[ui + 2] = 1;
    uvs[ui + 3] = u * vRepeat;

    if (i < segments) {
      const a = i * 2;
      const b = a + 1;
      const c = a + 2;
      const d = a + 3;
      indices.push(a, c, b, b, c, d);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

function buildBoxRibbon(
  curve: THREE.CatmullRomCurve3,
  segments: number,
  xCenter: number,
  halfW: number,
  yBottom: number,
  yTop: number
): THREE.BufferGeometry {
  const up = new THREE.Vector3(0, 1, 0);
  const p = new THREE.Vector3();
  const t = new THREE.Vector3();
  const right = new THREE.Vector3();
  // 4 cross-section vertices per ring (bottom-left, top-left, top-right, bottom-right)
  const verts = new Float32Array((segments + 1) * 4 * 3);
  const indices: number[] = [];

  for (let i = 0; i <= segments; i++) {
    const u = i / segments;
    curve.getPointAt(u, p);
    curve.getTangentAt(u, t).normalize();
    right.crossVectors(t, up).normalize();
    const o = i * 12;
    const xl = xCenter - halfW;
    const xr = xCenter + halfW;
    verts[o + 0] = p.x + right.x * xl; verts[o + 1] = p.y + yBottom; verts[o + 2] = p.z + right.z * xl;
    verts[o + 3] = p.x + right.x * xl; verts[o + 4] = p.y + yTop;    verts[o + 5] = p.z + right.z * xl;
    verts[o + 6] = p.x + right.x * xr; verts[o + 7] = p.y + yTop;    verts[o + 8] = p.z + right.z * xr;
    verts[o + 9] = p.x + right.x * xr; verts[o + 10] = p.y + yBottom; verts[o + 11] = p.z + right.z * xr;

    if (i < segments) {
      const a = i * 4;
      const b = a + 4;
      // Left wall
      indices.push(a + 0, b + 0, a + 1, a + 1, b + 0, b + 1);
      // Top face
      indices.push(a + 1, b + 1, a + 2, a + 2, b + 1, b + 2);
      // Right wall
      indices.push(a + 2, b + 2, a + 3, a + 3, b + 2, b + 3);
      // Bottom face
      indices.push(a + 3, b + 3, a + 0, a + 0, b + 3, b + 0);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(verts, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

function createSkyDome(mats: MaterialRegistry): THREE.Mesh {
  const geo = new THREE.SphereGeometry(420, 32, 20);
  const mat = mats.track(
    new THREE.ShaderMaterial({
      side: THREE.BackSide,
      depthWrite: false,
      uniforms: {
        uTop: { value: new THREE.Color(PALETTE.skyTop) },
        uMid: { value: new THREE.Color(PALETTE.skyMid) },
        uHorizon: { value: new THREE.Color(PALETTE.skyHorizon) },
      },
      vertexShader: `
        varying vec3 vDir;
        void main() {
          vDir = normalize(position);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform vec3 uTop;
        uniform vec3 uMid;
        uniform vec3 uHorizon;
        varying vec3 vDir;
        void main() {
          float h = clamp(vDir.y * 1.45 + 0.14, 0.0, 1.0);
          vec3 col = mix(uHorizon, uMid, smoothstep(0.0, 0.34, h));
          col = mix(col, uTop, smoothstep(0.28, 0.92, h));
          // Subtle sweeping atmospheric gouache sky arcs matching ckad.lenta.ru
          float arc1 = smoothstep(0.015, 0.0, abs(vDir.y - (0.30 + 0.08 * sin(vDir.x * 2.8 + 0.4))));
          float arc2 = smoothstep(0.018, 0.0, abs(vDir.y - (0.48 + 0.06 * sin(vDir.x * 2.1 - 0.9))));
          col = mix(col, vec3(0.957, 0.937, 0.886), (arc1 + arc2) * 0.22);
          gl_FragColor = vec4(col, 1.0);
        }
      `,
    })
  );
  return new THREE.Mesh(geo, mat);
}

function seededRandom(seed: number): () => number {
  let s = seed >>> 0;
  return () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function createRoadWorld(mats: MaterialRegistry): RoadWorld {
  const group = new THREE.Group();
  const geos: THREE.BufferGeometry[] = [];
  const trackGeo = <T extends THREE.BufferGeometry>(g: T): T => {
    geos.push(g);
    return g;
  };

  // Closed sweeping Indian expressway loop (~640 m): straight approach + curved elevated viaduct
  const controlPoints = [
    new THREE.Vector3(-42, 7.6, 118),
    new THREE.Vector3(-18, 8.2, 62),
    new THREE.Vector3(2, 8.5, 6),      // Hero approach corridor (Shot 1 & Shot 3)
    new THREE.Vector3(26, 8.4, -52),
    new THREE.Vector3(74, 7.5, -100),  // Sweeping elevated viaduct bend
    new THREE.Vector3(142, 6.2, -96),
    new THREE.Vector3(186, 4.6, -42),
    new THREE.Vector3(182, 3.8, 38),
    new THREE.Vector3(138, 4.2, 112),
    new THREE.Vector3(68, 5.6, 152),
    new THREE.Vector3(-8, 6.8, 156),
  ];
  const curve = new THREE.CatmullRomCurve3(controlPoints, true, "catmullrom", 0.45);
  const loopLength = curve.getLength();
  const segs = 280;

  // Sky dome & stylized cloud banks
  group.add(createSkyDome(mats));
  const cloudGeo = trackGeo(new THREE.BoxGeometry(1, 1, 1));
  const cloudMat = mats.basic(PALETTE.cloud);
  const clouds = new THREE.InstancedMesh(cloudGeo, cloudMat, 18);
  const dummy = new THREE.Object3D();
  const crng = seededRandom(71);
  for (let i = 0; i < 18; i++) {
    const a = (i / 18) * Math.PI * 2 + (crng() - 0.5) * 0.2;
    const rad = 210 + crng() * 85;
    dummy.position.set(Math.cos(a) * rad, 42 + crng() * 34, Math.sin(a) * rad);
    dummy.scale.set(28 + crng() * 26, 5 + crng() * 5, 10 + crng() * 10);
    dummy.rotation.set(0, -a, 0);
    dummy.updateMatrix();
    clouds.setMatrixAt(i, dummy.matrix);
  }
  clouds.instanceMatrix.needsUpdate = true;
  group.add(clouds);

  // Asphalt surface
  const deck = new THREE.Mesh(
    trackGeo(buildRibbonGeometry(curve, segs, -ROAD_WIDTH * 0.5, ROAD_WIDTH * 0.5, 0.0, 0.0, 1)),
    mats.toon(PALETTE.asphalt)
  );
  group.add(deck);

  // Terracotta viaduct underside girder (ckad.lenta.ru architectural signature!)
  const girder = new THREE.Mesh(
    trackGeo(buildBoxRibbon(curve, segs, 0, ROAD_WIDTH * 0.49, -1.55, -0.05)),
    mats.toon(PALETTE.terracotta)
  );
  group.add(girder);

  // Concrete side coping edges
  for (const side of [-1, 1]) {
    const curb = new THREE.Mesh(
      trackGeo(buildBoxRibbon(curve, segs, side * (ROAD_WIDTH * 0.5 + 0.35), 0.42, -0.55, 0.48)),
      mats.toon(PALETTE.concrete)
    );
    group.add(curb);
    const rail = new THREE.Mesh(
      trackGeo(buildBoxRibbon(curve, segs, side * (ROAD_WIDTH * 0.5 + 0.25), 0.08, 0.72, 1.04)),
      mats.toon(PALETTE.guardrail)
    );
    group.add(rail);
  }

  // Concrete New Jersey median divider
  const median = new THREE.Mesh(
    trackGeo(buildBoxRibbon(curve, segs, 0, 0.38, 0.0, 0.92)),
    mats.toon(PALETTE.median)
  );
  group.add(median);

  // Ochre outer edge stripes
  for (const x of [-ROAD_WIDTH * 0.47, ROAD_WIDTH * 0.47, -0.62, 0.62]) {
    const stripe = new THREE.Mesh(
      trackGeo(buildRibbonGeometry(curve, segs, x - 0.11, x + 0.11, 0.03, 0.03, 1)),
      mats.basic(PALETTE.ochre)
    );
    group.add(stripe);
  }

  // White dashed lane dividers (InstancedMesh)
  const dashGeo = trackGeo(new THREE.BoxGeometry(0.18, 0.03, 3.6));
  const dashCount = 2 * 96;
  const dashes = new THREE.InstancedMesh(dashGeo, mats.basic(PALETTE.laneWhite), dashCount);
  const up = new THREE.Vector3(0, 1, 0);
  const p = new THREE.Vector3();
  const t = new THREE.Vector3();
  const right = new THREE.Vector3();
  let di = 0;
  for (let i = 0; i < 96; i++) {
    const u = i / 96;
    curve.getPointAt(u, p);
    curve.getTangentAt(u, t).normalize();
    right.crossVectors(t, up).normalize();
    for (const laneSplit of [-4.2, 4.2]) {
      dummy.position.set(p.x + right.x * laneSplit, p.y + 0.03, p.z + right.z * laneSplit);
      dummy.rotation.set(0, Math.atan2(t.x, t.z), 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      dashes.setMatrixAt(di++, dummy.matrix);
    }
  }
  dashes.instanceMatrix.needsUpdate = true;
  group.add(dashes);

  // Vermilion guardrail reflector ticks
  const tickGeo = trackGeo(new THREE.BoxGeometry(0.16, 0.24, 0.55));
  const tickN = 120;
  const ticks = new THREE.InstancedMesh(tickGeo, mats.basic(PALETTE.vermilion), tickN * 2);
  let ti = 0;
  for (let i = 0; i < tickN; i++) {
    const u = i / tickN;
    curve.getPointAt(u, p);
    curve.getTangentAt(u, t).normalize();
    right.crossVectors(t, up).normalize();
    for (const side of [-1, 1]) {
      const xo = side * (ROAD_WIDTH * 0.5 + 0.14);
      dummy.position.set(p.x + right.x * xo, p.y + 0.88, p.z + right.z * xo);
      dummy.rotation.set(0, Math.atan2(t.x, t.z), 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      ticks.setMatrixAt(ti++, dummy.matrix);
    }
  }
  ticks.instanceMatrix.needsUpdate = true;
  group.add(ticks);

  // Concrete viaduct piers down to valley ground
  const pierGeo = trackGeo(new THREE.CylinderGeometry(1.15, 1.38, 13.0, 8));
  const pierN = 28;
  const piers = new THREE.InstancedMesh(pierGeo, mats.toon(PALETTE.concrete), pierN);
  for (let i = 0; i < pierN; i++) {
    const u = i / pierN;
    curve.getPointAt(u, p);
    dummy.position.set(p.x, p.y - 7.8, p.z);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(1, 1, 1);
    dummy.updateMatrix();
    piers.setMatrixAt(i, dummy.matrix);
  }
  piers.instanceMatrix.needsUpdate = true;
  group.add(piers);

  // Valley terrain plane with layered Deccan plateau hills
  const valleyGeo = trackGeo(new THREE.PlaneGeometry(760, 760, 48, 48));
  valleyGeo.rotateX(-Math.PI / 2);
  const vpos = valleyGeo.attributes.position as THREE.BufferAttribute;
  for (let i = 0; i < vpos.count; i++) {
    const x = vpos.getX(i);
    const z = vpos.getZ(i);
    const distFromCenter = Math.hypot(x - 68, z - 24);
    const valley = Math.sin(x * 0.018) * Math.cos(z * 0.016) * 3.8;
    const outerRise = Math.max(0, (distFromCenter - 155) * 0.19);
    // Keep hero corridor sightline clear and valley below bridge
    const y = -3.8 + valley * 0.7 + Math.min(outerRise, 34.0);
    vpos.setY(i, y);
  }
  valleyGeo.computeVertexNormals();
  group.add(new THREE.Mesh(valleyGeo, mats.toon(PALETTE.hillSage)));

  // Accent olive hill mounds matching Deccan plateau layers
  const hillGeo = trackGeo(new THREE.SphereGeometry(1, 16, 10, 0, Math.PI * 2, 0, Math.PI * 0.55));
  const hillDefs: Array<[number, number, number, number, number, number]> = [
    [-85, -4, -30, 56, 20, 46],
    [-115, -3, 60, 64, 24, 52],
    [25, -4, -175, 86, 28, 52],
    [135, -3, -185, 92, 34, 62],
    [245, -3, -65, 84, 29, 72],
    [-40, -3, -145, 58, 17, 42],
  ];
  hillDefs.forEach(([hx, hy, hz, sx, sy, sz], idx) => {
    const m = new THREE.Mesh(hillGeo, mats.toon(idx % 2 === 0 ? PALETTE.hillWarm : PALETTE.hillDeep));
    m.position.set(hx, hy, hz);
    m.scale.set(sx, sy, sz);
    group.add(m);
  });

  // Calm blue winding river below the curved viaduct
  const riverCurve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(-120, -2.6, 55),
    new THREE.Vector3(-42, -2.6, 10),
    new THREE.Vector3(24, -2.6, -24),
    new THREE.Vector3(82, -2.6, -78),
    new THREE.Vector3(110, -2.6, -155),
  ]);
  const river = new THREE.Mesh(
    trackGeo(buildRibbonGeometry(riverCurve, 64, -11, 11, 0, 0, 1)),
    mats.basic(PALETTE.river)
  );
  group.add(river);

  // Misty distant city skyline blocks on left horizon
  const towerGeo = trackGeo(new THREE.BoxGeometry(1, 1, 1));
  const towers = new THREE.InstancedMesh(towerGeo, mats.toon(PALETTE.skyline), 22);
  const trng = seededRandom(19);
  for (let i = 0; i < 22; i++) {
    const tx = -185 + i * 9.5 + (trng() - 0.5) * 4;
    const tz = -110 - trng() * 55;
    const th = 22 + trng() * 44;
    dummy.position.set(tx, th * 0.5 - 2, tz);
    dummy.scale.set(7 + trng() * 7, th, 7 + trng() * 7);
    dummy.rotation.set(0, trng() * 0.3, 0);
    dummy.updateMatrix();
    towers.setMatrixAt(i, dummy.matrix);
  }
  towers.instanceMatrix.needsUpdate = true;
  group.add(towers);

  // Stylized Indian roadside trees (rounded banyan/neem canopies + columnar ashok trees)
  const treeCountMax = 110;
  const canopyRoundGeo = trackGeo(new THREE.DodecahedronGeometry(1, 0));
  const canopyConeGeo = trackGeo(new THREE.ConeGeometry(1, 3.2, 6));
  const trunkGeo = trackGeo(new THREE.CylinderGeometry(0.18, 0.28, 3.0, 6));

  const roundCanopies = new THREE.InstancedMesh(canopyRoundGeo, mats.toon(PALETTE.treeLight), treeCountMax);
  const coneCanopies = new THREE.InstancedMesh(canopyConeGeo, mats.toon(PALETTE.treeDark), treeCountMax);
  const trunks = new THREE.InstancedMesh(trunkGeo, mats.toon(PALETTE.trunk), treeCountMax);

  const frng = seededRandom(108);
  let placed = 0;
  let guard = 0;
  while (placed < treeCountMax && guard < 1200) {
    guard++;
    const u = frng();
    curve.getPointAt(u, p);
    curve.getTangentAt(u, t).normalize();
    right.crossVectors(t, up).normalize();
    const side = frng() < 0.5 ? -1 : 1;
    const dist = 16 + frng() * 55;
    const tx = p.x + right.x * side * dist;
    const tz = p.z + right.z * side * dist;
    if (tx < -45 && tx > -95 && tz > 10 && tz < 50) continue; // Keep Shot 1 river sightline open
    const ty = -2.2;
    const s = 1.6 + frng() * 2.2;

    dummy.position.set(tx, ty + 1.5, tz);
    dummy.rotation.set(0, frng() * Math.PI, 0);
    dummy.scale.set(1, 1.1 + frng() * 0.4, 1);
    dummy.updateMatrix();
    trunks.setMatrixAt(placed, dummy.matrix);

    if (placed % 2 === 0) {
      dummy.position.set(tx, ty + 4.0 + s * 0.6, tz);
      dummy.scale.set(s * 1.35, s * 0.9, s * 1.25);
      dummy.updateMatrix();
      roundCanopies.setMatrixAt(placed, dummy.matrix);
      dummy.scale.set(0, 0, 0);
      dummy.updateMatrix();
      coneCanopies.setMatrixAt(placed, dummy.matrix);
    } else {
      dummy.position.set(tx, ty + 4.2 + s * 0.9, tz);
      dummy.scale.set(s * 0.62, s * 1.25, s * 0.62);
      dummy.updateMatrix();
      coneCanopies.setMatrixAt(placed, dummy.matrix);
      dummy.scale.set(0, 0, 0);
      dummy.updateMatrix();
      roundCanopies.setMatrixAt(placed, dummy.matrix);
    }
    placed++;
  }
  roundCanopies.count = placed;
  coneCanopies.count = placed;
  trunks.count = placed;
  roundCanopies.instanceMatrix.needsUpdate = true;
  coneCanopies.instanceMatrix.needsUpdate = true;
  trunks.instanceMatrix.needsUpdate = true;
  group.add(trunks, roundCanopies, coneCanopies);

  // Subtle street lamps along median
  const lampPostGeo = trackGeo(new THREE.CylinderGeometry(0.08, 0.1, 6.2, 5));
  const lampArmGeo = trackGeo(new THREE.BoxGeometry(2.6, 0.1, 0.1));
  const lampN = 20;
  const lampPosts = new THREE.InstancedMesh(lampPostGeo, mats.toon(PALETTE.guardrail), lampN);
  const lampArms = new THREE.InstancedMesh(lampArmGeo, mats.toon(PALETTE.guardrail), lampN);
  for (let i = 0; i < lampN; i++) {
    const u = i / lampN;
    curve.getPointAt(u, p);
    curve.getTangentAt(u, t).normalize();
    dummy.position.set(p.x, p.y + 3.6, p.z);
    dummy.rotation.set(0, Math.atan2(t.x, t.z), 0);
    dummy.scale.set(1, 1, 1);
    dummy.updateMatrix();
    lampPosts.setMatrixAt(i, dummy.matrix);
    dummy.position.set(p.x, p.y + 6.7, p.z);
    dummy.updateMatrix();
    lampArms.setMatrixAt(i, dummy.matrix);
  }
  lampPosts.instanceMatrix.needsUpdate = true;
  lampArms.instanceMatrix.needsUpdate = true;
  group.add(lampPosts, lampArms);

  return {
    group,
    curve,
    loopLength,
    treeCountMax: placed,
    setFoliageScale(fraction: number) {
      const c = Math.max(24, Math.floor(placed * Math.max(0.25, Math.min(1, fraction))));
      roundCanopies.count = c;
      coneCanopies.count = c;
      trunks.count = c;
    },
    getFrame(u, outPos, outTan, outRight) {
      const uu = ((u % 1) + 1) % 1;
      curve.getPointAt(uu, outPos);
      curve.getTangentAt(uu, outTan).normalize();
      outRight.crossVectors(outTan, up).normalize();
    },
    dispose() {
      geos.forEach((g) => g.dispose());
    },
  };
}
