import { describe, expect, it } from "vitest";
import { sensitivityQuery } from "@/lib/api";
import { slotFromHeader } from "@/lib/csvSlots";
import { fmtDistance, fmtKmLog, fmtPct } from "@/lib/format";
import { sensKey, validSensitivity } from "@/lib/sensitivity";
import { circle, ringStepM, ringsGeoJSON } from "@/map/rings";

describe("format", () => {
  it("writes distances with a unit and a sensible precision", () => {
    expect(fmtDistance(450)).toBe("450 m");
    expect(fmtDistance(1500)).toBe("1,50 km".replace(",", ".")); // es-PE uses a dot
    expect(fmtDistance(12345)).toBe("12.3 km");
  });
  it("formats percentages and log ticks without repeats", () => {
    expect(fmtPct(0.9)).toBe("90 %");
    expect(fmtPct(0.9071, 1)).toBe("90.7 %");
    expect([10, 100, 1000, 10000].map(fmtKmLog)).toEqual(["0.01", "0.1", "1", "10"]);
  });
});

describe("sensitivity", () => {
  it("builds the query the API expects, or nothing for the defaults", () => {
    expect(sensitivityQuery({ 7: -123, 12: -137 })).toBe("7:-123,12:-137");
    expect(sensitivityQuery(null)).toBeUndefined();
  });
  it("keys are stable and distinguish defaults from values", () => {
    expect(sensKey(null)).toBe("default");
    expect(sensKey({ 9: -129, 7: -123 })).toBe(sensKey({ 7: -123, 9: -129 }));
  });
  it("validates what the user typed", () => {
    expect(validSensitivity({ 7: "-123", 9: "-129,5" }, [7, 9])).toEqual({ 7: -123, 9: -129.5 });
    for (const bad of ["", "abc", "5", "-300"]) {
      expect(validSensitivity({ 7: bad }, [7])).toBe("invalid");
    }
  });
});

describe("rings", () => {
  it("picks 1, 2 or 5 times a power of ten", () => {
    expect(ringStepM(8000)).toBe(2000);
    expect(ringStepM(900)).toBe(200);
    expect(ringStepM(20000)).toBe(5000);
    expect(ringStepM(0)).toBe(1000);
  });
  it("draws circles at the right geodesic radius", () => {
    const pts = circle(-16.4, -71.5, 2000);
    const toRad = Math.PI / 180;
    for (const [lon, lat] of pts.filter((_, i) => i % 24 === 0)) {
      const a =
        Math.sin(((lat - -16.4) * toRad) / 2) ** 2 +
        Math.cos(-16.4 * toRad) * Math.cos(lat * toRad) * Math.sin(((lon - -71.5) * toRad) / 2) ** 2;
      const d = 2 * 6371008.8 * Math.asin(Math.sqrt(a));
      expect(d).toBeGreaterThan(1995);
      expect(d).toBeLessThan(2005);
    }
    expect(ringsGeoJSON(-16.4, -71.5, 8000).features).toHaveLength(4);
  });
});

describe("slotFromHeader", () => {
  it("recognises each table by its columns, with a BOM, Excel separators or any order", () => {
    expect(slotFromHeader("seq,t_utc,sf,bw_khz,tx_power_dbm")).toBe("tx_log");
    expect(slotFromHeader("\uFEFFtx_power_dbm;seq")).toBe("tx_log");
    expect(slotFromHeader("seq,t_utc,sf,rssi_pkt_dbm,snr_db,crc_ok")).toBe("rx_packets");
    expect(slotFromHeader("t_utc,lat,lon,alt_m")).toBe("rx_track");
    expect(slotFromHeader("seq,lat,lon")).toBeNull();
    expect(slotFromHeader("a,b,c")).toBeNull();
    expect(slotFromHeader("")).toBeNull();
  });
});
