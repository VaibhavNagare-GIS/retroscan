import React, { useEffect, useMemo, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Building2, Check, Copy, Crosshair } from "lucide-react";
import { loadCorridorGeoJSON, loadSignsGeoJSON } from "../lib/dataCache";
import type { CorridorGeoJSON, SignProperties, SignsGeoJSON } from "../lib/types";

type BasemapMode = "light" | "topo" | "satellite";
type OpMode = "f1" | "precision";
type BrightnessFilter = "all" | "dim" | "mid" | "sat";

interface EdmontonMapExplorerProps {
  selectedSignId: number | null;
  onSelectSign: (signId: number) => void;
}

const ZONE_CENTERS: Record<number, [number, number]> = {
  1: [-113.524, 53.524],
  2: [-113.553, 53.553],
  3: [-113.511, 53.512],
  4: [-113.521, 53.501],
  5: [-113.527, 53.490],
  6: [-113.535, 53.511],
  7: [-113.470, 53.519],
};

function buildSatelliteStyle(): maplibregl.StyleSpecification {
  return {
    version: 8,
    sources: {
      esri: {
        type: "raster",
        tiles: [
          "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        ],
        tileSize: 256,
        attribution: "Tiles &copy; Esri World Imagery",
      },
    },
    layers: [{ id: "esri-sat", type: "raster", source: "esri" }],
  };
}

const BASEMAP_STYLE_URL: Record<Exclude<BasemapMode, "satellite">, string> = {
  light: "https://tiles.openfreemap.org/styles/positron",
  topo: "https://tiles.openfreemap.org/styles/liberty",
};

function circleOpacityExpr(opMode: OpMode): maplibregl.ExpressionSpecification {
  const field = opMode === "f1" ? "hit_f1" : "hit_precision";
  return ["case", ["get", field], 0.96, 0.36];
}

export const EdmontonMapExplorer: React.FC<EdmontonMapExplorerProps> = ({
  selectedSignId,
  onSelectSign,
}) => {
  const mapDivRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const basemapInitRef = useRef(false);

  const [signs, setSigns] = useState<SignsGeoJSON | null>(null);
  const [corridor, setCorridor] = useState<CorridorGeoJSON | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [tileNotice, setTileNotice] = useState(false);

  const [basemap, setBasemap] = useState<BasemapMode>("light");
  const [zone, setZone] = useState<number | "all">("all");
  const [opMode, setOpMode] = useState<OpMode>("f1");
  const [bFilter, setBFilter] = useState<BrightnessFilter>("all");
  const [buildings3D, setBuildings3D] = useState(true);
  const [copied, setCopied] = useState(false);

  const filteredGeoJSON = useMemo<SignsGeoJSON>(() => {
    if (!signs) return { type: "FeatureCollection", features: [] };
    const features = signs.features.filter((f) => {
      const p = f.properties;
      if (zone !== "all" && p.zone !== zone) return false;
      if (bFilter === "dim" && p.refl_med > 40) return false;
      if (bFilter === "mid" && (p.refl_med <= 40 || p.refl_med >= 255)) return false;
      if (bFilter === "sat" && p.refl_med < 255) return false;
      return true;
    });
    return { type: "FeatureCollection", features };
  }, [signs, zone, bFilter]);

  // Keep latest state and callbacks in refs so MapLibre listeners never read stale closures
  const stateRef = useRef({
    signs,
    filteredGeoJSON,
    corridor,
    buildings3D,
    selectedSignId,
    opMode,
  });
  stateRef.current = {
    signs,
    filteredGeoJSON,
    corridor,
    buildings3D,
    selectedSignId,
    opMode,
  };
  const onSelectSignRef = useRef(onSelectSign);
  onSelectSignRef.current = onSelectSign;

  useEffect(() => {
    let alive = true;
    Promise.all([loadSignsGeoJSON(), loadCorridorGeoJSON()])
      .then(([s, c]) => {
        if (!alive) return;
        setSigns(s);
        setCorridor(c);
      })
      .catch((e: unknown) => {
        if (alive) setLoadErr(e instanceof Error ? e.message : "Failed to load map data");
      });
    return () => { alive = false; };
  }, []);

  const selectedSign: SignProperties | null = useMemo(() => {
    if (!signs) return null;
    const hit =
      signs.features.find((f) => f.properties.id === (selectedSignId ?? 1016)) ??
      signs.features[0];
    return hit ? hit.properties : null;
  }, [signs, selectedSignId]);

  const syncDataLayers = (
    map: maplibregl.Map,
    sData: SignsGeoJSON,
    cData: CorridorGeoJSON | null,
    show3d: boolean,
    sid: number,
    mode: OpMode
  ) => {
    // Reuse any existing fill-extrusion layer (e.g. Liberty building-3d) to prevent z-fighting
    const style = map.getStyle();
    const layers = style?.layers ?? [];
    const hasOpenMapTiles = Object.keys(style?.sources ?? {}).includes("openmaptiles");
    const existingExtrusions = layers.filter(
      (l: maplibregl.LayerSpecification) =>
        l.type === "fill-extrusion" && l.id !== "retroscan-3d-buildings"
    );

    if (existingExtrusions.length > 0) {
      for (const layer of existingExtrusions) {
        map.setLayoutProperty(layer.id, "visibility", show3d ? "visible" : "none");
      }
    } else if (hasOpenMapTiles) {
      if (!map.getLayer("retroscan-3d-buildings")) {
        const labelLayerId = layers.find(
          (l: maplibregl.LayerSpecification) =>
            l.type === "symbol" &&
            Boolean((l.layout as Record<string, unknown> | undefined)?.["text-field"])
        )?.id;
        try {
          map.addLayer(
            {
              id: "retroscan-3d-buildings",
              source: "openmaptiles",
              "source-layer": "building",
              type: "fill-extrusion",
              minzoom: 13,
              paint: {
                "fill-extrusion-color": "#DFDBD0",
                "fill-extrusion-height": ["coalesce", ["get", "render_height"], 10],
                "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0],
                "fill-extrusion-opacity": 0.86,
              },
            },
            labelLayerId
          );
        } catch {
          // Style may not include building source-layer; ignore gracefully
        }
      }
      if (map.getLayer("retroscan-3d-buildings")) {
        map.setLayoutProperty("retroscan-3d-buildings", "visibility", show3d ? "visible" : "none");
      }
    }

    if (cData) {
      if (!map.getSource("rs-corridor")) {
        map.addSource("rs-corridor", { type: "geojson", data: cData });
        map.addLayer({
          id: "rs-corridor-fill",
          type: "fill",
          source: "rs-corridor",
          paint: { "fill-color": "#E85222", "fill-opacity": 0.16 },
        });
        map.addLayer({
          id: "rs-corridor-line",
          type: "line",
          source: "rs-corridor",
          paint: { "line-color": "#E85222", "line-width": 2.2 },
        });
      }
    }

    if (!map.getSource("rs-signs")) {
      map.addSource("rs-signs", { type: "geojson", data: sData });
      map.addLayer({
        id: "rs-signs-circle",
        type: "circle",
        source: "rs-signs",
        paint: {
          "circle-radius": ["case", ["==", ["get", "id"], sid], 8.5, 5.5],
          "circle-opacity": circleOpacityExpr(mode),
          "circle-color": [
            "step",
            ["get", "refl_med"],
            "#1F5D9E", // Low raw intensity <= 40
            41,
            "#1F7A54", // Mid raw intensity 41..254
            255,
            "#E3AE3D", // Saturated 255
          ],
          "circle-stroke-color": ["case", ["==", ["get", "id"], sid], "#E85222", "#1E242E"],
          "circle-stroke-width": ["case", ["==", ["get", "id"], sid], 3, 1.2],
        },
      });
    } else {
      (map.getSource("rs-signs") as maplibregl.GeoJSONSource).setData(sData);
      if (map.getLayer("rs-signs-circle")) {
        map.setPaintProperty("rs-signs-circle", "circle-radius", ["case", ["==", ["get", "id"], sid], 8.5, 5.5]);
        map.setPaintProperty("rs-signs-circle", "circle-opacity", circleOpacityExpr(mode));
        map.setPaintProperty("rs-signs-circle", "circle-stroke-color", ["case", ["==", ["get", "id"], sid], "#E85222", "#1E242E"]);
        map.setPaintProperty("rs-signs-circle", "circle-stroke-width", ["case", ["==", ["get", "id"], sid], 3, 1.2]);
      }
    }
  };

  // Mount MapLibre once and register delegated event listeners exactly once
  useEffect(() => {
    const el = mapDivRef.current;
    if (!el || mapRef.current) return;

    const map = new maplibregl.Map({
      container: el,
      style: BASEMAP_STYLE_URL.light,
      center: [-113.511, 53.512],
      zoom: 14.5,
      pitch: 50,
      bearing: -18,
      attributionControl: { compact: true },
    });
    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");

    map.on("error", (ev) => {
      const errObj = (ev as { error?: { name?: string } })?.error;
      if (errObj?.name === "AbortError") return;
      setTileNotice(true);
    });
    map.on("idle", () => {
      setTileNotice(false);
    });

    map.on("click", "rs-signs-circle", (ev: maplibregl.MapLayerMouseEvent) => {
      const feat = ev.features?.[0];
      const sid = Number(feat?.properties?.id);
      if (!Number.isNaN(sid)) onSelectSignRef.current(sid);
    });
    map.on("mouseenter", "rs-signs-circle", () => {
      map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", "rs-signs-circle", () => {
      map.getCanvas().style.cursor = "";
    });

    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      basemapInitRef.current = false;
    };
  }, []);

  // Switch basemap cleanly (skip redundant setStyle on initial mount)
  useEffect(() => {
    if (!basemapInitRef.current) {
      basemapInitRef.current = true;
      return;
    }
    const map = mapRef.current;
    if (!map) return;
    setTileNotice(false);
    const nextStyle = basemap === "satellite" ? buildSatelliteStyle() : BASEMAP_STYLE_URL[basemap];
    map.setStyle(nextStyle);
    const onLoad = () => {
      const st = stateRef.current;
      if (st.signs) {
        syncDataLayers(
          map,
          st.filteredGeoJSON,
          st.corridor,
          st.buildings3D,
          st.selectedSignId ?? 1016,
          st.opMode
        );
      }
    };
    map.once("style.load", onLoad);
    return () => { map.off("style.load", onLoad); };
  }, [basemap]);

  // Keep GeoJSON source, 3D building visibility, highlight ring, and operating point synchronized
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !signs) return;
    const apply = () => {
      syncDataLayers(
        map,
        filteredGeoJSON,
        corridor,
        buildings3D,
        selectedSignId ?? 1016,
        opMode
      );
    };
    if (map.isStyleLoaded()) {
      apply();
    } else {
      map.once("load", apply);
      return () => { map.off("load", apply); };
    }
  }, [signs, corridor, filteredGeoJSON, buildings3D, selectedSignId, opMode]);

  const flyToZone = (z: number | "all") => {
    setZone(z);
    const map = mapRef.current;
    if (!map) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (z === "all") {
      map.flyTo({ center: [-113.521, 53.515], zoom: 11.8, pitch: 44, duration: reduced ? 0 : 700 });
    } else {
      map.flyTo({ center: ZONE_CENTERS[z], zoom: 15.2, pitch: 52, duration: reduced ? 0 : 700 });
    }
  };

  const flyToCorridor = () => {
    setZone(3);
    onSelectSign(1016);
    const map = mapRef.current;
    if (!map) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    map.flyTo({ center: [-113.511, 53.512], zoom: 17.1, pitch: 55, bearing: -14, duration: reduced ? 0 : 750 });
  };

  // Fly to selected sign if triggered from the LiDAR viewer
  useEffect(() => {
    if (!selectedSignId || !signs || !mapRef.current) return;
    const f = signs.features.find((item) => item.properties.id === selectedSignId);
    if (!f) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    mapRef.current.flyTo({
      center: f.geometry.coordinates,
      zoom: Math.max(mapRef.current.getZoom(), 16.5),
      duration: reduced ? 0 : 500,
    });
  }, [selectedSignId, signs]);

  const copyCoords = async () => {
    if (!selectedSign || !signs) return;
    const f = signs.features.find((item) => item.properties.id === selectedSign.id);
    if (!f) return;
    const text = `${f.geometry.coordinates[1]}, ${f.geometry.coordinates[0]} (UTM 12N: ${selectedSign.utm_x}, ${selectedSign.utm_y})`;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Ignore clipboard failures in restricted frames
    }
  };

  const isHit = selectedSign ? (opMode === "f1" ? selectedSign.hit_f1 : selectedSign.hit_precision) : false;
  const shownCount = filteredGeoJSON.features.length;
  const isSat = basemap === "satellite";

  return (
    <section id="explorer" className="below-fold-opt max-w-[1380px] mx-auto px-4 sm:px-8 py-14 border-t border-[rgba(30,36,46,0.11)]">
      <div className="flex flex-wrap items-end justify-between gap-4 mb-5">
        <div>
          <h2 className="font-heading font-medium text-[28px] sm:text-[34px] leading-[1.15] tracking-[-0.01em] text-[#1E242E]">
            3D Edmonton Sign Explorer
          </h2>
          <p className="text-[14px] text-[#4A5260] mt-1 max-w-[66ch]">
            All 900 real YEG3D sign objects within 20 m of the trajectory (projected from UTM Zone 12N to WGS84 with <span className="font-mono-code text-[13px]">pyproj 3.8</span>). Orange outline marks the <span className="font-mono-code text-[13px]">Zone3-1-3</span> corridor shown above.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex items-center gap-1 p-1 rounded-[8px] bg-[#ECE9E1] border border-[rgba(30,36,46,0.11)]" role="group" aria-label="Basemap style">
            <button type="button" className="rs-chip" aria-pressed={basemap === "light"} onClick={() => setBasemap("light")}>Light Vector</button>
            <button type="button" className="rs-chip" aria-pressed={basemap === "topo"} onClick={() => setBasemap("topo")}>3D Topo</button>
            <button type="button" className="rs-chip" aria-pressed={basemap === "satellite"} onClick={() => setBasemap("satellite")}>Satellite</button>
          </div>
          <button
            type="button"
            disabled={isSat}
            title={isSat ? "3D buildings available on vector basemaps" : "Toggle 3D extruded buildings"}
            className={`rs-btn rs-btn-secondary min-h-[40px] px-3 text-[13px] ${isSat ? "opacity-50 cursor-not-allowed" : ""}`}
            aria-pressed={!isSat && buildings3D}
            onClick={() => setBuildings3D((v) => !v)}
          >
            <Building2 size={14} strokeWidth={1.75} />
            3D Buildings
          </button>
          <button
            type="button"
            className="rs-btn rs-btn-accent min-h-[40px] px-3 text-[13px]"
            onClick={flyToCorridor}
          >
            <Crosshair size={14} strokeWidth={1.75} />
            Zone3-1-3
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        <div className="lg:col-span-8 editorial-card rounded-[14px] overflow-hidden flex flex-col">
          <div className="px-3 py-2 bg-[#ECE9E1] border-b border-[rgba(30,36,46,0.11)] flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1" role="group" aria-label="YEG3D zone filter">
              <button type="button" className="rs-chip min-h-[32px] px-2.5 text-[12px]" aria-pressed={zone === "all"} onClick={() => flyToZone("all")}>All</button>
              {[1, 2, 3, 4, 5, 6, 7].map((z) => (
                <button key={z} type="button" className="rs-chip min-h-[32px] px-2.5 text-[12px] tabular" aria-pressed={zone === z} onClick={() => flyToZone(z)}>
                  Z{z}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Brightness filter">
              {(["all", "dim", "mid", "sat"] as const).map((bf) => (
                <button key={bf} type="button" className="rs-chip min-h-[32px] px-2 text-[12px]" aria-pressed={bFilter === bf} onClick={() => setBFilter(bf)}>
                  {bf === "all" ? "All" : bf === "dim" ? "Dim <=40" : bf === "mid" ? "Mid" : "Sat 255"}
                </button>
              ))}
            </div>
          </div>

          <div className="relative flex-1 bg-[#EAE6DC]" style={{ minHeight: 430 }}>
            <div
              ref={mapDivRef}
              onContextMenu={(e) => e.preventDefault()}
              onDragStart={(e) => e.preventDefault()}
              className="w-full h-full no-copy-media"
              style={{ minHeight: 430 }}
            />
            {loadErr && (
              <div className="absolute inset-0 flex items-center justify-center bg-[#F7F5F0] p-6 text-center text-[14px] text-[#1E242E]">
                Failed to load sign records: {loadErr}
              </div>
            )}
            {tileNotice && (
              <div className="absolute top-3 left-3 px-3 py-1.5 rounded-[6px] bg-[#FFFFFF] border border-[rgba(30,36,46,0.16)] text-[12px] text-[#4A5260]">
                Map tiles unavailable offline; sign markers remain interactive.
              </div>
            )}
            <div className="absolute bottom-3 left-3 px-2.5 py-1.5 rounded-[6px] bg-[#FFFFFF] border border-[rgba(30,36,46,0.14)] text-[12px] text-[#1E242E] flex items-center gap-3 tabular">
              <span>{shownCount} shown</span>
              <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-[#1F5D9E] inline-block" /> Low</span>
              <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-[#1F7A54] inline-block" /> Mid</span>
              <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-[#E3AE3D] inline-block" /> 255</span>
            </div>
          </div>
        </div>

        {/* Solid opaque white Sign Inspection Drawer (zero glass over map) */}
        <aside className="lg:col-span-4 editorial-card rounded-[14px] p-5 flex flex-col justify-between gap-5" aria-live="polite">
          <div>
            <div className="flex items-center justify-between gap-2 pb-3 border-b border-[rgba(30,36,46,0.11)]">
              <span className="text-[12px] font-medium text-[#5C6573]">Operating point</span>
              <div className="inline-flex gap-1 p-0.5 rounded-[6px] bg-[#ECE9E1]">
                <button type="button" className="rs-chip min-h-[30px] px-2.5 text-[12px] tabular" aria-pressed={opMode === "f1"} onClick={() => setOpMode("f1")}>Best-F1 (742)</button>
                <button type="button" className="rs-chip min-h-[30px] px-2.5 text-[12px] tabular" aria-pressed={opMode === "precision"} onClick={() => setOpMode("precision")}>Recall (774)</button>
              </div>
            </div>

            {selectedSign ? (
              <>
                <div className="flex items-start justify-between gap-3 mt-4">
                  <div>
                    <h3 className="font-heading font-medium text-[24px] leading-tight tabular text-[#1E242E]">
                      Sign #{selectedSign.id}
                    </h3>
                    <p className="text-[13px] text-[#5C6573] mt-0.5">
                      Zone {selectedSign.zone} · {selectedSign.seg}
                    </p>
                  </div>
                  <span
                    className="px-2.5 py-1 rounded-[5px] text-[12px] font-medium shrink-0"
                    style={{
                      background: isHit ? "rgba(31, 122, 84, 0.12)" : "rgba(217, 62, 48, 0.12)",
                      color: isHit ? "#16593C" : "#9E2A20",
                    }}
                  >
                    {isHit ? "Detected" : "Missed"}
                  </span>
                </div>

                <dl className="mt-5 grid grid-cols-2 gap-y-4 gap-x-3 text-[13px] border-t border-[rgba(30,36,46,0.11)] pt-4">
                  <div>
                    <dt className="text-[#5C6573]">RF Score (p_max)</dt>
                    <dd className="font-medium text-[20px] tabular text-[#1E242E] mt-0.5">
                      {selectedSign.p_max !== null ? selectedSign.p_max.toFixed(3) : "None"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#5C6573]">Raw Median (0 to 255)</dt>
                    <dd className="font-medium text-[20px] tabular text-[#1E242E] mt-0.5">
                      {selectedSign.refl_med.toFixed(0)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#5C6573]">Saturation Share</dt>
                    <dd className="font-medium text-[15px] tabular text-[#1E242E] mt-0.5">
                      {(selectedSign.sat * 100).toFixed(1)}%
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#5C6573]">Range (m)</dt>
                    <dd className="font-medium text-[15px] tabular text-[#1E242E] mt-0.5">
                      {selectedSign.r_med.toFixed(2)} m
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#5C6573]">Sign Points</dt>
                    <dd className="font-medium text-[15px] tabular text-[#1E242E] mt-0.5">
                      {selectedSign.n.toLocaleString("en-US")}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#5C6573]">Raw P90</dt>
                    <dd className="font-medium text-[15px] tabular text-[#1E242E] mt-0.5">
                      {selectedSign.refl_p90.toFixed(0)}
                    </dd>
                  </div>
                </dl>

                <div className="mt-4 pt-3 border-t border-[rgba(30,36,46,0.11)]">
                  <div className="text-[12px] text-[#5C6573]">UTM Zone 12N (EPSG:32612)</div>
                  <div className="font-mono-code text-[12px] text-[#1E242E] mt-0.5 tabular">
                    {selectedSign.utm_x.toFixed(1)}, {selectedSign.utm_y.toFixed(1)}
                  </div>
                  <button
                    type="button"
                    onClick={copyCoords}
                    className="rs-btn rs-btn-secondary w-full mt-3 min-h-[40px] text-[13px]"
                  >
                    {copied ? <Check size={14} strokeWidth={2} /> : <Copy size={14} strokeWidth={1.75} />}
                    {copied ? "Coordinates copied" : "Copy coordinates"}
                  </button>
                </div>
              </>
            ) : (
              <p className="mt-6 text-[14px] text-[#5C6573]">Loading sign records...</p>
            )}
          </div>

          <p className="text-[12px] leading-[1.45] text-[#4A5260] border-t border-[rgba(30,36,46,0.11)] pt-3">
            Raw Median is on the unmapped YEG3D intensity scale (0 to 255). RetroScan reports relative brightness, not calibrated retroreflectivity (<span className="font-mono-code">cd/lx/m^2</span>).
          </p>
        </aside>
      </div>
    </section>
  );
};

export default EdmontonMapExplorer;
