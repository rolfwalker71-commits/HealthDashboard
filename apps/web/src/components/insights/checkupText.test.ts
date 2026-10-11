import "../../i18n";
import i18n from "../../i18n";
import { loadResources } from "../../i18n/resources";
import type { CheckupFinding } from "../../lib/insights";
import { findingText } from "./checkupText";

const f = (over: Partial<CheckupFinding>): CheckupFinding => ({
  id: "x", area: "heart", kind: "", severity: "notice", metrics: [], types: [], evidence: {}, advice: [], see_doctor: false, ...over,
});
const name = (id: string) => (id === "HKQuantityTypeIdentifierRestingHeartRate" ? "Ruhepuls" : id);

describe("Check-up-Texte", () => {
  beforeAll(() => i18n.changeLanguage("de"));

  it("formuliert Entwicklungen mit Zahlen vom Server im Schweizer Format", () => {
    const text = findingText(i18n.t.bind(i18n), f({
      id: "trend:resting_hr", types: ["HKQuantityTypeIdentifierRestingHeartRate"],
      evidence: { window_days: 7, recent: 64.9, baseline: 55.1, delta_pct: 17.8, z: 9.2, direction: "up", unit: "count/min" },
    }), name);
    expect(text).toBe("Ruhepuls: Ø 64.9 /min in den letzten 7 Tagen, +17.8 % gegenüber deinem üblichen Wert (55.1 /min).");
  });

  it("nutzt feste Texte für Richtwerte, Muster und Datenlücken", () => {
    const t = i18n.t.bind(i18n);
    expect(findingText(t, f({ id: "ref:spo2", evidence: { value: 90, unit: "%", threshold: 94 } }), name)).toContain("90 %");
    expect(findingText(t, f({ id: "pattern:recovery_strain", types: ["HKQuantityTypeIdentifierRestingHeartRate"] }), name)).toContain("Ruhepuls");
    expect(findingText(t, f({ id: "gap:steps", evidence: { days_without: 9 } }), name)).toContain("Seit 9 Tagen");
  });

  it("hat zu jedem Befund- und Hilfeschlüssel des Servers einen Text (de und en)", () => {
    const ids = ["ref_spo2", "ref_resting_hr", "ref_blood_pressure", "ref_resp_rate", "ref_sleep_short", "ref_steps_low", "ref_walking_speed",
      "ref_steadiness", "ref_headphone", "ref_training_load", "ref_training_balanced", "ref_no_rest_day", "ref_sleep_irregular",
      "pattern_recovery_strain", "pattern_fitness_gain", "event_IrregularHeartRhythm", "event_HighHeartRate", "event_LowHeartRate",
      "gap_steps", "gap_resting_hr", "gap_sleep_h"];
    const advice = ["easy_day", "recovery_focus", "sleep_regular", "sleep_more", "move_more", "move_regular", "rest_day", "keep_going",
      "watch_symptoms", "see_doctor", "check_device", "strength_balance", "protect_hearing", "measure_again", "weight_check"];
    for (const lang of ["de", "en"] as const) {
      const c = (loadResources(lang).checkup ?? {}) as { item: Record<string, string>; advice: Record<string, string> };
      expect(ids.filter((k) => !c.item[k])).toEqual([]);
      expect(advice.filter((k) => !c.advice[k])).toEqual([]);
    }
  });
});
