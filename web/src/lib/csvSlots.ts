/** Which of the three campaign tables a CSV is, judged by its header row (not its file name). */
export type Slot = "tx_log" | "rx_packets" | "rx_track";
export const SLOTS: Slot[] = ["tx_log", "rx_packets", "rx_track"];

export function slotFromHeader(headerLine: string): Slot | null {
  const cols = new Set(
    headerLine
      .replace(/^\uFEFF/, "")
      .split(/[,;\t]/)
      .map((c) => c.trim().toLowerCase()),
  );
  if (cols.has("tx_power_dbm")) return "tx_log";
  if (cols.has("rssi_pkt_dbm")) return "rx_packets";
  if (cols.has("lat") && cols.has("lon") && !cols.has("seq")) return "rx_track";
  return null;
}

export async function detectSlot(file: File): Promise<Slot | null> {
  const head = await file.slice(0, 4096).text();
  return slotFromHeader(head.split(/\r?\n/, 1)[0] ?? "");
}
