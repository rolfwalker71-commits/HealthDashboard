import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import "../i18n";
import { getPlatform, platformHeader, setPlatform } from "../lib/platform";
import { PlatformSwitch } from "./PlatformSwitch";

describe("PlatformSwitch", () => {
  afterEach(() => setPlatform(null));
  it("merkt sich die Auswahl, sendet den Kopf und lädt Auswertungen neu", () => {
    const qc = new QueryClient();
    const reset = vi.spyOn(qc, "resetQueries");
    render(<QueryClientProvider client={qc}><PlatformSwitch /></QueryClientProvider>);
    expect(platformHeader()).toEqual({});
    fireEvent.click(screen.getByRole("button", { name: "Android" }));
    expect(getPlatform()).toBe("health_connect");
    expect(platformHeader()).toEqual({ "X-Data-Platform": "health_connect" });
    expect(localStorage.getItem("hd.platform")).toBe("health_connect");
    expect(screen.getByRole("button", { name: "Android" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("status")).toHaveTextContent("Health Connect");
    expect(reset).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByRole("button", { name: "iOS" }));
    expect(platformHeader()).toEqual({ "X-Data-Platform": "apple_health" });
  });
});
