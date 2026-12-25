import type { ReactNode } from "react";

interface SettingsRowProps {
  title: string;
  description: ReactNode;
  action: ReactNode;
  /** Shown below, for example results. */
  children?: ReactNode;
}

export function SettingsRow({ title, description, action, children }: SettingsRowProps) {
  return (
    <section className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-5 gap-y-3 py-4">
      <div>
        <h2 className="font-semibold">{title}</h2>
        <div className="text-sm text-muted-foreground">{description}</div>
      </div>
      {action}
      {children && <div className="col-span-2">{children}</div>}
    </section>
  );
}
