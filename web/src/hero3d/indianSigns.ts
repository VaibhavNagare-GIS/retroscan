import * as THREE from "three";
import { PALETTE, type MaterialRegistry } from "./toonMaterials";
import type { RoadWorld } from "./roadAndWorld";

export interface DetectedSignHandle {
  id: string;
  label: string;
  prob: number;
  rawMedian: number;
  worldAnchor: THREE.Vector3;
  bboxLines: THREE.LineSegments;
  bboxMat: THREE.LineBasicMaterial;
  returnPoints: THREE.Points;
  returnMat: THREE.PointsMaterial;
  normal: THREE.Vector3;
  u: number;
}

type RoadsideKind = "curve" | "mandatory" | "speed80" | "chevron";

interface SignTemplate {
  material: THREE.MeshBasicMaterial;
  plateGeo: THREE.BoxGeometry;
  boxGeo: THREE.EdgesGeometry;
  ptsGeo: THREE.BufferGeometry;
  w: number;
  h: number;
  height: number;
}

function makeCanvasTexture(
  w: number,
  h: number,
  draw: (ctx: CanvasRenderingContext2D, w: number, h: number) => void,
  mats: MaterialRegistry
): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d");
  if (ctx) draw(ctx, w, h);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  return mats.track(tex);
}

function createOverlayGeometries(
  w: number,
  h: number,
  zFront: number
): { boxGeo: THREE.EdgesGeometry; ptsGeo: THREE.BufferGeometry } {
  const pad = 0.2;
  const hw = w * 0.5 + pad;
  const hh = h * 0.5 + pad;
  const boxGeo = new THREE.EdgesGeometry(new THREE.BoxGeometry(hw * 2, hh * 2, 0.55));

  // Dense amber-ivory retroreflective LiDAR return points clustered onto the sign face
  const cols = Math.max(8, Math.round(w * 6));
  const rows = Math.max(6, Math.round(h * 6));
  const count = cols * rows;
  const pos = new Float32Array(count * 3);
  const colors = new Float32Array(count * 3);
  const colBright = new THREE.Color(0xfff1cc);
  const colAmber = new THREE.Color(0xe8a52c);
  let idx = 0;
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const fx = (c / Math.max(1, cols - 1) - 0.5) * w * 0.9;
      const fy = (r / Math.max(1, rows - 1) - 0.5) * h * 0.9;
      const jitterX = Math.sin(idx * 12.9898) * 0.04;
      const jitterY = Math.cos(idx * 78.233) * 0.04;
      pos[idx * 3 + 0] = fx + jitterX;
      pos[idx * 3 + 1] = fy + jitterY;
      pos[idx * 3 + 2] = zFront + 0.06;
      const mix = (r + c) % 3 === 0 ? colBright : colAmber;
      colors[idx * 3 + 0] = mix.r;
      colors[idx * 3 + 1] = mix.g;
      colors[idx * 3 + 2] = mix.b;
      idx++;
    }
  }
  const ptsGeo = new THREE.BufferGeometry();
  ptsGeo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  ptsGeo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  return { boxGeo, ptsGeo };
}

function createOverlayMeshes(
  boxGeo: THREE.EdgesGeometry,
  ptsGeo: THREE.BufferGeometry,
  mats: MaterialRegistry
): {
  bboxLines: THREE.LineSegments;
  bboxMat: THREE.LineBasicMaterial;
  returnPoints: THREE.Points;
  returnMat: THREE.PointsMaterial;
} {
  const bboxMat = mats.track(
    new THREE.LineBasicMaterial({ color: PALETTE.vermilion, transparent: true, opacity: 0.0 })
  );
  const bboxLines = new THREE.LineSegments(boxGeo, bboxMat);
  bboxLines.position.z = 0;

  const returnMat = mats.track(
    new THREE.PointsMaterial({
      size: 0.24,
      vertexColors: true,
      transparent: true,
      opacity: 0.0,
      sizeAttenuation: true,
      depthWrite: false,
    })
  );
  const returnPoints = new THREE.Points(ptsGeo, returnMat);
  return { bboxLines, bboxMat, returnPoints, returnMat };
}

