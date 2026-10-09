import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import "../../i18n";
import i18n from "../../i18n";
import { GoalProgressBar } from "../reports/GoalProgressBar";
import { PushControls } from "./PushControls";

const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

describe("Push-Anmeldung", () => {
  beforeAll(() => i18n.changeLanguage("de"));
  afterEach(() => vi.unstubAllGlobals());

  it("erklärt auf iOS im Browser-Tab die Installation und bietet keinen Aktivieren-Knopf", () => {
    vi.stubGlobal("navigator", { ...navigator, userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)", platform: "iPhone", maxTouchPoints: 5, standalone: false });
    wrap(<PushControls />);
    expect(screen.getByText("Auf iPhone und iPad nur als installierte App")).toBeInTheDocument();
    expect(screen.getByText(/Zum Home-Bildschirm/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Push aktivieren" })).not.toBeInTheDocument();
  });

  it("meldet fehlende Browser-Unterstützung verständlich", () => {
    vi.stubGlobal("navigator", { userAgent: "Mozilla/5.0 (Windows NT 10.0)", platform: "Win32", maxTouchPoints: 0 });
    wrap(<PushControls />);
    expect(screen.getByRole("status")).toHaveTextContent("Dieser Browser unterstützt keine Push-Nachrichten.");
  });
});

describe("Fortschrittsbalken", () => {
  beforeAll(() => i18n.changeLanguage("de"));
  it("ist als Fortschrittsanzeige zugänglich", () => {
    render(<GoalProgressBar pct={62.4} achieved={false} label="Schritte" />);
    const bar = screen.getByRole("progressbar", { name: "Schritte" });
    expect(bar).toHaveAttribute("aria-valuenow", "62");
    expect(bar).toHaveAttribute("aria-valuetext", "62 %");
    expect(screen.getByText("noch nicht erreicht")).toBeInTheDocument();
  });
});
