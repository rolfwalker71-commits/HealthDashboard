import { render, screen } from "@testing-library/react";
import "../i18n";
import { originOfPlatform, unionOrigins } from "../lib/origin";
import { OriginBadge } from "./OriginBadge";

const marks = (c: HTMLElement) => [...c.querySelectorAll("[data-origin]")].map((e) => e.getAttribute("data-origin"));

describe("OriginBadge", () => {
  it("zeigt bei Daten von beiden Plattformen beide Zeichen in fester Reihenfolge", () => {
    const { container } = render(<OriginBadge origins={["health_connect", "apple_health", "health_connect"]} />);
    expect(marks(container)).toEqual(["apple_health", "health_connect"]);
    expect(screen.getByRole("img", { name: /Apple Health, Health Connect/ })).toBeInTheDocument();
  });
  it("zeigt nur die vorhandene Herkunft und ohne Daten nichts", () => {
    expect(marks(render(<OriginBadge origins={["health_connect"]} />).container)).toEqual(["health_connect"]);
    expect(render(<OriginBadge origins={undefined} />).container).toBeEmptyDOMElement();
  });
  it("leitet die Herkunft aus der Geräteplattform ab", () => {
    expect([originOfPlatform("ios"), originOfPlatform("android"), originOfPlatform("web")]).toEqual(["apple_health", "health_connect", null]);
    expect(unionOrigins([["apple_health"], undefined, ["health_connect"]])).toEqual(["apple_health", "health_connect"]);
  });
});
