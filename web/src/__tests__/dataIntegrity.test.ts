import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { FAQ_ITEMS } from "../components/CitationAndFaq";

const WEB_ROOT = path.resolve(__dirname, "../..");

describe("RetroScan web data, GEO/SEO/AEO, and hygiene gates", () => {
  it("exports exact verified YEG3D 900-sign GeoJSON and Zone3-1-3 corridor", () => {
    const signs = JSON.parse(fs.readFileSync(path.join(WEB_ROOT, "public/data/yeg3d_signs.geojson"), "utf-8"));
    expect(signs.features).toHaveLength(900);
    const hitsF1 = signs.features.filter((f: { properties: { hit_f1: boolean } }) => f.properties.hit_f1).length;
    expect(hitsF1).toBe(742);
    for (const f of signs.features) {
      const [lon, lat] = f.geometry.coordinates;
      expect(lat).toBeGreaterThanOrEqual(53.45);
      expect(lat).toBeLessThanOrEqual(53.62);
      expect(lon).toBeGreaterThanOrEqual(-113.62);
      expect(lon).toBeLessThanOrEqual(-113.38);
    }

    const corr = JSON.parse(fs.readFileSync(path.join(WEB_ROOT, "public/data/corridor_z3_1_3.geojson"), "utf-8"));
    expect(corr.features[0].properties.sign_count).toBe(5);
  });

  it("keeps verified benchmark figures and exact FAQ JSON-LD parity", () => {
    const bm = JSON.parse(fs.readFileSync(path.join(WEB_ROOT, "public/data/benchmarks.json"), "utf-8"));
    const mainRun = bm.primaryRuns.find((r: { id: string }) => r.id === "yeg3d_main");
    expect(mainRun.f1).toBe(85.8);
    expect(mainRun.found).toBe(742);

    const html = fs.readFileSync(path.join(WEB_ROOT, "index.html"), "utf-8");
    const m = html.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/);
    expect(m).toBeTruthy();
    const ld = JSON.parse(m![1]);
    const faqNode = ld["@graph"].find((n: { "@type": string }) => n["@type"] === "FAQPage");
    expect(faqNode.mainEntity).toHaveLength(FAQ_ITEMS.length);
    FAQ_ITEMS.forEach((item, i) => {
      expect(faqNode.mainEntity[i].name).toBe(item.q);
      expect(faqNode.mainEntity[i].acceptedAnswer.text).toBe(item.a);
    });
  });

  it("enforces exact footer copyright with zero author names and zero em/en dashes", () => {
    const footerSrc = fs.readFileSync(path.join(WEB_ROOT, "src/components/Footer.tsx"), "utf-8");
    expect(footerSrc).toContain("© 2027. All rights reserved.");
    expect(footerSrc).not.toMatch(/Nagare|Aravinth/i);

    const walk = (dir: string): string[] =>
      fs.readdirSync(dir, { withFileTypes: true }).flatMap((ent) => {
        const full = path.join(dir, ent.name);
        if (ent.isDirectory()) return walk(full);
        return /\.(ts|tsx|css|html|json|txt|xml|svg)$/.test(ent.name) ? [full] : [];
      });

    const files = [...walk(path.join(WEB_ROOT, "src")), ...walk(path.join(WEB_ROOT, "public")), path.join(WEB_ROOT, "index.html")];
    const offending: string[] = [];
    for (const f of files) {
      const txt = fs.readFileSync(f, "utf-8");
      if (txt.includes("\u2013") || txt.includes("\u2014")) offending.push(f);
    }
    expect(offending).toEqual([]);
  });

  it("validates corridor preview, CSP directives, daylight-only UI, and wording hygiene", () => {
    const crop = JSON.parse(fs.readFileSync(path.join(WEB_ROOT, "public/data/zone3_crop_preview.json"), "utf-8"));
    expect(crop.signs).toHaveLength(5);
    expect(crop.signs.every((s: { seg: string }) => s.seg === "Zone3-1-3")).toBe(true);
    expect(crop.positions).toHaveLength(crop.count * 3);

    const html = fs.readFileSync(path.join(WEB_ROOT, "index.html"), "utf-8");
    const cspMatch = html.match(/http-equiv="Content-Security-Policy"\s+content="([^"]+)"/);
    expect(cspMatch).toBeTruthy();
    const csp = cspMatch![1];
    expect(csp).toContain("worker-src 'self' blob:");
    expect(csp).toMatch(/connect-src[^;]*blob:/);
    expect(csp).toMatch(/connect-src[^;]*https:\/\/tiles\.openfreemap\.org/);

    const walk = (dir: string): string[] =>
      fs.readdirSync(dir, { withFileTypes: true }).flatMap((ent) => {
        const full = path.join(dir, ent.name);
        if (ent.isDirectory()) return ent.name === "__tests__" ? [] : walk(full);
        return /\.(ts|tsx|css|html|json|txt|xml|svg)$/.test(ent.name) ? [full] : [];
      });

    const srcFiles = walk(path.join(WEB_ROOT, "src"));
    const darkHits = srcFiles.filter((f) => /dark-mode|theme-toggle/i.test(fs.readFileSync(f, "utf-8")));
    expect(darkHits).toEqual([]);

    const copyFiles = [...srcFiles, ...walk(path.join(WEB_ROOT, "public")), path.join(WEB_ROOT, "index.html")];
    const wordingHits = copyFiles.filter((f) => /retroreflectivity values/i.test(fs.readFileSync(f, "utf-8")));
    expect(wordingHits).toEqual([]);
  });
});
