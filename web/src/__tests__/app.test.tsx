import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "@/App";

// Canvas and WebGL are not available in jsdom; the real charts and map are checked in a browser.
vi.mock("@/charts/EChart", () => ({ EChart: ({ label }: { label: string }) => <div data-testid="chart">{label}</div> }));
vi.mock("@/map/RouteMap", () => ({ RouteMap: () => <div data-testid="map" /> }));

const CAMPAIGN = {
  id: "abc",
  name: "demo",
  frequency_mhz: 915,
  transmitter: { lat: -16.4, lon: -71.5, antenna_height_m: 15, antenna_gain_dbi: 2, cable_loss_db: 0.5 },
  receiver: { antenna_height_m: 1.5, antenna_gain_dbi: 2, cable_loss_db: 0 },
  packets_sent: 1000,
  packets_received: 900,
  packets_without_position: 3,
  spreading_factors: [7, 12],
  max_distance_m: 8000,
};

function json(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } }));
}

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <App />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  location.hash = "";
  localStorage.clear();
  window.matchMedia = ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })) as never;
});
afterEach(() => vi.restoreAllMocks());

describe("App", () => {
  it("tells you what to do when there are no campaigns", async () => {
    vi.stubGlobal("fetch", () => json({ campaigns: [] }));
    mount();
    expect(await screen.findByText("No hay campañas en esta carpeta")).toBeInTheDocument();
    expect(screen.getByText(/pathscope demo/)).toBeInTheDocument();
  });

  it("explains an unreachable server", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("offline")));
    mount();
    expect(await screen.findByText("No se pudo conectar con el servidor")).toBeInTheDocument();
  });

  it("opens a campaign and shows its numbers and the map", async () => {
    vi.stubGlobal("fetch", (url: string) => {
      if (url === "/api/files") return json({ campaigns: ["demo/campaign.yaml"] });
      if (url === "/api/campaigns") return json(CAMPAIGN);
      if (url.includes("/packets")) return json({ type: "FeatureCollection", features: [], total: 0, thinned: false });
      return json({ detail: "unexpected " + url }, 404);
    });
    mount();
    await userEvent.click(await screen.findByRole("button", { name: /demo/ }));
    expect(await screen.findByRole("heading", { name: "demo" })).toBeInTheDocument();
    expect(await screen.findByText("90.0 %")).toBeInTheDocument(); // global PDR
    expect(screen.getByText("Excluidos del análisis por distancia")).toBeInTheDocument(); // 3 without GPS
    expect(await screen.findByTestId("map")).toBeInTheDocument();
    expect(location.hash).toContain("demo");
  });

  it("shows the server's validation issues for a broken campaign", async () => {
    vi.stubGlobal("fetch", (url: string) => {
      if (url === "/api/files") return json({ campaigns: ["bad/campaign.yaml"] });
      return json({ detail: "invalid campaign", issues: ["campaign.yaml: frequency_mhz: must be > 0"] }, 422);
    });
    mount();
    await userEvent.click(await screen.findByRole("button", { name: /bad/ }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("frequency_mhz"));
  });
});

describe("theme", () => {
  it("follows the system until the user forces a theme, then goes back", async () => {
    vi.stubGlobal("fetch", () => json({ campaigns: [] }));
    mount();
    const btn = await screen.findByRole("button", { name: /Apariencia: Sistema/ });
    await userEvent.click(btn);
    expect(document.documentElement.dataset.theme).toBe("light");
    await userEvent.click(screen.getByRole("button", { name: /Apariencia: Claro/ }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    await userEvent.click(screen.getByRole("button", { name: /Apariencia: Oscuro/ }));
    expect(localStorage.getItem("pathscope-theme")).toBeNull();
  });
});