function drawCurveWarning(ctx: CanvasRenderingContext2D, w: number, h: number) {
  ctx.clearRect(0, 0, w, h);
  ctx.beginPath();
  ctx.moveTo(w * 0.5, 16);
  ctx.lineTo(w - 18, h - 22);
  ctx.lineTo(18, h - 22);
  ctx.closePath();
  ctx.fillStyle = "#FFFFFF";
  ctx.fill();
  ctx.lineWidth = 24;
  ctx.lineJoin = "round";
  ctx.strokeStyle = "#D93E30";
  ctx.stroke();
  ctx.strokeStyle = "#1E242E";
  ctx.lineWidth = 22;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(w * 0.42, h * 0.72);
  ctx.lineTo(w * 0.42, h * 0.5);
  ctx.quadraticCurveTo(w * 0.42, h * 0.39, w * 0.56, h * 0.39);
  ctx.stroke();
  ctx.fillStyle = "#1E242E";
  ctx.beginPath();
  ctx.moveTo(w * 0.54, h * 0.29);
  ctx.lineTo(w * 0.67, h * 0.39);
  ctx.lineTo(w * 0.54, h * 0.49);
  ctx.closePath();
  ctx.fill();
}

function drawMandatoryAhead(ctx: CanvasRenderingContext2D, w: number, h: number) {
  ctx.clearRect(0, 0, w, h);
  ctx.beginPath();
  ctx.arc(w * 0.5, h * 0.5, 108, 0, Math.PI * 2);
  ctx.fillStyle = "#1F5D9E";
  ctx.fill();
  ctx.lineWidth = 10;
  ctx.strokeStyle = "#FFFFFF";
  ctx.stroke();
  ctx.strokeStyle = "#FFFFFF";
  ctx.lineWidth = 24;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(w * 0.34, h * 0.66);
  ctx.lineTo(w * 0.62, h * 0.38);
  ctx.stroke();
  ctx.fillStyle = "#FFFFFF";
  ctx.beginPath();
  ctx.moveTo(w * 0.66, h * 0.34);
  ctx.lineTo(w * 0.46, h * 0.35);
  ctx.lineTo(w * 0.65, h * 0.54);
  ctx.closePath();
  ctx.fill();
}

function drawSpeedLimit80(ctx: CanvasRenderingContext2D, w: number, h: number) {
  ctx.clearRect(0, 0, w, h);
  ctx.beginPath();
  ctx.arc(w * 0.5, h * 0.5, 108, 0, Math.PI * 2);
  ctx.fillStyle = "#FFFFFF";
  ctx.fill();
  ctx.lineWidth = 24;
  ctx.strokeStyle = "#D93E30";
  ctx.stroke();
  ctx.fillStyle = "#1E242E";
  ctx.font = "bold 104px sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("80", w * 0.5, h * 0.53);
}

function drawChevronMarker(ctx: CanvasRenderingContext2D, w: number, h: number) {
  ctx.fillStyle = "#1E242E";
  ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = "#E3AE3D";
  ctx.beginPath();
  ctx.moveTo(42, 0);
  ctx.lineTo(138, 0);
  ctx.lineTo(222, h * 0.5);
  ctx.lineTo(138, h);
  ctx.lineTo(42, h);
  ctx.lineTo(126, h * 0.5);
  ctx.closePath();
  ctx.fill();
}

