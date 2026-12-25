import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { z } from "zod";
import type { TelegramSettings } from "@/api/generated";
import {
  finishTelegramLoginMutation,
  requestTelegramCodeMutation,
} from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";

const accessSchema = z.object({
  api_id: z
    .string()
    .trim()
    .regex(/^[1-9]\d*$/, "Die api_id ist eine Zahl."),
  api_hash: z.string().trim(),
  channel: z.string().trim().min(1, "Wie heißt dein Kanal?"),
  phone: z
    .string()
    .trim()
    .regex(/^\+[\d ]{6,20}$/, "Bitte mit Ländervorwahl, zum Beispiel +49 170 1234567."),
});

interface AccessFormProps {
  telegram: TelegramSettings;
  onCodeSent: () => void;
  onReady: () => void;
}

export function TelegramAccessForm({ telegram, onCodeSent, onReady }: AccessFormProps) {
  const request = useMutation({
    ...requestTelegramCodeMutation(),
    onSuccess: ({ state }) => (state === "ready" ? onReady() : onCodeSent()),
  });
  const schema = telegram.api_hash_set
    ? accessSchema
    : accessSchema.extend({ api_hash: accessSchema.shape.api_hash.min(1, "Der api_hash fehlt.") });
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: {
      api_id: telegram.api_id?.toString() ?? "",
      api_hash: "",
      channel: telegram.channel,
      phone: "",
    },
  });

  return (
    <form
      noValidate
      onSubmit={handleSubmit(({ api_id, api_hash, channel, phone }) =>
        request.mutate({
          body: { api_id: Number(api_id), api_hash: api_hash || null, channel, phone },
        }),
      )}
    >
      <FieldGroup>
        <Field data-invalid={!!errors.channel}>
          <FieldLabel htmlFor="channel">Name des Kanals</FieldLabel>
          <Input id="channel" aria-invalid={!!errors.channel} {...register("channel")} />
          <FieldError errors={[errors.channel]} />
        </Field>
        <Field data-invalid={!!errors.api_id}>
          <FieldLabel htmlFor="api_id">api_id</FieldLabel>
          <Input
            id="api_id"
            inputMode="numeric"
            autoComplete="off"
            aria-invalid={!!errors.api_id}
            {...register("api_id")}
          />
          <FieldError errors={[errors.api_id]} />
        </Field>
        <Field data-invalid={!!errors.api_hash}>
          <FieldLabel htmlFor="api_hash">api_hash</FieldLabel>
          <Input
            id="api_hash"
            type="password"
            autoComplete="off"
            aria-invalid={!!errors.api_hash}
            {...register("api_hash")}
          />
          {telegram.api_hash_set && (
            <FieldDescription>Leer lassen, um den gespeicherten zu behalten.</FieldDescription>
          )}
          <FieldError errors={[errors.api_hash]} />
        </Field>
        <Field data-invalid={!!errors.phone}>
          <FieldLabel htmlFor="phone">Deine Telefonnummer bei Telegram</FieldLabel>
          <Input
            id="phone"
            type="tel"
            placeholder="+49 170 1234567"
            aria-invalid={!!errors.phone}
            {...register("phone")}
          />
          <FieldError errors={[errors.phone]} />
        </Field>
        {request.error && <QueryError title="Das hat nicht geklappt" error={request.error} />}
        <Button type="submit" disabled={request.isPending}>
          {request.isPending ? "Verbindet …" : "Code anfordern"}
        </Button>
      </FieldGroup>
    </form>
  );
}

const confirmSchema = z.object({ value: z.string().trim().min(1, "Bitte ausfüllen.") });

interface ConfirmFormProps {
  kind: "code" | "password";
  onPasswordNeeded: () => void;
  onReady: () => void;
}

export function TelegramConfirmForm({ kind, onPasswordNeeded, onReady }: ConfirmFormProps) {
  const login = useMutation({
    ...finishTelegramLoginMutation(),
    onSuccess: ({ state }) => (state === "ready" ? onReady() : onPasswordNeeded()),
  });
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm({ resolver: zodResolver(confirmSchema), defaultValues: { value: "" } });
  const isCode = kind === "code";

  return (
    <form
      noValidate
      onSubmit={handleSubmit(({ value }) =>
        login.mutate({ body: isCode ? { code: value } : { password: value } }),
      )}
    >
      <FieldGroup>
        <Field data-invalid={!!errors.value}>
          <FieldLabel htmlFor="value">{isCode ? "Code" : "Telegram-Passwort"}</FieldLabel>
          <Input
            id="value"
            type={isCode ? "text" : "password"}
            inputMode={isCode ? "numeric" : undefined}
            autoComplete={isCode ? "one-time-code" : "off"}
            aria-invalid={!!errors.value}
            {...register("value")}
          />
          <FieldError errors={[errors.value]} />
        </Field>
        {login.error && <QueryError title="Anmeldung fehlgeschlagen" error={login.error} />}
        <Button type="submit" disabled={login.isPending}>
          {login.isPending ? "Prüft …" : "Anmelden"}
        </Button>
      </FieldGroup>
    </form>
  );
}
