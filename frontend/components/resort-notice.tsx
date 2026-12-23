"use client";

import { LoaderCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import type { ResortStatus } from "@/lib/types";

const REFRESH_MS = 3000;

/** Shown while stories are being re-sorted; reloads the page data until that is done. */
export function ResortNotice({ status }: { status: ResortStatus }) {
  const router = useRouter();
  const { running } = status;

  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => router.refresh(), REFRESH_MS);
    return () => clearInterval(timer);
  }, [running, router]);

  return (
    <div role="status">
      {running && (
        <p className="animate-fade mb-6 flex items-center gap-2.5 rounded-full border border-line bg-surface px-4 py-2.5 text-caption">
          <LoaderCircle aria-hidden className="size-4 animate-spin text-muted" />
          Sorting recent stories into your categories. This page updates by itself.
        </p>
      )}
    </div>
  );
}
