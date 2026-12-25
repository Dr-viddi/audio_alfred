import { createFileRoute } from "@tanstack/react-router";
import { FailedPage } from "@/features/failed/failed-page";

export const Route = createFileRoute("/fehlgeschlagen")({ component: FailedPage });
