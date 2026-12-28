import React, { Suspense, useState } from "react";
import { HeroHighwayScene } from "./components/HeroHighwayScene";
import { BenchmarksSection } from "./components/BenchmarksSection";
import { PipelineSection } from "./components/PipelineSection";
import { CitationAndFaq } from "./components/CitationAndFaq";
import { Footer } from "./components/Footer";

const LidarCorridorViewer = React.lazy(() => import("./components/LidarCorridorViewer"));
const EdmontonMapExplorer = React.lazy(() => import("./components/EdmontonMapExplorer"));

export const App: React.FC = () => {
  const [selectedSignId, setSelectedSignId] = useState<number | null>(1016);

  return (
    <div className="min-h-screen bg-[#F7F5F0] text-[#1E242E]">
      <main>
        <HeroHighwayScene />

        <Suspense
          fallback={
            <section className="max-w-[1380px] mx-auto px-4 sm:px-8 py-14">
              <div className="editorial-card rounded-[14px] h-[440px] flex items-center justify-center text-[14px] text-[#5C6573]">
                Loading interactive corridor LiDAR viewer...
              </div>
            </section>
          }
        >
          <LidarCorridorViewer
            selectedSignId={selectedSignId}
            onSelectSign={(id) => setSelectedSignId(id)}
          />
        </Suspense>

        <Suspense
          fallback={
            <section className="max-w-[1380px] mx-auto px-4 sm:px-8 py-14">
              <div className="editorial-card rounded-[14px] h-[520px] flex items-center justify-center text-[14px] text-[#5C6573]">
                Loading 3D Edmonton sign explorer...
              </div>
            </section>
          }
        >
          <EdmontonMapExplorer
            selectedSignId={selectedSignId}
            onSelectSign={(id) => setSelectedSignId(id)}
          />
        </Suspense>

        <BenchmarksSection />
        <PipelineSection />
        <CitationAndFaq />
      </main>
      <Footer />
    </div>
  );
};

export default App;
