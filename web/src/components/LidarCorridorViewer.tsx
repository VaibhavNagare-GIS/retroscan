import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RotateCcw } from "lucide-react";
import { loadCorridorCrop } from "../lib/dataCache";
import type { CorridorCropData } from "../lib/types";

type ColorMode = "semantic" | "intensity";

interface LidarCorridorViewerProps {
  selectedSignId: number | null;
  onSelectSign: (signId: number) => void;
}

const SEMANTIC_RGB: Record<number, [number, number, number]> = {
  11: [0.48, 0.54, 0.62], // Road slate
  12: [0.76, 0.74, 0.68], // Curb / sidewalk stone
  1: [0.85, 0.79, 0.67],  // Building sandstone
  6: [0.46, 0.66, 0.40],  // High vegetation olive-sage
  10: [0.58, 0.61, 0.66], // Pole steel
  14: [0.95, 0.34, 0.14], // Traffic sign vermilion
};

function intensityToRgb(v: number): [number, number, number] {
  const t = Math.max(0, Math.min(1, v / 255));
  if (t < 0.28) return [0.23, 0.43, 0.65];
  if (t < 0.60) return [0.16, 0.62, 0.56];
  if (t < 0.88) return [0.91, 0.77, 0.41];
  return [1.0, 0.95, 0.86];
}

