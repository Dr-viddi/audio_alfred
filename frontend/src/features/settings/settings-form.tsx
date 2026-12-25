import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Controller, useForm } from "react-hook-form";
import type { Settings } from "@/api/generated";
import {
  getSettingsQueryKey,
  openMusicFolderMutation,
  updateSettingsMutation,
} from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import { Button } from "@/components/ui/button";
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { settingsSchema } from "./settings-schema";

export function SettingsForm({ settings }: { settings: Settings }) {
  const queryClient = useQueryClient();
  const openFolder = useMutation(openMusicFolderMutation());
  const save = useMutation({
    ...updateSettingsMutation(),
    onSuccess: (saved) => queryClient.setQueryData(getSettingsQueryKey(), saved),
  });
  const { music_dir, youtube_enabled, deezer_user_id } = settings;
  const {
    control,
    register,
    handleSubmit,
    formState: { errors, isDirty },
  } = useForm({
    resolver: zodResolver(settingsSchema),
    // Follows the saved settings, so the form is clean again after saving.
    values: { music_dir, youtube_enabled, deezer_user_id },
  });

  return (
    <form onSubmit={handleSubmit((body) => save.mutate({ body }))} noValidate>
      <FieldGroup>
        <Field data-invalid={!!errors.music_dir}>
          <FieldLabel htmlFor="music_dir">Musikordner</FieldLabel>
          <div className="flex gap-2.5">
            <Input
              id="music_dir"
              className="bg-card"
              aria-invalid={!!errors.music_dir}
              {...register("music_dir")}
            />
            <Button type="button" variant="outline" onClick={() => openFolder.mutate({})}>
              Ordner öffnen
            </Button>
          </div>
          <FieldDescription>
            Hier landen deine Songs. Bereits geladene bleiben, wo sie sind.
          </FieldDescription>
          <FieldError errors={[errors.music_dir]} />
        </Field>

        <Controller
          control={control}
          name="youtube_enabled"
          render={({ field }) => (
            <Field orientation="horizontal">
              <FieldContent>
                <FieldLabel htmlFor="youtube_enabled">YouTube „Später ansehen“</FieldLabel>
                <FieldDescription>Dafür musst du in Firefox angemeldet sein.</FieldDescription>
              </FieldContent>
              <Switch
                id="youtube_enabled"
                ref={field.ref}
                checked={field.value}
                onCheckedChange={field.onChange}
                onBlur={field.onBlur}
              />
            </Field>
          )}
        />

        <Field data-invalid={!!errors.deezer_user_id}>
          <FieldLabel htmlFor="deezer_user_id">Deezer-Favoriten</FieldLabel>
          <Input
            id="deezer_user_id"
            className="bg-card"
            placeholder="Deine Deezer-ID oder der Link zu deinem Profil"
            aria-invalid={!!errors.deezer_user_id}
            {...register("deezer_user_id")}
          />
          <FieldDescription>
            Die Zahl steht in der Adresse deines Profils. Leer lassen, wenn du Deezer nicht nutzt.
          </FieldDescription>
          <FieldError errors={[errors.deezer_user_id]} />
        </Field>

        {save.error && <QueryError title="Nicht gespeichert" error={save.error} />}
        {openFolder.error && <QueryError title="Nicht geöffnet" error={openFolder.error} />}
        <div className="flex items-center gap-4">
          <Button type="submit" disabled={!isDirty || save.isPending}>
            Speichern
          </Button>
          <p role="status" className="text-sm text-success">
            {save.isSuccess && !isDirty && "Gespeichert"}
          </p>
        </div>
      </FieldGroup>
    </form>
  );
}
