"use client";

import type { ReactNode } from "react";

import Magnet from "@/components/effects/Magnet";

/** A gentle pull toward the pointer for the main call to action (React Bits Magnet). */
export function Magnetic({ children }: { children: ReactNode }) {
  return (
    <Magnet padding={40} magnetStrength={6} maxOffset={8}>
      {children}
    </Magnet>
  );
}