export const LidarCorridorViewer: React.FC<LidarCorridorViewerProps> = ({
  selectedSignId,
  onSelectSign,
}) => {
  const hostRef = useRef<HTMLDivElement>(null);
  const [data, setData] = useState<CorridorCropData | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [colorMode, setColorMode] = useState<ColorMode>("semantic");
  const [showBoxes, setShowBoxes] = useState(true);

  const controlsRef = useRef<OrbitControls | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const ptsGeoRef = useRef<THREE.BufferGeometry | null>(null);
  const boxGroupRef = useRef<THREE.Group | null>(null);

  useEffect(() => {
    let alive = true;
    loadCorridorCrop()
      .then((d) => { if (alive) setData(d); })
      .catch((e: unknown) => { if (alive) setErr(e instanceof Error ? e.message : "Failed to load LiDAR crop"); });
    return () => { alive = false; };
  }, []);

  // Initialize Three.js viewer once data loads
  useEffect(() => {
    const host = hostRef.current;
    if (!host || !data) return;

    const w = host.clientWidth || 720;
    const h = host.clientHeight || 420;
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    renderer.setSize(w, h);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    host.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x181f2a);

    const camera = new THREE.PerspectiveCamera(48, w / Math.max(1, h), 0.2, 300);
    camera.position.set(-28, 16, 26);
    cameraRef.current = camera;

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.target.set(0, 2.2, 0);
    controls.maxDistance = 120;
    controls.minDistance = 4;
    controls.update();
    controlsRef.current = controls;

    // Single BufferGeometry draw call for all corridor points
    const geo = new THREE.BufferGeometry();
    const posArr = new Float32Array(data.positions);
    const colArr = new Float32Array(data.count * 3);
    geo.setAttribute("position", new THREE.BufferAttribute(posArr, 3));
    geo.setAttribute("color", new THREE.BufferAttribute(colArr, 3));
    ptsGeoRef.current = geo;

    const pMat = new THREE.PointsMaterial({
      size: 0.36,
      vertexColors: true,
      sizeAttenuation: true,
    });
    scene.add(new THREE.Points(geo, pMat));

    // Bounding boxes for the 5 real Zone3-1-3 signs
    const boxGroup = new THREE.Group();
    const boxGeos: THREE.BufferGeometry[] = [];
    const boxMats: THREE.Material[] = [];
    for (const s of data.signs) {
      const bg = new THREE.EdgesGeometry(new THREE.BoxGeometry(s.w, s.h, s.d));
      const bm = new THREE.LineBasicMaterial({ color: 0xe85222 });
      boxGeos.push(bg);
      boxMats.push(bm);
      const ls = new THREE.LineSegments(bg, bm);
      ls.position.set(s.x, s.z, -s.y);
      boxGroup.add(ls);
    }
    boxGroupRef.current = boxGroup;
    scene.add(boxGroup);

    const onResize = () => {
      const nw = host.clientWidth || 720;
      const nh = host.clientHeight || 420;
      camera.aspect = nw / Math.max(1, nh);
      camera.updateProjectionMatrix();
      renderer.setSize(nw, nh);
    };
    window.addEventListener("resize", onResize);

    let rafId = 0;
    let inView = true;
    const io = new IntersectionObserver((entries) => {
      inView = entries[0]?.isIntersecting ?? true;
    }, { threshold: 0.05 });
    io.observe(host);

    const animate = () => {
      rafId = requestAnimationFrame(animate);
      if (!inView) return;
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(rafId);
      io.disconnect();
      window.removeEventListener("resize", onResize);
      controls.dispose();
      geo.dispose();
      pMat.dispose();
      boxGeos.forEach((g) => g.dispose());
      boxMats.forEach((m) => m.dispose());
      renderer.dispose();
      if (renderer.domElement.parentNode === host) {
        host.removeChild(renderer.domElement);
      }
      ptsGeoRef.current = null;
      boxGroupRef.current = null;
    };
  }, [data]);

  // Update vertex colors instantly when mode switches (zero re-allocation)
  useEffect(() => {
    const geo = ptsGeoRef.current;
    if (!geo || !data) return;
    const attr = geo.getAttribute("color") as THREE.BufferAttribute;
    const arr = attr.array as Float32Array;
    for (let i = 0; i < data.count; i++) {
      const [r, g, b] =
        colorMode === "semantic"
          ? (SEMANTIC_RGB[data.classes[i]] ?? [0.65, 0.68, 0.72])
          : intensityToRgb(data.intensity[i]);
      arr[i * 3 + 0] = r;
      arr[i * 3 + 1] = g;
      arr[i * 3 + 2] = b;
    }
    attr.needsUpdate = true;
  }, [colorMode, data]);

  useEffect(() => {
    if (boxGroupRef.current) boxGroupRef.current.visible = showBoxes;
  }, [showBoxes]);

  const resetView = () => {
    if (!cameraRef.current || !controlsRef.current) return;
    cameraRef.current.position.set(-28, 16, 26);
    controlsRef.current.target.set(0, 2.2, 0);
    controlsRef.current.update();
  };

  const focusSign = (signId: number) => {
    onSelectSign(signId);
    const s = data?.signs.find((item) => item.id === signId);
    if (!s || !cameraRef.current || !controlsRef.current) return;
    controlsRef.current.target.set(s.x, s.z, -s.y);
    cameraRef.current.position.set(s.x - 6.5, s.z + 2.8, -s.y + 7.5);
    controlsRef.current.update();
  };

  return (
    <section id="lidar-data" className="below-fold-opt max-w-[1380px] mx-auto px-4 sm:px-8 py-14 border-t border-[rgba(30,36,46,0.11)]">
      <div className="flex flex-wrap items-end justify-between gap-4 mb-5">
        <div>
          <h2 className="font-heading font-medium text-[28px] sm:text-[34px] leading-[1.15] tracking-[-0.01em] text-[#1E242E]">
            Coloured LiDAR Corridor Slice
          </h2>
          <p className="text-[14px] text-[#4A5260] mt-1 max-w-[66ch]">
            Drag to orbit and zoom a ~60 m slice of YEG3D <span className="font-mono-code text-[13px]">Zone3-1-3</span> (CC BY 4.0) anchored to its 5 verified traffic signs. Click any sign ID to jump to the same sign on the 3D map below.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex items-center gap-1 p-1 rounded-[8px] bg-[#ECE9E1] border border-[rgba(30,36,46,0.11)]" role="group" aria-label="Point cloud color mode">
            <button type="button" className="rs-chip" aria-pressed={colorMode === "semantic"} onClick={() => setColorMode("semantic")}>
              Semantic RGB
            </button>
            <button type="button" className="rs-chip" aria-pressed={colorMode === "intensity"} onClick={() => setColorMode("intensity")}>
              Raw Intensity
            </button>
          </div>
          <button
            type="button"
            className="rs-btn rs-btn-secondary min-h-[40px] px-3 text-[13px]"
            aria-pressed={showBoxes}
            onClick={() => setShowBoxes((v) => !v)}
          >
            Boxes: {showBoxes ? "On" : "Off"}
          </button>
          <button
            type="button"
            className="rs-btn rs-btn-secondary min-h-[40px] px-3 text-[13px]"
            onClick={resetView}
            aria-label="Reset 3D camera view"
          >
            <RotateCcw size={14} strokeWidth={1.75} />
            Reset
          </button>
        </div>
      </div>

      <div className="editorial-card rounded-[14px] overflow-hidden">
        <div
          ref={hostRef}
          onContextMenu={(e) => e.preventDefault()}
          onDragStart={(e) => e.preventDefault()}
          className="relative w-full no-copy-media bg-[#181F2A]"
          style={{ height: "clamp(320px, 46vh, 460px)" }}
        >
          {err && (
            <div className="absolute inset-0 flex items-center justify-center p-6 text-center text-[#F7F5F0] text-[14px]">
              Unable to load corridor slice: {err}
            </div>
          )}
          {!data && !err && (
            <div className="absolute inset-0 flex items-center justify-center text-[#C8D8D6] text-[14px]">
              Loading corridor point cloud...
            </div>
          )}
          {colorMode === "semantic" ? (
            <div className="pointer-events-none absolute bottom-3 right-3 px-2.5 py-1.5 rounded-[6px] bg-[rgba(24,31,42,0.92)] border border-[rgba(247,245,240,0.18)] text-[11px] text-[#EFEAD9] flex flex-wrap items-center gap-x-2.5 gap-y-1">
              {[
                { label: "Sign", color: "#F25724" },
                { label: "Road", color: "#7A8A9E" },
                { label: "Curb", color: "#C2BDAD" },
                { label: "Building", color: "#D9C9AB" },
                { label: "Trees", color: "#75A866" },
                { label: "Pole", color: "#949CA8" },
              ].map((item) => (
                <span key={item.label} className="inline-flex items-center gap-1">
                  <span
                    className="inline-block w-2 h-2 rounded-full"
                    style={{ backgroundColor: item.color }}
                  />
                  {item.label}
                </span>
              ))}
            </div>
          ) : (
            <div className="pointer-events-none absolute bottom-3 right-3 px-2.5 py-1.5 rounded-[6px] bg-[rgba(24,31,42,0.92)] border border-[rgba(247,245,240,0.18)] text-[12px] text-[#EFEAD9] flex items-center gap-2">
              <span>0</span>
              <span
                style={{
                  display: "inline-block",
                  width: 84,
                  height: 8,
                  borderRadius: 2,
                  background: "linear-gradient(90deg, #3B6EA5 0%, #2A9D8F 44%, #E9C46A 78%, #FFF3E0 100%)",
                }}
              />
              <span>255</span>
            </div>
          )}
        </div>

        <div className="px-4 py-3 bg-[#FFFFFF] border-t border-[rgba(30,36,46,0.11)] flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[12px] text-[#5C6573] mr-1">Zone3-1-3 signs:</span>
            {data?.signs.map((s) => (
              <button
                key={s.id}
                type="button"
                className="rs-chip tabular text-[12px] min-h-[32px] px-2.5 border border-[rgba(30,36,46,0.11)]"
                aria-pressed={selectedSignId === s.id}
                onClick={() => focusSign(s.id)}
              >
                #{s.id}
              </button>
            ))}
          </div>
          <span className="text-[12px] text-[#5C6573]">
            {data?.source === "real_yeg3d_cc_by_4"
              ? `Real YEG3D PLY slice (${data.count.toLocaleString("en-US")} pts)`
              : "Illustrative geometry anchored to 5 real Zone3-1-3 sign records (swap with experiments/export_web_crops.py)"}
          </span>
        </div>
      </div>
    </section>
  );
};

export default LidarCorridorViewer;
