export type RssiMethod = "raw" | "snr_rule" | "power_subtraction" | "chip_signal";

export interface StationInfo {
  lat?: number;
  lon?: number;
  antenna_height_m: number;
  antenna_gain_dbi: number;
  cable_loss_db: number;
}

export interface CampaignSummary {
  id: string;
  name: string;
  frequency_mhz: number;
  transmitter: StationInfo & { lat: number; lon: number };
  receiver: StationInfo;
  packets_sent: number;
  packets_received: number;
  packets_without_position: number;
  spreading_factors: number[];
  max_distance_m: number | null;
}

export interface PacketProps {
  seq: number;
  sf: number;
  received: boolean;
  distance_m: number | null;
  snr_db: number | null;
}

export interface PacketsGeoJSON {
  type: "FeatureCollection";
  features: {
    type: "Feature";
    geometry: { type: "Point"; coordinates: [number, number] };
    properties: PacketProps;
  }[];
  total: number;
  thinned: boolean;
}

export interface PdrBin {
  sf?: number;
  bin_start_m: number;
  bin_end_m: number;
  d_mid_m: number;
  n_sent: number;
  n_received: number;
  pdr: number;
  pdr_low: number;
  pdr_high: number;
}

export interface PdrResponse {
  bins: PdrBin[];
  range_m: Record<string, number | null>;
  threshold: number;
}

export interface FitParams {
  pl0_db: number;
  n: number;
  sigma_db: number;
}

export interface FitResponse {
  censored: FitParams & {
    std_err_n: number;
    std_err_pl0_db: number;
    n_samples: number;
    n_censored: number;
  };
  ols_received_only: FitParams;
  d0_m: number;
  sensitivities: "default (unverified)" | Record<string, number>;
  warnings: string[];
}

export interface PathLossResponse {
  received: { distance_m: number[]; path_loss_db: number[]; sf: number[] };
  lost: { distance_m: number[]; max_path_loss_db: number[]; sf: number[] };
  sensitivities: "default (unverified)" | Record<string, number>;
}

export interface ApiIssue {
  detail: string;
  issues?: string[];
}
