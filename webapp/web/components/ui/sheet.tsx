"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

/**
 * Minimal controlled Sheet (side panel).
 * Caller manages open state via `open` + `onOpenChange`.
 */
export function Sheet({
  open,
  onOpenChange,
  side = "right",
  className,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  side?: "left" | "right";
  className?: string;
  children: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex" onClick={() => onOpenChange(false)}>
      <div className="absolute inset-0 bg-black/40 backdrop-blur-sm" />
      <div
        onClick={(e) => e.stopPropagation()}
        className={cn(
          "relative z-10 h-full w-full max-w-md bg-white shadow-premium",
          side === "right" ? "ml-auto" : "mr-auto",
          className
        )}
      >
        {children}
      </div>
    </div>
  );
}
