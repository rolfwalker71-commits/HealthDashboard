import { isAchieved, progressPercent, unitLabel } from "./goals";
import { badgeText, notificationLink } from "./notifications";

describe("Ziele: Fortschritt", () => {
  it("berechnet den Fortschritt für «mindestens»-Ziele", () => {
    expect(progressPercent("gte", 10000, 5000)).toBe(50);
    expect(progressPercent("gte", 10000, 12500)).toBe(100);
    expect(progressPercent("gte", 10000, 0)).toBe(0);
    expect(progressPercent("gte", 10000, null)).toBe(0);
    expect(progressPercent("gte", 3, 1)).toBe(33.3);
  });
  it("berechnet den Fortschritt für «höchstens»-Ziele", () => {
    expect(progressPercent("lte", 80, 75)).toBe(100);
    expect(progressPercent("lte", 80, 100)).toBe(80);
    expect(progressPercent("lte", 80, null)).toBe(0);
  });
  it("entscheidet über Erreichung", () => {
    expect(isAchieved("gte", 10, 10)).toBe(true);
    expect(isAchieved("gte", 10, 9.9)).toBe(false);
    expect(isAchieved("lte", 10, 10)).toBe(true);
    expect(isAchieved("lte", 10, 10.1)).toBe(false);
    expect(isAchieved("gte", 10, null)).toBe(false);
  });
  it("zeigt Einheiten nur, wenn sie etwas aussagen", () => {
    expect(unitLabel("count")).toBe("");
    expect(unitLabel(null)).toBe("");
    expect(unitLabel("kcal")).toBe("kcal");
    expect(unitLabel("count/min")).toBe("/min");
  });
});

describe("Benachrichtigungen: Hilfen", () => {
  it("kürzt den Zähler ab 100", () => {
    expect(badgeText(3)).toBe("3");
    expect(badgeText(99)).toBe("99");
    expect(badgeText(100)).toBe("99+");
  });
  it("verlinkt nur auf interne Seiten", () => {
    expect(notificationLink({ kind: "report_ready", data: { report_id: "r 1" } })).toBe("/berichte/r%201");
    expect(notificationLink({ kind: "report_ready", data: {} })).toBe("/berichte");
    expect(notificationLink({ kind: "goal_achieved", data: {} })).toBe("/ziele");
    expect(notificationLink({ kind: "sync_problem", data: {} })).toBe("/einstellungen");
    expect(notificationLink({ kind: "admin_message", data: {} })).toBeNull();
  });
});
