import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { TelegramSettings as TelegramState } from "@/api/generated";
import { getSettingsQueryKey } from "@/api/generated/@tanstack/react-query.gen";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { SettingsRow } from "./settings-row";
import { TelegramAccessForm, TelegramConfirmForm } from "./telegram-forms";

type Step = "access" | "code" | "password";

export function TelegramSettings({ telegram }: { telegram: TelegramState }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState<Step>("access");

  const finish = () => {
    setOpen(false);
    queryClient.invalidateQueries({ queryKey: getSettingsQueryKey() });
  };

  return (
    <SettingsRow
      title="Telegram-Kanal"
      description={
        telegram.state === "ready" ? (
          <span className="text-success">Verbunden mit „{telegram.channel}“</span>
        ) : (
          "Teile Songs vom Handy in einen privaten Kanal. Alfred holt sie dort ab."
        )
      }
      action={
        <Dialog
          open={open}
          onOpenChange={(next) => {
            setOpen(next);
            setStep("access");
          }}
        >
          <DialogTrigger asChild>
            <Button variant="outline">
              {telegram.state === "ready" ? "Ändern" : "Einrichten"}
            </Button>
          </DialogTrigger>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Telegram verbinden</DialogTitle>
              <DialogDescription>
                {step === "access" ? (
                  <>
                    Lege in Telegram einen privaten Kanal an. Die beiden Zugangsdaten bekommst du
                    auf{" "}
                    <a
                      href="https://my.telegram.org"
                      target="_blank"
                      rel="noreferrer"
                      className="text-highlight underline underline-offset-4"
                    >
                      my.telegram.org
                    </a>{" "}
                    unter „API development tools“.
                  </>
                ) : step === "code" ? (
                  "Telegram hat dir einen Code geschickt. Du findest ihn in der Telegram-App."
                ) : (
                  "Dein Konto ist zusätzlich mit einem Passwort geschützt."
                )}
              </DialogDescription>
            </DialogHeader>
            {step === "access" ? (
              <TelegramAccessForm
                telegram={telegram}
                onCodeSent={() => setStep("code")}
                onReady={finish}
              />
            ) : (
              // The key gives the password step a fresh, empty form.
              <TelegramConfirmForm
                key={step}
                kind={step}
                onPasswordNeeded={() => setStep("password")}
                onReady={finish}
              />
            )}
          </DialogContent>
        </Dialog>
      }
    />
  );
}
