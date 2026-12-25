import { expect, it } from "vitest";
import { errorMessage } from "./client";

it("shows the message from the backend", () => {
  expect(errorMessage({ detail: "Kein Cover vorhanden." })).toBe("Kein Cover vorhanden.");
  expect(errorMessage({ detail: [{ msg: "zu kurz", loc: ["x"] }] })).toBe(
    "Ungültige Eingabe: zu kurz",
  );
  expect(errorMessage(new TypeError("Failed to fetch"))).toContain("Alfred antwortet nicht");
});
