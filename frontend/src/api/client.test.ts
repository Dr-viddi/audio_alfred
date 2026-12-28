import { expect, it } from "vitest";
import { errorMessage } from "./client";

it("shows the message from the backend", () => {
  expect(errorMessage({ detail: "Kein Cover vorhanden." })).toBe("Kein Cover vorhanden.");
  expect(errorMessage({ detail: [{ msg: "zu kurz", loc: ["x"] }] })).toBe(
    "Ungültige Eingabe: zu kurz",
  );
});

it("tells a closed Alfred from an error inside it", () => {
  expect(errorMessage(new TypeError("Failed to fetch"))).toContain("Alfred läuft nicht");
  expect(errorMessage("Internal Server Error")).toContain("ist ein Fehler aufgetreten");
  expect(errorMessage({})).toContain("ist ein Fehler aufgetreten");
});
