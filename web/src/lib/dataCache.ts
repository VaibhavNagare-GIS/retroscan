import type { BenchmarksData, CorridorCropData, CorridorGeoJSON, SignsGeoJSON } from "./types";

const memCache = new Map<string, unknown>();

async function cachedFetchJson<T>(url: string, cacheKey: string): Promise<T> {
  if (memCache.has(cacheKey)) {
    return memCache.get(cacheKey) as T;
  }
  try {
    const raw = window.sessionStorage.getItem(cacheKey);
    if (raw) {
      const parsed = JSON.parse(raw) as T;
      memCache.set(cacheKey, parsed);
      return parsed;
    }
  } catch {
    // Private browsing or quota full; proceed with network fetch
  }

  const res = await fetch(url, { cache: "force-cache" });
  if (!res.ok) {
    throw new Error(`Failed to load ${url} (${res.status})`);
  }
  const data = (await res.json()) as T;
  memCache.set(cacheKey, data);
  try {
    // Store smaller static JSONs in sessionStorage; skip > 2 MB payloads
    const serialized = JSON.stringify(data);
    if (serialized.length < 1_800_000) {
      window.sessionStorage.setItem(cacheKey, serialized);
    }
  } catch {
    // Ignore storage quota errors safely
  }
  return data;
}

export const loadSignsGeoJSON = () =>
  cachedFetchJson<SignsGeoJSON>("./data/yeg3d_signs.geojson", "rs_v1_yeg3d_signs");

export const loadCorridorGeoJSON = () =>
  cachedFetchJson<CorridorGeoJSON>("./data/corridor_z3_1_3.geojson", "rs_v1_corridor_z3_1_3");

export const loadBenchmarks = () =>
  cachedFetchJson<BenchmarksData>("./data/benchmarks.json", "rs_v1_benchmarks");

export const loadCorridorCrop = () =>
  cachedFetchJson<CorridorCropData>("./data/zone3_crop_preview.json", "rs_v1_z3_crop_preview");