export function createIndianSigns(world: RoadWorld, mats: MaterialRegistry): {
  group: THREE.Group;
  handles: DetectedSignHandle[];
  dispose: () => void;
} {
  const group = new THREE.Group();
  const geos: THREE.BufferGeometry[] = [];
  const handles: DetectedSignHandle[] = [];
  const pos = new THREE.Vector3();
  const tan = new THREE.Vector3();
  const right = new THREE.Vector3();

  const placeAt = (obj: THREE.Object3D, u: number, laneX: number, yOff = 0) => {
    world.getFrame(u, pos, tan, right);
    obj.position.set(pos.x + right.x * laneX, pos.y + yOff, pos.z + right.z * laneX);
    // Face oncoming left-hand traffic (-tan direction)
    obj.rotation.set(0, Math.atan2(-tan.x, -tan.z), 0);
  };

  // Shared gantry geometries & material (legs at -9.8 m outside curb and 0.0 m on median)
  const gantrySpan = 9.8;
  const gantryLaneX = -4.9;
  const boardW = 7.8;
  const boardH = 2.4;
  const legGeo = new THREE.CylinderGeometry(0.24, 0.28, 8.2, 6);
  const trussGeo = new THREE.BoxGeometry(gantrySpan, 0.42, 0.42);
  const boardGeo = new THREE.BoxGeometry(boardW, boardH, 0.18);
  const gantryOverlayGeo = createOverlayGeometries(boardW, boardH, 0.14);
  geos.push(legGeo, trussGeo, boardGeo, gantryOverlayGeo.boxGeo, gantryOverlayGeo.ptsGeo);
  const legMat = mats.toon(PALETTE.guardrail);

  const addGantry = (
    u: number,
    title: string,
    subtitle: string,
    routeCode: string,
    id: string,
    prob: number
  ) => {
    const gantry = new THREE.Group();
    for (const sx of [-gantrySpan * 0.5, gantrySpan * 0.5]) {
      const leg = new THREE.Mesh(legGeo, legMat);
      leg.position.set(sx, 4.1, 0);
      gantry.add(leg);
    }
    const bar = new THREE.Mesh(trussGeo, legMat);
    bar.position.set(0, 7.6, 0);
    gantry.add(bar);

    const gantryTex = makeCanvasTexture(
      512,
      160,
      (ctx, w, h) => {
        ctx.fillStyle = "#1F7A54";
        ctx.fillRect(0, 0, w, h);
        ctx.strokeStyle = "#FFFFFF";
        ctx.lineWidth = 8;
        ctx.strokeRect(10, 10, w - 20, h - 20);
        ctx.fillStyle = "#E3AE3D";
        ctx.fillRect(w - 118, 52, 88, 56);
        ctx.strokeStyle = "#1E242E";
        ctx.lineWidth = 3;
        ctx.strokeRect(w - 118, 52, 88, 56);
        ctx.fillStyle = "#1E242E";
        ctx.font = "bold 24px sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(routeCode, w - 74, 89, 80);

        ctx.fillStyle = "#FFFFFF";
        ctx.textAlign = "left";
        ctx.font = "bold 36px sans-serif";
        ctx.fillText(title, 32, 78, w - 168);
        ctx.font = "600 22px sans-serif";
        ctx.fillStyle = "#E9F5EE";
        ctx.fillText(subtitle, 32, 122, w - 168);
      },
      mats
    );
    const boardMat = mats.track(new THREE.MeshToonMaterial({ map: gantryTex, gradientMap: mats.ramp }));
    const board = new THREE.Mesh(boardGeo, boardMat);
    board.position.set(0, 7.6, 0.25);
    gantry.add(board);

    const ov = createOverlayMeshes(gantryOverlayGeo.boxGeo, gantryOverlayGeo.ptsGeo, mats);
    board.add(ov.bboxLines, ov.returnPoints);

    placeAt(gantry, u, gantryLaneX, 0);
    group.add(gantry);

    world.getFrame(u, pos, tan, right);
    handles.push({
      id,
      label: `${routeCode} Gantry`,
      prob,
      rawMedian: 255,
      worldAnchor: new THREE.Vector3(pos.x + right.x * gantryLaneX, pos.y + 7.6, pos.z + right.z * gantryLaneX),
      bboxLines: ov.bboxLines,
      bboxMat: ov.bboxMat,
      returnPoints: ov.returnPoints,
      returnMat: ov.returnMat,
      normal: tan.clone().negate(),
      u,
    });
  };

  // Three Highway Green NH-48 overhead gantries distributed across the expressway loop
  addGantry(0.088, "PUNE / MUMBAI", "↑ STRAIGHT 120 km", "NH-48", "NH48-G1", 0.98);
  addGantry(0.420, "SATARA / KOLHAPUR", "↑ EXPRESSWAY 95 km", "NH-48", "NH48-G2", 0.97);
  addGantry(0.745, "TOLL PLAZA 2 km", "↑ KEEP LEFT FOR FASTAG", "NH-48", "NH48-G3", 0.96);

  // Cached striped post texture and material reused across all 12 roadside signs
  const postTex = makeCanvasTexture(
    32,
    128,
    (ctx, w, h) => {
      for (let i = 0; i < 8; i++) {
        ctx.fillStyle = i % 2 === 0 ? "#F3F0E8" : "#262C36";
        ctx.fillRect(0, (i * h) / 8, w, h / 8 + 1);
      }
    },
    mats
  );
  const postMat = mats.track(new THREE.MeshToonMaterial({ map: postTex, gradientMap: mats.ramp }));
  const postGeoByHeight = new Map<number, THREE.CylinderGeometry>();
  const getPostGeo = (height: number): THREE.CylinderGeometry => {
    let g = postGeoByHeight.get(height);
    if (!g) {
      g = new THREE.CylinderGeometry(0.11, 0.12, height, 6);
      postGeoByHeight.set(height, g);
      geos.push(g);
    }
    return g;
  };

  // Cached roadside IRC:67 sign textures, materials, and overlay geometries (one per sign kind)
  const makeTemplate = (
    w: number,
    h: number,
    height: number,
    drawFn: (ctx: CanvasRenderingContext2D, w: number, h: number) => void
  ): SignTemplate => {
    const tex = makeCanvasTexture(256, 256, drawFn, mats);
    const material = mats.track(new THREE.MeshBasicMaterial({ map: tex, transparent: true }));
    const plateGeo = new THREE.BoxGeometry(w, h, 0.12);
    const { boxGeo, ptsGeo } = createOverlayGeometries(w, h, 0.08);
    geos.push(plateGeo, boxGeo, ptsGeo);
    return { material, plateGeo, boxGeo, ptsGeo, w, h, height };
  };

  const templates: Record<RoadsideKind, SignTemplate> = {
    curve: makeTemplate(2.2, 2.1, 3.5, drawCurveWarning),
    mandatory: makeTemplate(1.85, 1.85, 3.2, drawMandatoryAhead),
    speed80: makeTemplate(1.9, 1.9, 3.4, drawSpeedLimit80),
    chevron: makeTemplate(1.6, 2.0, 2.6, drawChevronMarker),
  };

  const addRoadsideSign = (
    u: number,
    laneX: number,
    id: string,
    label: string,
    prob: number,
    rawMedian: number,
    kind: RoadsideKind
  ) => {
    const tpl = templates[kind];
    const signGroup = new THREE.Group();

    const post = new THREE.Mesh(getPostGeo(tpl.height), postMat);
    post.position.y = tpl.height * 0.5;
    signGroup.add(post);

    const plate = new THREE.Mesh(tpl.plateGeo, tpl.material);
    plate.position.set(0, tpl.height + tpl.h * 0.28, 0.08);
    signGroup.add(plate);

    const ov = createOverlayMeshes(tpl.boxGeo, tpl.ptsGeo, mats);
    plate.add(ov.bboxLines, ov.returnPoints);

    placeAt(signGroup, u, laneX, 0);
    group.add(signGroup);

    world.getFrame(u, pos, tan, right);
    handles.push({
      id,
      label,
      prob,
      rawMedian,
      worldAnchor: new THREE.Vector3(pos.x + right.x * laneX, pos.y + tpl.height + tpl.h * 0.28, pos.z + right.z * laneX),
      bboxLines: ov.bboxLines,
      bboxMat: ov.bboxMat,
      returnPoints: ov.returnPoints,
      returnMat: ov.returnMat,
      normal: tan.clone().negate(),
      u,
    });
  };

  // Twelve roadside IRC:67 signs spaced evenly across the entire expressway loop
  const roadsideDefs: Array<{
    u: number;
    laneX: number;
    id: string;
    label: string;
    prob: number;
    rawMedian: number;
    kind: RoadsideKind;
  }> = [
    { u: 0.055, laneX: -9.2, id: "NH48-S01", label: "Curve Warning", prob: 0.99, rawMedian: 255, kind: "curve" },
    { u: 0.130, laneX: -9.3, id: "NH48-S02", label: "Mandatory Ahead", prob: 0.97, rawMedian: 255, kind: "mandatory" },
    { u: 0.205, laneX: -9.2, id: "NH48-S03", label: "Speed Limit 80", prob: 0.96, rawMedian: 255, kind: "speed80" },
    { u: 0.285, laneX: -9.2, id: "NH48-S04", label: "Chevron Marker", prob: 0.88, rawMedian: 184, kind: "chevron" },
    { u: 0.355, laneX: -9.2, id: "NH48-S05", label: "Curve Warning", prob: 0.95, rawMedian: 255, kind: "curve" },
    { u: 0.475, laneX: -9.3, id: "NH48-S06", label: "Mandatory Ahead", prob: 0.96, rawMedian: 255, kind: "mandatory" },
    { u: 0.545, laneX: -9.2, id: "NH48-S07", label: "Speed Limit 80", prob: 0.94, rawMedian: 251, kind: "speed80" },
    { u: 0.620, laneX: -9.2, id: "NH48-S08", label: "Chevron Marker", prob: 0.85, rawMedian: 182, kind: "chevron" },
    { u: 0.695, laneX: -9.2, id: "NH48-S09", label: "Curve Warning", prob: 0.97, rawMedian: 255, kind: "curve" },
    { u: 0.805, laneX: -9.3, id: "NH48-S10", label: "Mandatory Ahead", prob: 0.95, rawMedian: 248, kind: "mandatory" },
    { u: 0.880, laneX: -9.2, id: "NH48-S11", label: "Speed Limit 80", prob: 0.98, rawMedian: 255, kind: "speed80" },
    { u: 0.950, laneX: -9.2, id: "NH48-S12", label: "Chevron Marker", prob: 0.86, rawMedian: 179, kind: "chevron" },
  ];

  for (const s of roadsideDefs) {
    addRoadsideSign(s.u, s.laneX, s.id, s.label, s.prob, s.rawMedian, s.kind);
  }

  return {
    group,
    handles,
    dispose() {
      geos.forEach((g) => g.dispose());
    },
  };
}
