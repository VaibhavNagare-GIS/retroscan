import React from "react";

export const Footer: React.FC = () => {
  return (
    <footer className="mt-8 border-t border-[rgba(30,36,46,0.12)] bg-[#ECE9E1]">
      <div className="max-w-[1380px] mx-auto px-4 sm:px-8 py-5 flex flex-wrap items-center justify-between gap-3 text-[13px] text-[#4A5260]">
        <span>
          Apache-2.0 (Code) · CC BY 4.0 (Docs) · Relative brightness only, not calibrated retroreflectivity.
        </span>
        <span className="font-medium text-[#1E242E]">© 2027. All rights reserved.</span>
      </div>
    </footer>
  );
};
