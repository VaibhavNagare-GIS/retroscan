import * as THREE from "three";
import { PALETTE, type MaterialRegistry } from "./toonMaterials";
import { LANE_OFFSETS, type RoadWorld } from "./roadAndWorld";

export type VehicleKind = "hatchback" | "sedan" | "cargo_truck" | "express_bus" | "survey_suv";

export interface VehicleState {
  id: number;
  kind: VehicleKind;
  lane: number;          // 0,1 = left-hand forward (+s); 2,3 = opposing (-s)
  targetLane: number;
  laneBlend: number;     // 0 -> 1 cubic transition during overtaking
  lateralOffset: number;
  s: number;             // arc-length position along closed loop [0, loopLength)
  speed: number;
  desiredSpeed: number;
  length: number;
  color: number;
  steerYaw: number;
  wheelAngle: number;
}

export interface TrafficSim {
  loopLength: number;
  vehicles: VehicleState[];
  step: (dt: number) => void;
}

function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const CAR_LENGTH: Record<VehicleKind, number> = {
  hatchback: 4.1,
  sedan: 4.7,
  cargo_truck: 8.6,
  express_bus: 10.2,
  survey_suv: 4.9,
};

const VEHICLE_COLORS = [0x4c7c8d, 0xd8623d, 0xe0a938, 0xd7dbe0, 0xc84336, 0x3b6e58, 0x5c6878];

function forwardDist(a: number, b: number, dir: 1 | -1, L: number): number {
  const raw = dir === 1 ? b - a : a - b;
  return ((raw % L) + L) % L;
}

function laneDirection(lane: number): 1 | -1 {
  return lane < 2 ? 1 : -1;
}

/**
 * Pure Intelligent Driver Model (IDM) car-following engine with smooth overtaking
 * lane changes. Exported cleanly so Vitest verifies zero collisions and random variance.
 */
