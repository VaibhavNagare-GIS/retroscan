import React, { useState } from "react";

const STAGES = [
  {
    step: "01",
    title: "Ingestion and Offset",
    detail: "Reads ASCII or binary PLY coordinates in 64-bit float precision so UTM northings never lose accuracy. Subtracts per-zone offsets, assigns the nearest trajectory sample as origin, keeps points within 20.0 m, and drops exact cross-segment duplicates with structured int64 keys.",
    spec: "Range cut: <= 20.0 m · Sign GT: 5 cm voxel, 0.3 m link, >= 50 pts (900 YEG3D objects)",
  },
  {
    step: "02",
    title: "Height and Intensity Calibration",
    detail: "Computes local road height per trajectory sample (6 m horizontal radius, >= 50 road points, 21-sample rolling median split at jumps > 50 m). Applies global Hc = 2.24 m only for range and angle features. Maps intensities label-free to the Paris-Lille-3D scale (tail-preserving LUT option on v2 branch).",
    spec: "Local road height band: 0.4 to 6.0 m · v2 flag: --lut-mode tail_preserve",
  },
  {
    step: "03",
    title: "Tiled Candidates and DBSCAN",
    detail: "Cuts each zone into 150 m square core tiles with 25 m overlap, assigning every cluster strictly to its core tile. Keeps bright points in the height band at T = 60, 80, and 101, thins at 0.1 m voxels, clusters with DBSCAN, and applies the size gate.",
    spec: "Tile: 150 m + 25 m · Voxel: 0.1 m · DBSCAN eps 0.3 m, min 10 pts · Gate: <= 30k pts, <= 3.0 m",
  },
  {
    step: "04",
    title: "Geometric and Context Features",
    detail: "Extracts cluster shape descriptors, 3D face-plane context (front/behind occupancy), vertical column continuity, surrounding ring density, and scene-normalized relative brightness. Branch feat/v2-pipeline adds Weinmann eigenvalue features and 3 cm plane inlier share.",
    spec: "Ablation F1: base 76.4% -> +context 80.0% -> full 85.8%",
  },
  {
    step: "05",
    title: "Spatial Cross-Validation",
    detail: "Runs 7-fold leave-one-zone-out evaluation with a 40 m leakage buffer around the test zone trajectory (critical where Zones 3 and 6 come within 2 m). Selects two operating points inside training folds only: Best-F1 and best recall with training precision >= 0.80.",
    spec: "Classifier: Random Forest, 300 trees, min_samples_leaf=3, balanced_subsample",
  },
  {
    step: "06",
    title: "Suppression and Reporting",
    detail: "Merges overlapping candidates across T = 60, 80, and 101 with 3D NMS (0.5 m fixed in v1; extent-aware 0.5 to 2.0 m option in v2), evaluates strict majority-label score plus secondary 1.5 m geometry match, computes Wilson 95% intervals and 10,000-resample segment bootstrap, and outputs relative brightness.",
    spec: "Output: relative return brightness (not calibrated retroreflectivity)",
  },
] as const;

export const PipelineSection: React.FC = () => {
  const [active, setActive] = useState(0);
  const current = STAGES[active];

  return (
    <section id="method" className="below-fold-opt max-w-[1380px] mx-auto px-4 sm:px-8 py-14 border-t border-[rgba(30,36,46,0.11)]">
      <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
        <div>
          <h2 className="font-heading font-medium text-[28px] sm:text-[34px] leading-[1.15] tracking-[-0.01em] text-[#1E242E]">
            Six-Stage CPU Pipeline
          </h2>
          <p className="text-[14px] text-[#4A5260] mt-1 max-w-[64ch]">
            Select any stage to inspect the frozen v1 parameters and v2 branch options. Full Mermaid architecture diagram lives in the repository.
          </p>
        </div>
        <a
          href="https://github.com/VaibhavNagare-GIS/retroscan/blob/main/docs/ARCHITECTURE_DIAGRAM.mmd"
          target="_blank"
          rel="noopener noreferrer"
          className="rs-btn rs-btn-secondary min-h-[40px] px-4 text-[13px]"
        >
          View Diagram on GitHub
        </a>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        <div className="lg:col-span-5 flex flex-col gap-2" role="tablist" aria-label="Pipeline stages">
          {STAGES.map((st, idx) => {
            const on = idx === active;
            return (
              <button
                key={st.step}
                type="button"
                role="tab"
                aria-selected={on}
                onClick={() => setActive(idx)}
                className="text-left px-4 py-3 rounded-[10px] border cursor-pointer flex items-center gap-3 transition-colors"
                style={{
                  background: on ? "#FFFFFF" : "#ECE9E1",
                  borderColor: on ? "rgba(232, 82, 34, 0.55)" : "rgba(30, 36, 46, 0.10)",
                  color: "#1E242E",
                }}
              >
                <span className="font-mono-code text-[12px] font-medium tabular" style={{ color: on ? "#D9481B" : "#5C6573" }}>
                  {st.step}
                </span>
                <span className="font-medium text-[14px]">{st.title}</span>
              </button>
            );
          })}
        </div>

        <div className="lg:col-span-7 editorial-card rounded-[14px] p-6 sm:p-8 flex flex-col justify-between gap-6" role="tabpanel">
          <div>
            <div className="font-mono-code text-[12px] text-[#D9481B] font-medium">STAGE {current.step} OF 06</div>
            <h3 className="font-heading font-medium text-[26px] leading-[1.15] text-[#1E242E] mt-1.5">
              {current.title}
            </h3>
            <p className="text-[15px] leading-[1.6] text-[#4A5260] mt-3 max-w-[60ch]">
              {current.detail}
            </p>
          </div>
          <div className="p-3.5 rounded-[8px] bg-[#ECE9E1] border border-[rgba(30,36,46,0.10)] font-mono-code text-[12px] text-[#1E242E]">
            {current.spec}
          </div>
        </div>
      </div>
    </section>
  );
};
