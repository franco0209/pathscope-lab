import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { SensitivityEditor } from "@/components/SensitivityEditor";
import { UnverifiedBanner } from "@/components/UnverifiedBanner";
import { ErrorState } from "@/components/states";
import { ApiError } from "@/lib/api";

describe("SensitivityEditor", () => {
  it("starts from the typical values and applies what the user types", async () => {
    const onApply = vi.fn();
    render(<SensitivityEditor sfs={[7, 12]} value={null} onApply={onApply} />);
    const sf7 = screen.getByLabelText("Sensibilidad SF7");
    expect(sf7).toHaveValue("-123");
    await userEvent.clear(sf7);
    await userEvent.type(sf7, "-124,5");
    await userEvent.click(screen.getByRole("button", { name: "Aplicar" }));
    expect(onApply).toHaveBeenCalledWith({ 7: -124.5, 12: -137 });
  });

  it("refuses nonsense and says why", async () => {
    const onApply = vi.fn();
    render(<SensitivityEditor sfs={[7]} value={null} onApply={onApply} />);
    const field = screen.getByLabelText("Sensibilidad SF7");
    await userEvent.clear(field);
    await userEvent.type(field, "50");
    expect(screen.getByRole("button", { name: "Aplicar" })).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent("−170");
  });

  it("can go back to the defaults only when custom values are set", async () => {
    const onApply = vi.fn();
    const { rerender } = render(<SensitivityEditor sfs={[7]} value={null} onApply={onApply} />);
    expect(screen.getByRole("button", { name: "Valores por defecto" })).toBeDisabled();
    rerender(<SensitivityEditor sfs={[7]} value={{ 7: -120 }} onApply={onApply} />);
    expect(screen.getByLabelText("Sensibilidad SF7")).toHaveValue("-120");
    await userEvent.click(screen.getByRole("button", { name: "Valores por defecto" }));
    expect(onApply).toHaveBeenCalledWith(null);
  });
});

describe("states", () => {
  it("the unverified-values banner is visible text, not color alone", () => {
    render(<UnverifiedBanner />);
    expect(screen.getByRole("note")).toHaveTextContent("sin verificar");
  });

  it("lists every validation issue from the server", () => {
    const err = new ApiError("invalid campaign", 422, ["rx_packets.csv:12: bad sf", "tx_log.csv:3: x"]);
    render(<ErrorState error={err} />);
    expect(screen.getByRole("alert")).toHaveTextContent("rx_packets.csv:12");
    expect(screen.getByRole("alert")).toHaveTextContent("tx_log.csv:3");
  });

  it("explains an unreachable server and offers a retry", async () => {
    const retry = vi.fn();
    render(<ErrorState error={new ApiError("x", 0)} onRetry={retry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("pathscope serve");
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(retry).toHaveBeenCalled();
  });
});

describe("NewCampaign", () => {
  it("routes dropped files by header and shows server problems", async () => {
    const { NewCampaign } = await import("@/views/NewCampaign");
    const fetchMock = vi.fn(async () =>
      new Response(JSON.stringify({ detail: "x", issues: ["rx_packets.csv: missing column"] }), {
        status: 422,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    const { container } = render(
      <QueryClientProvider client={new QueryClient()}>
        <NewCampaign onCreated={() => {}} />
      </QueryClientProvider>,
    );
    const csv = (name: string, head: string) => new File([head + "\n1,2"], name, { type: "text/csv" });
    const input = container.querySelector("input[type=file]") as HTMLInputElement;
    await user.upload(input, [
      csv("a.csv", "seq,t_utc,sf,bw_khz,tx_power_dbm"),
      csv("b.csv", "seq,t_utc,sf,rssi_pkt_dbm,snr_db,crc_ok"),
      csv("c.csv", "t_utc,lat,lon"),
      csv("d.csv", "foo,bar"),
    ]);
    expect(await screen.findByText(/No se reconoció/)).toHaveTextContent("d.csv");
    expect(screen.getByText("a.csv")).toBeInTheDocument();

    await user.type(screen.getByLabelText(/^Nombre/), "Prueba");
    await user.type(screen.getAllByLabelText("Latitud")[0]!, "-16.4");
    await user.type(screen.getAllByLabelText("Longitud")[0]!, "-71.5");
    const heights = screen.getAllByLabelText("Altura de antena (m)");
    await user.type(heights[0]!, "15");
    await user.click(screen.getByRole("button", { name: "Comprobar" }));
    expect(await screen.findByText("Problemas encontrados")).toBeInTheDocument();
    expect(screen.getByText("rx_packets.csv: missing column")).toBeInTheDocument();
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect((init.headers as Record<string, string>)["x-pathscope"]).toBe("1");
    expect(init.body).toBeInstanceOf(FormData);
  });
});
