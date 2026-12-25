import { z } from "zod";

// The backend serves the frontend itself, so relative URLs are enough and no login is needed.

const messageError = z.object({ detail: z.string() });
const validationError = z.object({ detail: z.array(z.object({ msg: z.string() })) });

/** Turns whatever the generated client throws into a sentence for the user. */
export function errorMessage(error: unknown): string {
  const message = messageError.safeParse(error);
  if (message.success) {
    return message.data.detail;
  }
  const validation = validationError.safeParse(error);
  if (validation.success) {
    return `Ungültige Eingabe: ${validation.data.detail.map((d) => d.msg).join(", ")}`;
  }
  return "Alfred antwortet nicht. Läuft das Alfred-Fenster noch?";
}

export const songAudioUrl = (id: number) => `/api/songs/${id}/audio`;
export const songCoverUrl = (id: number) => `/api/songs/${id}/cover`;
