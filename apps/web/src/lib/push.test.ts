import { isIos, pushAvailability, pushErrorKey, PushError, urlBase64ToUint8Array, type PushEnv } from "./push";
import { parsePushPayload, pushTarget } from "./pushTarget";

const env = (o: Partial<PushEnv> = {}): PushEnv => ({ ios: false, standalone: false, hasServiceWorker: true, hasPush: true, hasNotification: true, ...o });

describe("Web-Push: Hilfen", () => {
  it("wandelt den VAPID-Schlüssel (base64url) in Bytes um", () => {
    const bytes = urlBase64ToUint8Array("BAEC_w"); // 04 01 02 ff
    expect([...bytes]).toEqual([4, 1, 2, 255]);
    expect(urlBase64ToUint8Array("AQID").length).toBe(3);
  });

  it("verlangt auf iOS die Installation auf dem Home-Bildschirm", () => {
    expect(pushAvailability(env({ ios: true, standalone: false }))).toBe("ios-install");
    expect(pushAvailability(env({ ios: true, standalone: true }))).toBe("ok");
    expect(pushAvailability(env())).toBe("ok");
    expect(pushAvailability(env({ hasPush: false }))).toBe("unsupported");
    expect(pushAvailability(env({ hasNotification: false }))).toBe("unsupported");
    expect(pushAvailability(env({ hasServiceWorker: false }))).toBe("unsupported");
  });

  it("erkennt iPhone, iPad und iPadOS (als Mac getarnt)", () => {
    expect(isIos("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)", "iPhone", 5)).toBe(true);
    expect(isIos("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", "MacIntel", 5)).toBe(true);
    expect(isIos("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", "MacIntel", 0)).toBe(false);
    expect(isIos("Mozilla/5.0 (Windows NT 10.0)", "Win32", 0)).toBe(false);
  });

  it("ordnet Fehler Übersetzungsschlüsseln zu", () => {
    expect(pushErrorKey(new PushError("denied"))).toBe("push.error.denied");
    expect(pushErrorKey(new Error("x"))).toBe("push.error.failed");
  });

  it("öffnet nur interne Seiten aus Push-Nachrichten", () => {
    expect(pushTarget("/berichte")).toBe("/berichte");
    expect(pushTarget("/berichte/abc-123?x=1")).toBe("/berichte/abc-123?x=1");
    for (const bad of ["https://evil.example/", "//evil.example", "javascript:alert(1)", 42, null, undefined, "berichte"]) {
      expect(pushTarget(bad)).toBe("/benachrichtigungen");
    }
  });

  it("liest die Push-Nutzlast robust", () => {
    expect(parsePushPayload({ title: "Health Analytics", body: "Dein Wochenbericht ist fertig.", tag: "report_ready", url: "/berichte" }))
      .toEqual({ title: "Health Analytics", body: "Dein Wochenbericht ist fertig.", tag: "report_ready", url: "/berichte" });
    expect(parsePushPayload(null)).toEqual({ title: "Health Analytics", body: "", tag: "health", url: "/benachrichtigungen" });
    expect(parsePushPayload({ title: "x".repeat(500), body: 5, url: "https://x.example" }).title.length).toBe(120);
  });
});
