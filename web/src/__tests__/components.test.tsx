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