export function createTrafficSim(loopLength: number, seed = 202701): TrafficSim {
  const rand = mulberry32(seed);
  const vehicles: VehicleState[] = [];

  // Hero white RetroScan Mobile LiDAR Survey SUV starts near the hero viaduct corridor (lane 0 left)
  vehicles.push({
    id: 0,
    kind: "survey_suv",
    lane: 0,
    targetLane: 0,
    laneBlend: 1,
    lateralOffset: LANE_OFFSETS[0],
    s: loopLength * 0.012,
    speed: 17.5,
    desiredSpeed: 18.0,
    length: CAR_LENGTH.survey_suv,
    color: PALETTE.suvWhite,
    steerYaw: 0,
    wheelAngle: 0,
  });

  // Populate 17 diverse Indian highway vehicles distributed randomly without overlaps
  const templates: Array<{ kind: VehicleKind; lane: number; baseSpeed: number }> = [
    { kind: "cargo_truck", lane: 0, baseSpeed: 14.2 },
    { kind: "hatchback", lane: 1, baseSpeed: 22.8 },
    { kind: "sedan", lane: 0, baseSpeed: 18.5 },
    { kind: "express_bus", lane: 1, baseSpeed: 16.5 },
    { kind: "cargo_truck", lane: 0, baseSpeed: 13.8 },
    { kind: "sedan", lane: 1, baseSpeed: 23.4 },
    { kind: "hatchback", lane: 0, baseSpeed: 19.6 },
    { kind: "cargo_truck", lane: 1, baseSpeed: 15.0 },
    { kind: "sedan", lane: 1, baseSpeed: 24.0 },
    // Opposing right-hand carriageway (lanes 2, 3)
    { kind: "express_bus", lane: 3, baseSpeed: 16.0 },
    { kind: "cargo_truck", lane: 3, baseSpeed: 13.5 },
    { kind: "sedan", lane: 2, baseSpeed: 22.0 },
    { kind: "hatchback", lane: 2, baseSpeed: 20.8 },
    { kind: "cargo_truck", lane: 3, baseSpeed: 14.6 },
    { kind: "sedan", lane: 2, baseSpeed: 24.2 },
    { kind: "hatchback", lane: 3, baseSpeed: 18.0 },
    { kind: "sedan", lane: 2, baseSpeed: 21.5 },
  ];

  // Evenly staggered per lane with random jitter keeping >= 32 m safe initial spacing
  const laneCursors: Record<number, number> = { 0: loopLength * 0.14, 1: loopLength * 0.06, 2: loopLength * 0.08, 3: loopLength * 0.18 };
  templates.forEach((tpl, idx) => {
    const spacing = 52 + rand() * 34;
    const s = ((laneCursors[tpl.lane] + rand() * 14) % loopLength + loopLength) % loopLength;
    laneCursors[tpl.lane] = (laneCursors[tpl.lane] + spacing) % loopLength;
    vehicles.push({
      id: idx + 1,
      kind: tpl.kind,
      lane: tpl.lane,
      targetLane: tpl.lane,
      laneBlend: 1,
      lateralOffset: LANE_OFFSETS[tpl.lane],
      s,
      speed: tpl.baseSpeed * (0.92 + rand() * 0.16),
      desiredSpeed: tpl.baseSpeed * (0.9 + rand() * 0.2),
      length: CAR_LENGTH[tpl.kind],
      color: tpl.kind === "cargo_truck"
        ? (idx % 2 === 0 ? PALETTE.terracotta : PALETTE.ochre)
        : VEHICLE_COLORS[idx % VEHICLE_COLORS.length],
      steerYaw: 0,
      wheelAngle: 0,
    });
  });

  const aMax = 2.4;
  const bComf = 3.0;
  const s0 = 6.0;
  const T = 1.35;

  const isLaneClear = (me: VehicleState, candidateLane: number): boolean => {
    const dir = laneDirection(me.lane);
    for (const o of vehicles) {
      if (o.id === me.id) continue;
      const occupies = o.lane === candidateLane || o.targetLane === candidateLane;
      if (!occupies) continue;
      const df = forwardDist(me.s, o.s, dir, loopLength) - (me.length + o.length) * 0.5;
      const dr = forwardDist(o.s, me.s, dir, loopLength) - (me.length + o.length) * 0.5;
      if (df < 18.0 || dr < 15.0) return false;
    }
    return true;
  };

  return {
    loopLength,
    vehicles,
    step(dtRaw: number) {
      const dt = Math.min(Math.max(dtRaw, 0), 0.05);
      if (dt === 0) return;

      const accels = new Float64Array(vehicles.length);

      for (let i = 0; i < vehicles.length; i++) {
        const me = vehicles[i];
        const dir = laneDirection(me.lane);
        let leadGap = loopLength;
        let leadSpeed = me.desiredSpeed;

        for (let j = 0; j < vehicles.length; j++) {
          if (i === j) continue;
          const o = vehicles[j];
          const samePath =
            o.targetLane === me.targetLane ||
            o.lane === me.targetLane ||
            Math.abs(o.lateralOffset - me.lateralOffset) < 2.2;
          if (!samePath) continue;
          const d = forwardDist(me.s, o.s, dir, loopLength) - (me.length + o.length) * 0.5;
          if (d < leadGap) {
            leadGap = d;
            leadSpeed = o.speed;
          }
        }

        const safeGap = Math.max(0.5, leadGap);
        const dv = me.speed - leadSpeed;
        const sStar = s0 + Math.max(0, me.speed * T + (me.speed * dv) / (2 * Math.sqrt(aMax * bComf)));
        let acc = aMax * (1 - Math.pow(me.speed / me.desiredSpeed, 4) - Math.pow(sStar / safeGap, 2));
        acc = Math.max(-5.5, Math.min(aMax, acc));
        accels[i] = acc;

        // Occasional overtaking for non-hero faster vehicles blocked by slower trucks
        if (
          me.id !== 0 &&
          me.laneBlend >= 1 &&
          leadGap < 26 &&
          me.speed < me.desiredSpeed * 0.82 &&
          rand() < 0.04
        ) {
          const adj = me.lane < 2 ? (me.lane === 0 ? 1 : 0) : (me.lane === 2 ? 3 : 2);
          if (isLaneClear(me, adj)) {
            me.targetLane = adj;
            me.laneBlend = 0;
          }
        }
      }

      for (let i = 0; i < vehicles.length; i++) {
        const v = vehicles[i];
        const dir = laneDirection(v.lane);
        v.speed = Math.max(2.0, Math.min(v.desiredSpeed * 1.05, v.speed + accels[i] * dt));
        v.s = ((v.s + dir * v.speed * dt) % loopLength + loopLength) % loopLength;
        v.wheelAngle += (v.speed * dt) / 0.36;

        // Smooth cubic lane change lateral easing
        if (v.laneBlend < 1) {
          const prevLat = v.lateralOffset;
          v.laneBlend = Math.min(1, v.laneBlend + dt / 2.4);
          const e = v.laneBlend * v.laneBlend * (3 - 2 * v.laneBlend);
          v.lateralOffset = LANE_OFFSETS[v.lane] + (LANE_OFFSETS[v.targetLane] - LANE_OFFSETS[v.lane]) * e;
          const dLat = (v.lateralOffset - prevLat) / Math.max(0.001, v.speed * dt);
          v.steerYaw = Math.max(-0.14, Math.min(0.14, dLat));
          if (v.laneBlend >= 1) {
            v.lane = v.targetLane;
            v.steerYaw = 0;
          }
        } else {
          v.steerYaw *= 0.9;
        }
      }
    },
  };
}

