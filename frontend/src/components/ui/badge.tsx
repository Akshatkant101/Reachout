import * as React from "react";
import { cn } from "@/lib/utils";

type BadgeVariant = "default" | "teal" | "emerald" | "amber" | "red" | "zinc";

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

const BADGE_CLASSES: Record<BadgeVariant, string> = {
  default:
    "border-[#E5E4DF] bg-[#F5F4F0] text-[#575752] dark:border-[#2D2D29] dark:bg-[#1E1E1B] dark:text-[#A3A39B]",
  teal:
    "border-[#2A6F68]/25 bg-[#2A6F68]/10 text-[#2A6F68] dark:border-[#4BA39A]/30 dark:bg-[#2A6F68]/20 dark:text-[#7AC4BC]",
  emerald:
    "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/50 dark:text-emerald-300",
  amber:
    "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900/60 dark:bg-amber-950/50 dark:text-amber-300",
  red:
    "border-red-200 bg-red-50 text-red-700 dark:border-red-900/60 dark:bg-red-950/50 dark:text-red-300",
  zinc:
    "border-[#E5E4DF] bg-[#F5F4F0] text-[#6B6B66] dark:border-[#2D2D29] dark:bg-[#1E1E1B] dark:text-[#8E8E86]",
};

export function Badge({ className, variant = "default", ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[12px] font-medium leading-4",
        BADGE_CLASSES[variant],
        className
      )}
      {...props}
    />
  );
}
