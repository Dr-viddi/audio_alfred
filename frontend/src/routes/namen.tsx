import { createFileRoute } from "@tanstack/react-router";
import { NamesPage } from "@/features/names/names-page";

export const Route = createFileRoute("/namen")({ component: NamesPage });