export interface TrafficRig {
  group: THREE.Group;
  sim: TrafficSim;
  heroSuv: THREE.Group;
  lidarPod: THREE.Mesh;
  lidarWorldPos: THREE.Vector3;
  heroTangent: THREE.Vector3;
  update: (dt: number, elapsed: number) => void;
  dispose: () => void;
}

function buildTelemetryScreenTexture(mats: MaterialRegistry): {
  texture: THREE.CanvasTexture;
  redraw: (t: number) => void;
} {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 144;
  const ctx = c.getContext("2d");
  const texture = new THREE.CanvasTexture(c);
  texture.colorSpace = THREE.SRGBColorSpace;
  mats.track(texture);

  const redraw = (t: number) => {
    if (!ctx) return;
    ctx.fillStyle = "#161E29";
    ctx.fillRect(0, 0, 256, 144);
    ctx.strokeStyle = "rgba(127,174,195,0.22)";
    ctx.lineWidth = 1;
    for (let x = 20; x < 256; x += 28) {
      ctx.beginPath(); ctx.moveTo(x, 18); ctx.lineTo(x, 114); ctx.stroke();
    }
    for (let y = 24; y < 120; y += 22) {
      ctx.beginPath(); ctx.moveTo(12, y); ctx.lineTo(244, y); ctx.stroke();
    }
    // Animated intensity return waveform
    ctx.strokeStyle = "#62C2DA";
    ctx.lineWidth = 2.4;
    ctx.beginPath();
    for (let x = 12; x <= 244; x += 4) {
      const peak = Math.exp(-Math.pow((x - (110 + Math.sin(t * 1.4) * 58)) / 12, 2)) * 52;
      const y = 96 - Math.sin(x * 0.08 + t * 2.5) * 6 - peak;
      if (x === 12) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    ctx.stroke();
    ctx.fillStyle = "#E85222";
    ctx.fillRect(14, 122, 10, 10);
    ctx.fillStyle = "#EFEAD9";
    ctx.font = "bold 12px monospace";
    ctx.fillText("LIDAR LOCK  255 RAW  Hc 2.24m", 32, 131);
    texture.needsUpdate = true;
  };
  redraw(0);
  return { texture, redraw };
}

export function createTrafficRig(world: RoadWorld, mats: MaterialRegistry): TrafficRig {
  const group = new THREE.Group();
  const sim = createTrafficSim(world.loopLength, 202701);
  const geos: THREE.BufferGeometry[] = [];
  const g = <T extends THREE.BufferGeometry>(geo: T): T => { geos.push(geo); return geo; };

  const wheelGeo = g(new THREE.CylinderGeometry(0.36, 0.36, 0.24, 10));
  wheelGeo.rotateZ(Math.PI / 2);
  const wheelMat = mats.toon(PALETTE.wheelDark);
  const glassMat = mats.toon(PALETTE.glassTint, { transparent: true, opacity: 0.72 });
  const shadowGeo = g(new THREE.PlaneGeometry(1, 1));
  shadowGeo.rotateX(-Math.PI / 2);
  const shadowMat = mats.basic(0x28303d, { transparent: true, opacity: 0.34, depthWrite: false });

  const meshes: THREE.Group[] = [];
  const wheelSets: THREE.Mesh[][] = [];
  let heroSuv = new THREE.Group();
  let lidarPod = new THREE.Mesh();
  const screen = buildTelemetryScreenTexture(mats);
  let lastScreenDraw = -1;

  for (const v of sim.vehicles) {
    const vg = new THREE.Group();
    const wheels: THREE.Mesh[] = [];

    const addWheels = (wx: number, zs: number[]) => {
      for (const wz of zs) {
        for (const s of [-1, 1]) {
          const w = new THREE.Mesh(wheelGeo, wheelMat);
          w.position.set(s * wx, 0.36, wz);
          vg.add(w);
          wheels.push(w);
        }
      }
    };

    const addShadow = (sw: number, sl: number) => {
      const sh = new THREE.Mesh(shadowGeo, shadowMat);
      sh.position.y = 0.05;
      sh.scale.set(sw, 1, sl);
      vg.add(sh);
    };

    if (v.kind === "survey_suv") {
      // Crisp white RetroScan Mobile LiDAR Survey SUV with open rear frame for Shot 3 cabin entry
      addShadow(2.55, 5.4);
      const bodyMat = mats.toon(PALETTE.suvWhite);
      const darkMat = mats.toon(PALETTE.cabinDark);
      const stripeMat = mats.basic(PALETTE.vermilion);

      // Lower chassis
      const lower = new THREE.Mesh(g(new THREE.BoxGeometry(2.05, 0.78, 4.8)), bodyMat);
      lower.position.set(0, 0.76, 0);
      vg.add(lower);

      // Vermilion editorial stripe along both sides
      const stripe = new THREE.Mesh(g(new THREE.BoxGeometry(2.1, 0.14, 4.55)), stripeMat);
      stripe.position.set(0, 0.78, 0.02);
      vg.add(stripe);

      // Hood slope
      const hood = new THREE.Mesh(g(new THREE.BoxGeometry(1.96, 0.34, 1.38)), bodyMat);
      hood.position.set(0, 1.18, 1.62);
      vg.add(hood);

      // Pillars & roof rails (open rear tailgate and panoramic roof opening so Shot 3 looks cleanly forward)
      for (const sx of [-0.94, 0.94]) {
        const rearPillar = new THREE.Mesh(g(new THREE.BoxGeometry(0.14, 0.88, 0.16)), bodyMat);
        rearPillar.position.set(sx, 1.56, -2.18);
        vg.add(rearPillar);
        const midPillar = new THREE.Mesh(g(new THREE.BoxGeometry(0.12, 0.88, 0.14)), darkMat);
        midPillar.position.set(sx, 1.56, -0.35);
        vg.add(midPillar);
        const frontPillar = new THREE.Mesh(g(new THREE.BoxGeometry(0.12, 0.96, 0.14)), bodyMat);
        frontPillar.position.set(sx, 1.54, 1.05);
        frontPillar.rotation.x = -0.32;
        vg.add(frontPillar);
        const roofRail = new THREE.Mesh(g(new THREE.BoxGeometry(0.12, 0.1, 3.2)), darkMat);
        roofRail.position.set(sx, 2.02, -0.58);
        vg.add(roofRail);
      }

      // Roof front header & crossbars supporting the exterior LiDAR pod
      const roofFront = new THREE.Mesh(g(new THREE.BoxGeometry(1.96, 0.10, 0.30)), bodyMat);
      roofFront.position.set(0, 2.02, 0.96);
      vg.add(roofFront);
      const rearCross = new THREE.Mesh(g(new THREE.BoxGeometry(2.0, 0.08, 0.12)), darkMat);
      rearCross.position.set(0, 2.1, 0.15);
      vg.add(rearCross);
      const frontCross = new THREE.Mesh(g(new THREE.BoxGeometry(2.0, 0.08, 0.12)), darkMat);
      frontCross.position.set(0, 2.1, 0.78);
      vg.add(frontCross);

      // Matte interior seats + right-hand-drive steering hint + acquisition console screen
      const dash = new THREE.Mesh(g(new THREE.BoxGeometry(1.72, 0.42, 0.55)), darkMat);
      dash.position.set(0, 1.15, 0.95);
      vg.add(dash);
      for (const sx of [-0.46, 0.46]) {
        const seat = new THREE.Mesh(g(new THREE.BoxGeometry(0.56, 0.72, 0.22)), darkMat);
        seat.position.set(sx, 1.24, 0.05);
        vg.add(seat);
      }
      const rack = new THREE.Mesh(g(new THREE.BoxGeometry(0.86, 0.52, 0.55)), darkMat);
      rack.position.set(0, 1.02, -1.05);
      vg.add(rack);
      const screenMesh = new THREE.Mesh(
        g(new THREE.PlaneGeometry(0.76, 0.42)),
        mats.track(new THREE.MeshBasicMaterial({ map: screen.texture }))
      );
      screenMesh.position.set(0, 1.48, -0.96);
      screenMesh.rotation.y = Math.PI; // Faces rear camera in Shot 3!
      vg.add(screenMesh);

      // Exterior roof-mounted cylindrical LiDAR Scanner Pod on short pedestal above crossbars
      const pedestal = new THREE.Mesh(
        g(new THREE.CylinderGeometry(0.08, 0.11, 0.24, 10)),
        darkMat
      );
      pedestal.position.set(0, 2.16, 0.45);
      vg.add(pedestal);
      const podGeo = g(new THREE.CylinderGeometry(0.24, 0.26, 0.42, 16));
      podGeo.rotateX(Math.PI * 0.5);
      lidarPod = new THREE.Mesh(podGeo, mats.toon(PALETTE.lidarBody));
      lidarPod.position.set(0, 2.34, 0.45);
      lidarPod.rotation.x = 0.52;
      const lensRing = new THREE.Mesh(
        g(new THREE.CylinderGeometry(0.245, 0.245, 0.08, 16)),
        mats.basic(PALETTE.lidarRing)
      );
      lensRing.rotation.x = Math.PI * 0.5;
      lidarPod.add(lensRing);
      vg.add(lidarPod);

      addWheels(1.02, [-1.45, 1.45]);
      heroSuv = vg;
    } else if (v.kind === "cargo_truck") {
      addShadow(2.75, 9.0);
      const box = new THREE.Mesh(g(new THREE.BoxGeometry(2.38, 2.45, 6.2)), mats.toon(v.color));
      box.position.set(0, 2.02, -1.05);
      vg.add(box);
      const cab = new THREE.Mesh(g(new THREE.BoxGeometry(2.26, 1.85, 2.1)), mats.toon(PALETTE.suvWhite));
      cab.position.set(0, 1.56, 3.05);
      vg.add(cab);
      const windshield = new THREE.Mesh(g(new THREE.BoxGeometry(2.02, 0.72, 0.14)), glassMat);
      windshield.position.set(0, 1.88, 4.06);
      vg.add(windshield);
      addWheels(1.16, [-2.7, -1.4, 2.8]);
    } else if (v.kind === "express_bus") {
      addShadow(2.85, 10.6);
      const body = new THREE.Mesh(g(new THREE.BoxGeometry(2.45, 2.55, 10.0)), mats.toon(PALETTE.concrete));
      body.position.set(0, 1.85, 0);
      vg.add(body);
      const band = new THREE.Mesh(g(new THREE.BoxGeometry(2.5, 0.65, 9.95)), glassMat);
      band.position.set(0, 2.15, 0);
      vg.add(band);
      const stripe = new THREE.Mesh(g(new THREE.BoxGeometry(2.49, 0.24, 10.0)), mats.basic(PALETTE.terracotta));
      stripe.position.set(0, 1.25, 0);
      vg.add(stripe);
      addWheels(1.2, [-3.3, 3.1]);
    } else {
      // Sedan or hatchback
      const len = v.kind === "sedan" ? 4.5 : 3.9;
      addShadow(2.25, len + 0.45);
      const base = new THREE.Mesh(g(new THREE.BoxGeometry(1.86, 0.64, len)), mats.toon(v.color));
      base.position.set(0, 0.66, 0);
      vg.add(base);
      const cabin = new THREE.Mesh(g(new THREE.BoxGeometry(1.66, 0.56, len * 0.52)), mats.toon(v.color));
      cabin.position.set(0, 1.24, -0.15);
      vg.add(cabin);
      const glass = new THREE.Mesh(g(new THREE.BoxGeometry(1.7, 0.44, len * 0.46)), glassMat);
      glass.position.set(0, 1.22, -0.15);
      vg.add(glass);
      addWheels(0.94, [-len * 0.3, len * 0.3]);
    }

    meshes.push(vg);
    wheelSets.push(wheels);
    group.add(vg);
  }

  const pos = new THREE.Vector3();
  const tan = new THREE.Vector3();
  const right = new THREE.Vector3();
  const heroTangent = new THREE.Vector3(0, 0, -1);
  const lidarWorldPos = new THREE.Vector3();

  const syncMeshes = (elapsed: number) => {
    for (let i = 0; i < sim.vehicles.length; i++) {
      const v = sim.vehicles[i];
      const u = v.s / sim.loopLength;
      world.getFrame(u, pos, tan, right);
      const dir = v.lane < 2 ? 1 : -1;
      const heave = Math.sin(elapsed * 4.2 + v.id * 1.9) * 0.018;

      const m = meshes[i];
      m.position.set(pos.x + right.x * v.lateralOffset, pos.y + heave, pos.z + right.z * v.lateralOffset);
      const yaw = Math.atan2(tan.x * dir, tan.z * dir) + v.steerYaw * dir;
      const pitch = -Math.asin(Math.max(-0.2, Math.min(0.2, tan.y * dir)));
      m.rotation.set(pitch, yaw, 0);

      for (const w of wheelSets[i]) {
        w.rotation.x = v.wheelAngle;
      }

      if (i === 0) {
        heroTangent.copy(tan).normalize();
        lidarPod.rotation.y = elapsed * 6.5;
        lidarPod.getWorldPosition(lidarWorldPos);
      }
    }
    // Redraw animated telemetry display at ~12 Hz (crisp, zero GC overhead)
    if (elapsed - lastScreenDraw > 0.083) {
      screen.redraw(elapsed);
      lastScreenDraw = elapsed;
    }
  };

  syncMeshes(0);

  return {
    group,
    sim,
    heroSuv,
    lidarPod,
    lidarWorldPos,
    heroTangent,
    update(dt: number, elapsed: number) {
      sim.step(dt);
      syncMeshes(elapsed);
    },
    dispose() {
      geos.forEach((geo) => geo.dispose());
    },
  };
}
