import React, { useState } from "react";
import { Check, ChevronDown, Copy } from "lucide-react";

// Must match index.html FAQPage JSON-LD word-for-word
export const FAQ_ITEMS = [
  {
    q: "Does RetroScan measure calibrated retroreflectivity?",
    a: "No. Neither Paris-Lille-3D nor YEG3D includes paired handheld retroreflectometer readings. RetroScan outputs relative return brightness only, and testing on Indian roads requires paired handheld meter surveys first.",
  },
  {
    q: "Why is a GPU not required to run the pipeline?",
    a: "Candidate generation uses voxel thinning and DBSCAN clustering, and classification uses Random Forest (300 trees) on engineered geometric, column, context, and intensity features. Every benchmark run executes on CPU.",
  },
  {
    q: "Which dataset files are published on this site?",
    a: "No raw point clouds are redistributed. The map contains only CC BY 4.0 YEG3D sign summary coordinates. Paris-Lille-3D and Paris-CARLA-3D carry CC BY-NC-ND 3.0 licenses, so they appear strictly as aggregate scores.",
  },
  {
    q: "Why is the opening 3D highway scene set in India while the map shows Edmonton?",
    a: "The opening scene illustrates the target Indian National Highway survey setting. Because no public Indian mobile LiDAR dataset with labeled road signs exists yet, all metrics and map records come from public benchmarks (YEG3D, Paris-Lille-3D, and Paris-CARLA-3D).",
  },
] as const;

const BIBTEX = `@software{nagare2026retroscan,
  author       = {Nagare, Vaibhav S. and R., Aravinth},
  title        = {RetroScan: Road Sign Detection and Relative Brightness Reporting from Mobile LiDAR Point Clouds Using Random Forest},
  year         = {2026},
  version      = {1.0.0},
  publisher    = {GitHub / Zenodo},
  doi          = {10.5281/zenodo.20474887},
  url          = {https://github.com/VaibhavNagare-GIS/retroscan}
}`;

export const CitationAndFaq: React.FC = () => {
  const [copied, setCopied] = useState(false);

  const onCopy = async () => {
    try {
      await navigator.clipboard.writeText(BIBTEX);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Ignore clipboard permissions error
    }
  };

  return (
    <section id="cite" className="below-fold-opt max-w-[1380px] mx-auto px-4 sm:px-8 py-14 border-t border-[rgba(30,36,46,0.11)] grid grid-cols-1 lg:grid-cols-12 gap-8">
      <div className="lg:col-span-7 space-y-3">
        <h2 className="font-heading font-medium text-[28px] leading-[1.15] tracking-[-0.01em] text-[#1E242E] mb-4">
          Questions
        </h2>
        {FAQ_ITEMS.map((item, idx) => (
          <details key={item.q} className="editorial-card rounded-[10px] px-4 py-3.5" open={idx === 0}>
            <summary className="flex items-center justify-between gap-4 text-[15px] font-medium text-[#1E242E]">
              <span>{item.q}</span>
              <ChevronDown size={16} strokeWidth={1.75} className="faq-chev shrink-0 text-[#5C6573]" />
            </summary>
            <p className="text-[14px] leading-[1.58] text-[#4A5260] mt-2.5">
              {item.a}
            </p>
          </details>
        ))}
      </div>

      <div className="lg:col-span-5">
        <h2 className="font-heading font-medium text-[28px] leading-[1.15] tracking-[-0.01em] text-[#1E242E] mb-4">
          Authors and Citation
        </h2>
        <div className="editorial-card rounded-[12px] p-5 space-y-4">
          <div className="text-[14px] text-[#4A5260] space-y-1">
            <p><strong className="text-[#1E242E]">Vaibhav S. Nagare</strong> (First author, maintainer)</p>
            <p><strong className="text-[#1E242E]">Dr. Aravinth R.</strong> (Guide, mentor, second author)</p>
            <p className="text-[13px] text-[#5C6573]">BVIEER, Bharati Vidyapeeth (Deemed to be) University, Pune, India</p>
          </div>

          <pre className="p-3 rounded-[8px] bg-[#ECE9E1] border border-[rgba(30,36,46,0.10)] font-mono-code text-[12px] text-[#1E242E] overflow-x-auto leading-[1.48]">
            {BIBTEX}
          </pre>

          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={onCopy} className="rs-btn rs-btn-primary flex-1 min-h-[42px] text-[13px]">
              {copied ? <Check size={14} strokeWidth={2} /> : <Copy size={14} strokeWidth={1.75} />}
              {copied ? "Copied BibTeX" : "Copy BibTeX"}
            </button>
            <a
              href="https://doi.org/10.5281/zenodo.20474887"
              target="_blank"
              rel="noopener noreferrer"
              className="rs-btn rs-btn-secondary min-h-[42px] text-[13px]"
            >
              Zenodo DOI
            </a>
          </div>

          <p className="text-[12px] text-[#5C6573] leading-[1.45] border-t border-[rgba(30,36,46,0.10)] pt-3">
            Upstream datasets: Paris-Lille-3D (Roynard et al., 2018, CC BY-NC-ND 3.0), YEG3D (Sakr et al., 2026, CC BY 4.0), Paris-CARLA-3D (Deschaud et al., 2021, CC BY-NC-ND 3.0). AI coding and writing assistants supported pipeline implementation, auditing, and documentation, verified by the authors.
          </p>
        </div>
      </div>
    </section>
  );
};
