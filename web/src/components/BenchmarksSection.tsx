import React, { useEffect, useState } from "react";
import { ChevronDown } from "lucide-react";
import { loadBenchmarks } from "../lib/dataCache";
import type { BenchmarksData } from "../lib/types";

export const BenchmarksSection: React.FC = () => {
  const [data, setData] = useState<BenchmarksData | null>(null);
  const [view, setView] = useState<"runs" | "zones">("runs");

  useEffect(() => {
    let alive = true;
    loadBenchmarks()
      .then((d) => { if (alive) setData(d); })
      .catch(() => { /* Error handled quietly with static fallback note */ });
    return () => { alive = false; };
  }, []);

  return (
    <section id="benchmarks" className="below-fold-opt max-w-[1380px] mx-auto px-4 sm:px-8 py-14 border-t border-[rgba(30,36,46,0.11)]">
      <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
        <div>
          <h2 className="font-heading font-medium text-[28px] sm:text-[34px] leading-[1.15] tracking-[-0.01em] text-[#1E242E]">
            Cross-Dataset Benchmarks
          </h2>
          <p className="text-[14px] text-[#4A5260] mt-1 max-w-[66ch]">
            Every metric comes directly from committed report files in <span className="font-mono-code text-[13px]">results/</span>. RetroScan runs on CPU without deep-learning weights or GPU inference.
          </p>
        </div>

        <div className="inline-flex gap-1 p-1 rounded-[8px] bg-[#ECE9E1] border border-[rgba(30,36,46,0.11)]" role="group" aria-label="Benchmark view">
          <button type="button" className="rs-chip" aria-pressed={view === "runs"} onClick={() => setView("runs")}>
            All Datasets
          </button>
          <button type="button" className="rs-chip" aria-pressed={view === "zones"} onClick={() => setView("zones")}>
            YEG3D Per Zone
          </button>
        </div>
      </div>

      {/* Headline verified stat row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <div className="editorial-card rounded-[12px] p-4 sm:p-5">
          <div className="font-heading font-medium text-[32px] leading-none tabular text-[#1E242E]">85.8%</div>
          <div className="text-[13px] text-[#5C6573] mt-1.5">YEG3D Best-F1 (CI 83.6% to 88.0%)</div>
        </div>
        <div className="editorial-card rounded-[12px] p-4 sm:p-5">
          <div className="font-heading font-medium text-[32px] leading-none tabular text-[#1E242E]">742 / 900</div>
          <div className="text-[13px] text-[#5C6573] mt-1.5">Signs found (87 FP, 835 accepted)</div>
        </div>
        <div className="editorial-card rounded-[12px] p-4 sm:p-5">
          <div className="font-heading font-medium text-[32px] leading-none tabular text-[#1E242E]">89.5%</div>
          <div className="text-[13px] text-[#5C6573] mt-1.5">Precision at Best-F1 point</div>
        </div>
        <div className="editorial-card rounded-[12px] p-4 sm:p-5">
          <div className="font-heading font-medium text-[32px] leading-none tabular text-[#1E242E]">71.1%</div>
          <div className="text-[13px] text-[#5C6573] mt-1.5">Paris-Lille-3D LOSO F1 (90/138)</div>
        </div>
      </div>

      <div className="editorial-card rounded-[14px] p-5 sm:p-6">
        {view === "runs" ? (
          <div className="space-y-4">
            {(data?.primaryRuns ?? []).map((run) => {
              const barColor =
                run.dataset === "YEG3D"
                  ? run.id === "yeg3d_main" ? "#1F7A54" : "#646D7A"
                  : "#D95626";
              return (
                <div key={run.id} className="grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-4 items-center">
                  <div className="md:col-span-4">
                    <div className="text-[14px] font-medium text-[#1E242E]">{run.label}</div>
                    <div className="text-[12px] text-[#5C6573]">{run.note}</div>
                  </div>
                  <div className="md:col-span-5 h-3 rounded-[3px] bg-[#ECE9E1] overflow-hidden">
                    <div
                      className="h-full rounded-[3px]"
                      style={{
                        width: `${run.f1}%`,
                        backgroundColor: barColor,
                        transition: "width 340ms cubic-bezier(0.77, 0, 0.175, 1)",
                      }}
                    />
                  </div>
                  <div className="md:col-span-3 text-[13px] tabular md:text-right text-[#1E242E]">
                    <span className="font-medium">{run.f1.toFixed(1)}% F1</span>
                    <span className="text-[#5C6573] ml-2">{run.found}/{run.total} · P {run.p.toFixed(1)}%</span>
                  </div>
                </div>
              );
            })}
            {!data && <p className="text-[14px] text-[#5C6573]">Loading benchmark summaries...</p>}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px] border-collapse">
              <thead>
                <tr className="border-b border-[rgba(30,36,46,0.14)] text-[#5C6573]">
                  <th className="py-2.5 pr-4 font-medium">Zone</th>
                  <th className="py-2.5 pr-4 font-medium">Found / Total</th>
                  <th className="py-2.5 pr-4 font-medium">Precision</th>
                  <th className="py-2.5 pr-4 font-medium">Recall</th>
                  <th className="py-2.5 pr-4 font-medium">F1</th>
                  <th className="py-2.5 pr-4 font-medium">FP</th>
                  <th className="py-2.5 font-medium">Sign points at 255</th>
                </tr>
              </thead>
              <tbody className="tabular text-[#1E242E]">
                {(data?.zones ?? []).map((z) => (
                  <tr key={z.zone} className="border-b border-[rgba(30,36,46,0.07)]">
                    <td className="py-2.5 pr-4 font-medium">Zone {z.zone}</td>
                    <td className="py-2.5 pr-4">{z.hit} / {z.total}</td>
                    <td className="py-2.5 pr-4">{z.p.toFixed(1)}%</td>
                    <td className="py-2.5 pr-4">{z.r.toFixed(1)}%</td>
                    <td className="py-2.5 pr-4 font-medium">{z.f1.toFixed(1)}%</td>
                    <td className="py-2.5 pr-4">{z.fp}</td>
                    <td className="py-2.5">{z.satPct.toFixed(1)}% (med {z.medianRaw})</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="mt-6 pt-4 border-t border-[rgba(30,36,46,0.11)] grid grid-cols-1 lg:grid-cols-2 gap-4 text-[13px] text-[#4A5260]">
          <p>
            <strong className="text-[#1E242E]">Feature ablations (YEG3D seed 0):</strong> base F1 76.4% (631/900), base + context F1 80.0% (655/900), full features F1 85.8% (742/900).
          </p>
          <p>
            <strong className="text-[#1E242E]">Detector saturation:</strong> {data?.saturationNote ?? "In YEG3D, 42.1% to 66.9% of sign points per zone sit at intensity 255, matching Oregon DOT SPR-799 (FHWA-OR-RD-19-03)."}
          </p>
        </div>

        <details className="mt-4 pt-3 border-t border-[rgba(30,36,46,0.11)]">
          <summary className="flex items-center justify-between gap-2 text-[14px] font-medium text-[#1E242E]">
            Sensitivity checks (5 variations, each under 1 F1 point vs 85.8%)
            <ChevronDown size={16} strokeWidth={1.75} className="faq-chev shrink-0" />
          </summary>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-[13px] border-collapse">
              <thead>
                <tr className="border-b border-[rgba(30,36,46,0.12)] text-[#5C6573]">
                  <th className="py-2 pr-4 font-medium">Variation</th>
                  <th className="py-2 pr-4 font-medium">F1</th>
                  <th className="py-2 pr-4 font-medium">Delta vs Main</th>
                  <th className="py-2 pr-4 font-medium">Found / 900</th>
                  <th className="py-2 font-medium">FP</th>
                </tr>
              </thead>
              <tbody className="tabular text-[#1E242E]">
                {(data?.sensitivity ?? []).map((s) => (
                  <tr key={s.name} className="border-b border-[rgba(30,36,46,0.06)]">
                    <td className="py-2 pr-4">{s.name}</td>
                    <td className="py-2 pr-4 font-medium">{s.f1.toFixed(1)}%</td>
                    <td className="py-2 pr-4">{s.deltaF1 > 0 ? `+${s.deltaF1.toFixed(1)}` : s.deltaF1.toFixed(1)}</td>
                    <td className="py-2 pr-4">{s.found}</td>
                    <td className="py-2">{s.fp}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </div>
    </section>
  );
};
