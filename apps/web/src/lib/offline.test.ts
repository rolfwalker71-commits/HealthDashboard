import { clearOfflineCache, isOfflineEnabled, loadOffline, saveOffline, setOfflineEnabled } from "./offline";

describe("Offline-Speicher (Opt-in)", () => {
  it("speichert standardmässig nichts", () => {
    saveOffline("k", { a: 1 });
    expect(localStorage.length).toBe(0);
    expect(loadOffline("k")).toBeNull();
  });
  it("speichert nur nach ausdrücklicher Freigabe und löscht beim Abschalten", () => {
    setOfflineEnabled(true);
    expect(isOfflineEnabled()).toBe(true);
    saveOffline("k", { a: 1 });
    expect(loadOffline<{ a: number }>("k")?.value).toEqual({ a: 1 });
    setOfflineEnabled(false);
    expect(loadOffline("k")).toBeNull();
    expect(Object.keys(localStorage).filter((k) => k.startsWith("hd.offline"))).toEqual([]);
  });
  it("löscht bei der Abmeldung alle benutzerbezogenen Daten", () => {
    setOfflineEnabled(true);
    saveOffline("a", 1); saveOffline("b", 2);
    clearOfflineCache();
    expect(Object.keys(localStorage).filter((k) => k.startsWith("hd.offline"))).toEqual([]);
  });
});
