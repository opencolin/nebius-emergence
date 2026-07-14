/**
 * Shared option lists for the shipment intake form and the settings preferences.
 * Single source of truth so a default set in Settings always matches a selectable
 * value in the check/feasibility intake. Pure data — safe on client and server.
 */
export const CONFIGS: [string, string][] = [
  ["installed_in_equipment", "installed in equipment"],
  ["standalone_cells", "standalone cells"],
  ["packed_with_equipment", "with equipment"],
];
export const CHEMS: [string, string][] = [
  ["li-ion", "lithium-ion"],
  ["li-metal", "lithium-metal"],
];
export const MODES: [string, string][] = [
  ["air", "air"],
  ["road", "road"],
  ["sea", "sea"],
  ["postal", "postal"],
];
export const ORIGINS: [string, string][] = [
  ["CN", "CN"],
  ["HK", "HK"],
];
export const DESTS: [string, string][] = [
  ["DE", "DE"],
  ["FR", "FR"],
  ["GB", "GB"],
  ["US", "US"],
  ["JP", "JP"],
  ["AE", "AE"],
];
