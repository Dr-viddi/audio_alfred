import { z } from "zod";

/** Accepts the plain number or a copied profile link; empty means Deezer is not used. */
export function parseDeezerId(input: string): string | null {
  const text = input.trim();
  if (text === "" || /^\d+$/.test(text)) {
    return text;
  }
  return text.match(/deezer\.com\/(?:[a-z]{2}\/)?profile\/(\d+)/i)?.[1] ?? null;
}

export const settingsSchema = z.object({
  music_dir: z.string().trim().min(1, "Bitte einen Ordner angeben."),
  youtube_enabled: z.boolean(),
  deezer_user_id: z.string().transform((value, context) => {
    const id = parseDeezerId(value);
    if (id === null) {
      context.addIssue({
        code: "custom",
        message: "Das ist weder eine Zahl noch ein Deezer-Profil-Link.",
      });
      return z.NEVER;
    }
    return id;
  }),
});
