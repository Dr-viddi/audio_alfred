import { createFileRoute } from "@tanstack/react-router";
import { ShazamPage } from "@/features/shazam/shazam-page";

export const Route = createFileRoute("/shazam")({ component: ShazamPage });
