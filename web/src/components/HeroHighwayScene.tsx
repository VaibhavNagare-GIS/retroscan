import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import gsap from "gsap";
import { Pause, Play } from "lucide-react";
import { RetroScanLogo } from "./RetroScanLogo";
import { createMaterialRegistry, PALETTE } from "../hero3d/toonMaterials";
import { createRoadWorld } from "../hero3d/roadAndWorld";
import { createIndianSigns } from "../hero3d/indianSigns";
import { createTrafficRig } from "../hero3d/trafficPhysics";
import { createLidarScanRig } from "../hero3d/lidarScanEffect";

interface HudTag {
  id: string;
  label: string;
  prob: number;
  rawMedian: number;
  rangeM: number;
  x: number;
  y: number;
  opacity: number;
}

const SHOT_LABELS = [
  { id: 0, code: "01", name: "Viaduct" },
  { id: 1, code: "02", name: "Gantry" },
  { id: 2, code: "03", name: "LiDAR Scan" },
] as const;

export const HeroHighwayScene: React.FC = () => {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [webglReady, setWebglReady] = useState(false);
  const [webglFailed, setWebglFailed] = useState(false);
  const [playing, setPlaying] = useState(true);
  const [activeShot, setActiveShot] = useState<number>(0);
  const [hudTags, setHudTags] = useState<HudTag[]>([]);

  const tlRef = useRef<gsap.core.Timeline | null>(null);
  const playingRef = useRef(true);
  const reducedMotionRef = useRef(false);

  useEffect(() => {
    playingRef.current = playing;
    if (tlRef.current) {
      if (playing && !reducedMotionRef.current) tlRef.current.play();
      else tlRef.current.pause();
    }
  }, [playing]);

  const jumpToShot = (shotIdx: number) => {
    setActiveShot(shotIdx);
    const tl = tlRef.current;
    if (!tl) return;
    const labels = ["shot1", "shot2", "shot3"];
    tl.seek(labels[shotIdx] ?? "shot1", false);
    if (playingRef.current && !reducedMotionRef.current) tl.play();
  };

  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;

    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    reducedMotionRef.current = prefersReduced;
    if (prefersReduced) {
      setPlaying(false);
      playingRef.current = false;
    }

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        canvas,
        antialias: true,
        powerPreference: "high-performance",
      });
    } catch {
      setWebglFailed(true);
      return;
    }

    const w0 = container.clientWidth || window.innerWidth;
    const h0 = container.clientHeight || Math.min(window.innerHeight, 760);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    renderer.setSize(w0, h0, false);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.NoToneMapping; // Keep flat gouache colors accurate

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(PALETTE.skyMid);
    scene.fog = new THREE.Fog(PALETTE.fog, 125, 320);

    const camera = new THREE.PerspectiveCamera(46, w0 / Math.max(1, h0), 0.25, 520);

    // Crisp sunlit daylight lighting (warm sun + cool sky hemisphere)
    const hemi = new THREE.HemisphereLight(0xf7f5ec, 0x6f7c6e, 0.92);
    scene.add(hemi);
    const sun = new THREE.DirectionalLight(0xfff5e1, 1.38);
    sun.position.set(60, 95, 50);
    scene.add(sun);
    const rim = new THREE.DirectionalLight(0x95bdd0, 0.45);
    rim.position.set(-60, 35, -70);
    scene.add(rim);

    const mats = createMaterialRegistry();
    const world = createRoadWorld(mats);
    scene.add(world.group);
    const signs = createIndianSigns(world, mats);
    scene.add(signs.group);
    const traffic = createTrafficRig(world, mats);
    scene.add(traffic.group);
    const scanRig = createLidarScanRig(signs.handles, mats);
    scene.add(scanRig.group);

    // GSAP camera rig offsets relative to the moving Survey SUV
    const rig = {
      camBehind: 28,
      camRight: -22,
      camHeight: 15.5,
      lookAhead: 24,
      lookRight: 2.5,
      lookHeight: 2.2,
      fov: 46,
      scanBoost: 0.14,
    };

    const tl = gsap.timeline({ repeat: -1, paused: prefersReduced });
    tl.addLabel("shot1", 0)
      .to(rig, {
        camBehind: 26, camRight: -20, camHeight: 14.5,
        lookAhead: 28, lookRight: 2.0, lookHeight: 2.3,
        fov: 45, scanBoost: 0.22,
        duration: 6.5, ease: "sine.inOut",
        onStart: () => setActiveShot(0),
      })
      .addLabel("shot2", 6.5)
      .to(rig, {
        camBehind: 9.5, camRight: -7.5, camHeight: 3.3,
        lookAhead: 26, lookRight: -2.8, lookHeight: 3.4,
        fov: 49, scanBoost: 0.38,
        duration: 4.8, ease: "power2.inOut",
        onStart: () => setActiveShot(1),
      })
      .addLabel("shot3", 11.3)
      // Beat 3a: glide inside open rear hatch past telemetry console toward road ahead
      .to(rig, {
        camBehind: 2.15, camRight: 0.0, camHeight: 1.70,
        lookAhead: 26.0, lookRight: -1.6, lookHeight: 2.10,
        fov: 56, scanBoost: 0.85,
        duration: 2.0, ease: "power2.inOut",
        onStart: () => setActiveShot(2),
      })
      // Beat 3b: crane over rear roof edge showing spinning roof LiDAR pod scanning signs
      .to(rig, {
        camBehind: 2.55, camRight: -0.10, camHeight: 2.58,
        lookAhead: 32.0, lookRight: -2.0, lookHeight: 2.40,
        fov: 55, scanBoost: 1.0,
        duration: 5.5, ease: "sine.inOut",
      })
      // Smooth pull-back ascent returning to Shot 1 coordinates
      .to(rig, {
        camBehind: 28, camRight: -22, camHeight: 15.5,
        lookAhead: 24, lookRight: 2.5, lookHeight: 2.2,
        fov: 46, scanBoost: 0.14,
        duration: 3.4, ease: "power2.inOut",
      });

    tlRef.current = tl;
    if (!prefersReduced) tl.play();

    // Pause animation when scrolled offscreen or tab hidden to protect 2 GB laptop GPU
    let inView = true;
    let tabVisible = !document.hidden;
    const io = new IntersectionObserver(
      (entries) => { inView = entries[0]?.isIntersecting ?? true; },
      { threshold: 0.05 }
    );
    io.observe(container);
    const onVis = () => { tabVisible = !document.hidden; };
    document.addEventListener("visibilitychange", onVis);

    const onResize = () => {
      const nw = container.clientWidth || window.innerWidth;
      const nh = container.clientHeight || Math.min(window.innerHeight, 760);
      camera.aspect = nw / Math.max(1, nh);
      camera.updateProjectionMatrix();
      renderer.setSize(nw, nh, false);
    };
    window.addEventListener("resize", onResize);

    // FPS governor (scales distant tree instances down on low-tier GPUs)
    let frameTimes: number[] = [];
    let foliageScale = 1.0;

    const up = new THREE.Vector3(0, 1, 0);
    const suvRight = new THREE.Vector3();
    const targetPos = new THREE.Vector3();
    const proj = new THREE.Vector3();
    const clock = new THREE.Clock();
    let elapsed = 0;
    let rafId = 0;
    let firstFrame = true;
    let lastHudUpdate = -1;

    const animate = () => {
      rafId = requestAnimationFrame(animate);
      const dt = Math.min(clock.getDelta(), 0.05);
      if (!inView || !tabVisible) return;

      if (playingRef.current && !prefersReduced) {
        elapsed += dt;
        traffic.update(dt, elapsed);
      } else if (firstFrame) {
        traffic.update(0, 0);
      }

      // Compute camera in Survey SUV moving frame
      const hero = traffic.heroSuv.position;
      const fwd = traffic.heroTangent;
      suvRight.crossVectors(fwd, up).normalize();

      camera.position.set(
        hero.x - fwd.x * rig.camBehind + suvRight.x * rig.camRight,
        hero.y + rig.camHeight,
        hero.z - fwd.z * rig.camBehind + suvRight.z * rig.camRight
      );
      targetPos.set(
        hero.x + fwd.x * rig.lookAhead + suvRight.x * rig.lookRight,
        hero.y + rig.lookHeight,
        hero.z + fwd.z * rig.lookAhead + suvRight.z * rig.lookRight
      );
      if (Math.abs(camera.fov - rig.fov) > 0.05) {
        camera.fov = rig.fov;
        camera.updateProjectionMatrix();
      }
      camera.lookAt(targetPos);

      const active = scanRig.update(elapsed, traffic.lidarWorldPos, fwd, rig.scanBoost);
      renderer.render(scene, camera);

      if (firstFrame) {
        firstFrame = false;
        setWebglReady(true);
      }

      // Rolling frame-time governor protecting laptop GPU
      if (dt > 0.001) {
        frameTimes.push(dt * 1000);
        if (frameTimes.length >= 30) {
          const avg = frameTimes.reduce((a, b) => a + b, 0) / frameTimes.length;
          frameTimes = [];
          if (avg > 24 && foliageScale > 0.35) {
            foliageScale = Math.max(0.35, foliageScale - 0.2);
            world.setFoliageScale(foliageScale);
          }
        }
      }

      // Update projected HTML detection callouts at ~15 Hz with vertical de-overlap
      if (elapsed - lastHudUpdate > 0.066 || firstFrame) {
        lastHudUpdate = elapsed;
        if (active.length === 0 || rig.scanBoost < 0.25) {
          setHudTags((prev) => (prev.length ? [] : prev));
        } else {
          const w = container.clientWidth;
          const h = container.clientHeight;
          const raw: HudTag[] = [];
          for (const a of active) {
            proj.copy(a.worldAnchor).project(camera);
            if (proj.z > 1 || proj.x < -0.92 || proj.x > 0.92 || proj.y < -0.82 || proj.y > 0.85) continue;
            raw.push({
              id: a.id,
              label: a.label,
              prob: a.prob,
              rawMedian: a.rawMedian,
              rangeM: a.rangeM,
              x: (proj.x * 0.5 + 0.5) * w,
              y: (-proj.y * 0.5 + 0.5) * h - 38,
              opacity: Math.min(1, a.strength * 1.3),
            });
          }
          // Sort vertically and separate overlapping callout pills cleanly
          raw.sort((a, b) => a.y - b.y);
          for (let i = 1; i < raw.length; i++) {
            if (Math.abs(raw[i].x - raw[i - 1].x) < 165 && raw[i].y - raw[i - 1].y < 42) {
              raw[i].y = raw[i - 1].y + 42;
            }
          }
          setHudTags(raw.slice(0, 3));
        }
      }
    };

    animate();

    return () => {
      cancelAnimationFrame(rafId);
      io.disconnect();
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("resize", onResize);
      tl.kill();
      scanRig.dispose();
      traffic.dispose();
      signs.dispose();
      world.dispose();
      mats.dispose();
      renderer.dispose();
    };
  }, []);

  // Keyboard shortcuts 1/2/3/Space when hero has focus
  const onKeyDown = (e: React.KeyboardEvent<HTMLElement>) => {
    if (e.key === "1") jumpToShot(0);
    else if (e.key === "2") jumpToShot(1);
    else if (e.key === "3") jumpToShot(2);
    else if (e.key === " ") {
      e.preventDefault();
      setPlaying((p) => !p);
    }
  };

  return (
    <section
      ref={containerRef}
      id="top"
      tabIndex={-1}
      onKeyDown={onKeyDown}
      onContextMenu={(e) => e.preventDefault()}
      onDragStart={(e) => e.preventDefault()}
      className="relative w-full overflow-hidden no-copy-media"
      style={{
        height: "clamp(540px, 88vh, 820px)",
        background: "linear-gradient(180deg, #7FAEC3 0%, #C8D8D6 46%, #EFEAD9 78%, #89A85B 100%)",
      }}
      aria-label="Interactive 3D Indian expressway mobile LiDAR scan hero"
    >
      {/* Instant inline SVG poster (LCP < 1.2s on slow 3G/4G before WebGL compiles) */}
      <svg
        viewBox="0 0 1440 820"
        preserveAspectRatio="xMidYMax slice"
        className="absolute inset-0 w-full h-full pointer-events-none"
        style={{ opacity: webglReady && !webglFailed ? 0 : 1, transition: "opacity 280ms ease" }}
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="skyG" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#7FAEC3" />
            <stop offset="56%" stopColor="#C8D8D6" />
            <stop offset="100%" stopColor="#EFEAD9" />
          </linearGradient>
        </defs>
        <rect width="1440" height="820" fill="url(#skyG)" />
        <path d="M0 320 Q420 210 920 270 T1440 240 L1440 420 L0 420 Z" fill="#F4EFE2" opacity="0.55" />
        <path d="M0 540 Q320 440 680 510 T1440 460 L1440 820 L0 820 Z" fill="#89A85B" />
        <path d="M0 600 Q460 510 940 580 T1440 530 L1440 820 L0 820 Z" fill="#3E6744" opacity="0.45" />
        <path d="M-40 820 Q560 530 1490 500 L1490 590 Q620 650 180 820 Z" fill="#D95626" />
        <path d="M-40 795 Q560 515 1490 486 L1490 555 Q620 610 130 820 Z" fill="#636976" />
      </svg>

      {/* Live WebGL stylized gouache canvas */}
      <canvas
        ref={canvasRef}
        draggable={false}
        onContextMenu={(e) => e.preventDefault()}
        className="absolute inset-0 w-full h-full block"
        style={{ opacity: webglReady && !webglFailed ? 1 : 0, transition: "opacity 280ms ease" }}
      />

      {/* Tactile paper grain finish */}
      <div className="editorial-grain absolute inset-0" />

      {/* Subtle invisible-edge sky-tint scrim preserving top-left headline contrast across angles */}
      <div
        className="absolute inset-0 pointer-events-none"
        style={{
          background:
            "radial-gradient(ellipse 52% 48% at 18% 24%, rgba(239, 234, 217, 0.62) 0%, rgba(239, 234, 217, 0) 70%)",
        }}
        aria-hidden="true"
      />

      {/* Projected live detection HUD callouts (appear during Shot 3 LiDAR sweep) */}
      <div className="absolute inset-0 pointer-events-none overflow-hidden" aria-hidden="true">
        {hudTags.map((tag) => (
          <div
            key={tag.id}
            style={{
              position: "absolute",
              left: Math.max(12, Math.min(tag.x, (containerRef.current?.clientWidth ?? 1200) - 180)),
              top: Math.max(72, Math.min(tag.y, (containerRef.current?.clientHeight ?? 700) - 90)),
              opacity: tag.opacity,
              background: "rgba(247, 245, 240, 0.94)",
              border: "1px solid rgba(232, 82, 34, 0.55)",
              color: "#1E242E",
              padding: "4px 8px",
              borderRadius: "6px",
              fontSize: "11px",
              lineHeight: "1.3",
              whiteSpace: "nowrap",
              boxShadow: "0 2px 6px rgba(30,36,46,0.12)",
            }}
            className="font-mono-code tabular"
          >
            <div className="font-medium text-[#1E242E]">{tag.id} · P {tag.prob.toFixed(2)}</div>
            <div className="text-[#4A5260]">REL {tag.rawMedian} · {tag.rangeM.toFixed(1)} m</div>
          </div>
        ))}
      </div>

      {/* Minimal transparent top navigation bar floating cleanly on upper sky */}
      <header className="relative z-20 max-w-[1380px] mx-auto px-4 sm:px-8 h-[68px] flex items-center justify-between gap-4">
        <a href="#top" style={{ textDecoration: "none" }} aria-label="RetroScan home">
          <RetroScanLogo size={36} showWordmark />
        </a>
        <nav className="hidden md:flex items-center gap-7 text-[14px] font-medium text-[#1E242E]" aria-label="Primary navigation">
          <a className="nav-item" href="#explorer" style={{ textDecoration: "none", color: "inherit" }}>Explorer</a>
          <a className="nav-item" href="#lidar-data" style={{ textDecoration: "none", color: "inherit" }}>LiDAR Data</a>
          <a className="nav-item" href="#benchmarks" style={{ textDecoration: "none", color: "inherit" }}>Benchmarks</a>
          <a className="nav-item" href="#method" style={{ textDecoration: "none", color: "inherit" }}>Method</a>
          <a
            className="nav-item"
            href="https://github.com/VaibhavNagare-GIS/retroscan"
            target="_blank"
            rel="noopener noreferrer"
            style={{ textDecoration: "none", color: "inherit" }}
          >
            GitHub
          </a>
        </nav>
        <a
          href="#explorer"
          className="md:hidden rs-btn rs-btn-primary text-[13px] px-3.5 min-h-[40px]"
        >
          Map
        </a>
      </header>

      {/* Editorial Display Title floating cleanly on the open sky (ckad.lenta.ru frame) */}
      <div className="relative z-10 max-w-[1380px] mx-auto px-4 sm:px-8 pt-6 sm:pt-12 pointer-events-none">
        <div className="max-w-[540px]">
          <h1
            className="font-display font-bold text-[#1E242E] uppercase tracking-[-0.025em] leading-[0.98]"
            style={{ fontSize: "clamp(2.6rem, 6.2vw, 4.75rem)" }}
          >
            RETROSCAN
          </h1>
          <p className="font-heading font-medium text-[#1E242E] text-[18px] sm:text-[21px] leading-[1.3] mt-3 max-w-[34ch]" style={{ textWrap: "balance" }}>
            Mobile LiDAR road sign detection and relative brightness reporting
          </p>
          <p className="text-[14px] text-[#353D4A] mt-2.5 max-w-[44ch]">
            CPU-only Random Forest pipeline tested on YEG3D, Paris-Lille-3D, and Paris-CARLA-3D. Indian expressway scene illustrates the target survey setting.
          </p>
          <div className="flex flex-wrap items-center gap-3 mt-5 pointer-events-auto">
            <a href="#explorer" className="rs-btn rs-btn-accent">Explore 900-Sign Map</a>
            <a href="#benchmarks" className="rs-btn rs-btn-secondary">View Benchmarks</a>
          </div>
        </div>
      </div>

      {/* Bottom-left minimal editorial playback & angle switcher pill */}
      <div
        className="absolute bottom-5 left-4 sm:left-8 z-20 inline-flex items-center gap-1 p-1.5 rounded-[10px]"
        style={{ background: "rgba(247, 245, 240, 0.94)", border: "1px solid rgba(30, 36, 46, 0.14)" }}
        role="group"
        aria-label="Hero camera angle controls"
      >
        <button
          type="button"
          onClick={() => setPlaying((p) => !p)}
          aria-label={playing ? "Pause camera loop" : "Play camera loop"}
          className="inline-flex items-center justify-center w-9 h-9 rounded-[7px] text-[#1E242E] hover:bg-[#ECE9E1] cursor-pointer"
        >
          {playing ? <Pause size={15} strokeWidth={2} /> : <Play size={15} strokeWidth={2} />}
        </button>
        {SHOT_LABELS.map((s) => (
          <button
            key={s.id}
            type="button"
            onClick={() => jumpToShot(s.id)}
            aria-pressed={activeShot === s.id}
            className="rs-chip text-[12px] min-h-[34px] px-2.5 tabular"
          >
            <span className="font-semibold mr-1">{s.code}</span>
            <span className="hidden sm:inline">{s.name}</span>
          </button>
        ))}
      </div>
    </section>
  );
};
