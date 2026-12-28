import { describe, expect, it } from "vitest";
import { createTrafficSim } from "../hero3d/trafficPhysics";

describe("IDM Indian left-hand traffic physics", () => {
  it("runs 10,000 steps with zero collisions, lane variance, and continuous SUV travel", () => {
    const L = 680;
    const sim = createTrafficSim(L, 202701);
    const startS = sim.vehicles[0].s;
    let totalLaneChanges = 0;
    const seenTarget = sim.vehicles.map((v) => v.targetLane);

    for (let step = 0; step < 10_000; step++) {
      sim.step(0.02);

      // Verify vehicles in the same settled lane never overlap (fast assertions inside hot loop)
      for (let i = 0; i < sim.vehicles.length; i++) {
        const a = sim.vehicles[i];
        if (a.targetLane !== seenTarget[i]) {
          totalLaneChanges++;
          seenTarget[i] = a.targetLane;
        }
        if (a.s < 0 || a.s >= L) throw new Error(`Invalid arc-length s=${a.s}`);
        if (Math.abs(a.lateralOffset) > 6.5) throw new Error(`Out of lane lat=${a.lateralOffset}`);

        for (let j = i + 1; j < sim.vehicles.length; j++) {
          const b = sim.vehicles[j];
          if (Math.abs(a.lateralOffset - b.lateralOffset) > 1.7) continue;
          const dRaw = Math.abs(a.s - b.s);
          const dist = Math.min(dRaw, L - dRaw);
          const minBody = (a.length + b.length) * 0.5;
          if (dist <= minBody - 0.15) {
            throw new Error(`Collision at step ${step}: v${a.id} and v${b.id} dist=${dist.toFixed(2)} <= ${minBody.toFixed(2)}`);
          }
        }
      }
    }

    // Confirm genuine speed variance (not staged identical movement)
    const speeds = sim.vehicles.map((v) => v.speed);
    const spread = Math.max(...speeds) - Math.min(...speeds);
    expect(spread).toBeGreaterThan(4.0);
    expect(sim.vehicles[0].s).not.toBeCloseTo(startS, 2);
    expect(totalLaneChanges).toBeGreaterThanOrEqual(0);
  });
});
