export interface SignProperties {
  id: number;
  zone: number;
  seg: string;
  n: number;
  refl_med: number;
  refl_p90: number;
  r_med: number;
  sat: number;
  hit_f1: boolean;
  hit_precision: boolean;
  has_cluster: boolean;
  p_max: number | null;
  utm_x: number;
  utm_y: number;
  utm_z: number;
}

export interface SignFeature {
  type: "Feature";
  geometry: { type: "Point"; coordinates: [number, number] };
  properties: SignProperties;
}

export interface SignsGeoJSON {
  type: "FeatureCollection";
  features: SignFeature[];
}

export interface CorridorGeoJSON {
  type: "FeatureCollection";
  features: Array<{
    type: "Feature";
    geometry: { type: "Polygon"; coordinates: number[][][] };
    properties: {
      seg: string;
      zone: number;
      sign_count: number;
      sign_ids: number[];
      label: string;
    };
  }>;
}

export interface BenchmarkRun {
  id: string;
  label: string;
  dataset: string;
  found: number;
  total: number;
  p: number;
  r: number;
  f1: number;
  fp: number;
  note: string;
}

export interface ZoneSummary {
  zone: number;
  accepted: number;
  hit: number;
  total: number;
  fp: number;
  p: number;
  r: number;
  f1: number;
  satPct: number;
  medianRaw: number;
}

export interface BenchmarksData {
  scopeNote: string;
  saturationNote: string;
  primaryRuns: BenchmarkRun[];
  ablations: Array<{ label: string; found: number; total: number; p: number; r: number; f1: number }>;
  sensitivity: Array<{ name: string; f1: number; found: number; fp: number; deltaF1: number; note?: string }>;
  zones: ZoneSummary[];
}

export interface CropSignBox {
  id: number;
  seg: string;
  x: number;
  y: number;
  z: number;
  w: number;
  d: number;
  h: number;
  p_max: number | null;
  refl_med: number;
  sat: number;
  r_med: number;
  n: number;
  lon: number;
  lat: number;
}

export interface CorridorCropData {
  source: string;
  label: string;
  segment: string;
  zone: number;
  count: number;
  positions: number[];
  intensity: number[];
  classes: number[];
  signs: CropSignBox[];
}
