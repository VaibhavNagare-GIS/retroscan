import * as THREE from "three";
import { PALETTE, type MaterialRegistry } from "./toonMaterials";
import type { DetectedSignHandle } from "./indianSigns";

export interface ActiveCallout {
  id: string;
  label: string;
  prob: number;
  rawMedian: number;
  rangeM: number;
  worldAnchor: THREE.Vector3;
  strength: number;
}

export interface LidarScanRig {
  group: THREE.Group;
  update: (elapsed: number, origin: THREE.Vector3, forward: THREE.Vector3, scanBoost: number) => ActiveCallout[];
  dispose: () => void;
}

export function createLidarScanRig(
  signs: DetectedSignHandle[],
  mats: MaterialRegistry
): LidarScanRig {
  const group = new THREE.Group();
  const geos: THREE.BufferGeometry[] = [];

  // 1. Expanding steel-blue concentric scan pulse plane sweeping across the road surface
  const ringGeo = new THREE.PlaneGeometry(54, 54);
  ringGeo.rotateX(-Math.PI / 2);
  geos.push(ringGeo);

  const ringUniforms = {
    uTime: { value: 0 },
    uIntensity: { value: 0.3 },
    uColor: { value: new THREE.Color(PALETTE.lidarRing) },
  };

  const ringMat = mats.track(
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: ringUniforms,
      vertexShader: `
        varying vec2 vLocal;
        void main() {
          vLocal = position.xz;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform float uTime;
        uniform float uIntensity;
        uniform vec3 uColor;
        varying vec2 vLocal;
        void main() {
          float d = length(vLocal);
          if (d > 26.0 || d < 1.8) discard;
          float wave = fract(d * 0.14 - uTime * 0.65);
          float ring = smoothstep(0.06, 0.0, abs(wave - 0.5));
          float fade = (1.0 - smoothstep(10.0, 25.5, d)) * smoothstep(1.8, 4.0, d);
          float alpha = ring * fade * uIntensity;
          gl_FragColor = vec4(uColor, alpha);
        }
      `,
    })
  );
  const ringMesh = new THREE.Mesh(ringGeo, ringMat);
  group.add(ringMesh);

  // 2. Dynamic directional pulse fan rays from roof LiDAR pod to detected signs ahead
  const rayPositions = new Float32Array(signs.length * 6 * 2 * 3);
  const rayGeo = new THREE.BufferGeometry();
  rayGeo.setAttribute("position", new THREE.BufferAttribute(rayPositions, 3));
  geos.push(rayGeo);

  const rayMat = mats.track(
    new THREE.LineBasicMaterial({
      color: PALETTE.lidarRing,
      transparent: true,
      opacity: 0.5,
      depthWrite: false,
    })
  );
  const rayLines = new THREE.LineSegments(rayGeo, rayMat);
  rayLines.frustumCulled = false;
  group.add(rayLines);

  const delta = new THREE.Vector3();

  return {
    group,
    update(elapsed, origin, forward, scanBoost) {
      ringUniforms.uTime.value = elapsed;
      ringUniforms.uIntensity.value = 0.25 + scanBoost * 0.62;
      ringMesh.position.set(origin.x, origin.y - 2.18, origin.z);

      const active: ActiveCallout[] = [];
      let ri = 0;
      const arr = rayGeo.attributes.position.array as Float32Array;
      arr.fill(0);

      for (const s of signs) {
        delta.subVectors(s.worldAnchor, origin);
        const dist = delta.length();
        const dir = delta.clone().divideScalar(Math.max(0.001, dist));
        const aheadDot = dir.dot(forward);

        // Realistic detection envelope matching RetroScan range cut (<= 22 m ahead, boost wider in Shot 3)
        const maxRange = 22.0 + scanBoost * 24.0;
        const inRange = dist < maxRange && aheadDot > 0.15;
        const strength = inRange ? Math.min(1, (1 - dist / maxRange) * 1.65) * (0.35 + scanBoost * 0.72) : 0;

        s.bboxMat.opacity = strength;
        s.returnMat.opacity = strength * 0.96;

        if (inRange && strength > 0.12) {
          active.push({
            id: s.id,
            label: s.label,
            prob: s.prob,
            rawMedian: s.rawMedian,
            rangeM: Math.min(dist, 19.9),
            worldAnchor: s.worldAnchor,
            strength,
          });

          // Emit 5 delicate fan rays fanning across the sign face
          for (let k = 0; k < 5 && ri + 6 <= arr.length; k++) {
            const spread = (k - 2) * 0.34;
            arr[ri++] = origin.x;
            arr[ri++] = origin.y;
            arr[ri++] = origin.z;
            arr[ri++] = s.worldAnchor.x + spread;
            arr[ri++] = s.worldAnchor.y + Math.sin(elapsed * 5 + k) * 0.25;
            arr[ri++] = s.worldAnchor.z + spread * 0.3;
          }
        }
      }

      rayLines.visible = scanBoost > 0.08 && ri > 0;
      rayMat.opacity = 0.22 + scanBoost * 0.42;
      rayGeo.attributes.position.needsUpdate = true;
      return active;
    },
    dispose() {
      geos.forEach((g) => g.dispose());
    },
  };
}
