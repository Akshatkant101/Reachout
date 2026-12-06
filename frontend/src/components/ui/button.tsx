import * as React from "react";
import { cn } from "@/lib/utils";

type Variant = "primary" | "secondary" | "outline" | "ghost" | "danger";
type Size = "sm" | "md" | "lg" | "icon";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
}

const VARIANT_CLASSES: Record<Variant, string> = {
  primary:
    "bg-[#2A6F68] text-white font-medium hover:bg-[#235D57] focus-visible:ring-[#2A6F68]/40 dark:bg-[#35867E] dark:hover:bg-[#2D756E]",
  secondary:
    "bg-[#F1F0EC] text-[#1A1A18] hover:bg-[#E7E6E0] border border-[#E2E1DC] dark:bg-[#22221F] dark:text-[#F2F2EE] dark:border-[#32322E] dark:hover:bg-[#2C2C28]",
  outline:
    "bg-white text-[#1A1A18] border border-[#E2E1DC] hover:bg-[#F5F5F2] dark:bg-[#161614] dark:text-[#F2F2EE] dark:border-[#2A2A27] dark:hover:bg-[#1E1E1B]",
  ghost:
    "bg-transparent text-[#6B6B66] hover:text-[#1A1A18] hover:bg-[#F1F0EC] dark:text-[#9A9A92] dark:hover:text-[#F2F2EE] dark:hover:bg-[#22221F]",
  danger:
    "bg-red-50 text-red-700 border border-red-200 hover:bg-red-100 dark:bg-red-950/40 dark:text-red-300 dark:border-red-900/60",
};

const SIZE_CLASSES: Record<Size, string> = {
  sm: "h-8 px-3 text-[13px] rounded-lg gap-1.5",
  md: "h-9 px-3.5 text-[14px] rounded-lg gap-2",
  lg: "h-10 px-4 text-[14px] rounded-lg gap-2",
  icon: "h-8 w-8 rounded-lg justify-center",
};

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "primary", size = "md", type = "button", ...props }, ref) => (
    <button
      ref={ref}
      type={type}
      className={cn(
        "inline-flex items-center justify-center whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 disabled:pointer-events-none disabled:opacity-45",
        VARIANT_CLASSES[variant],
        SIZE_CLASSES[size],
        className
      )}
      {...props}
    />
  )
);
Button.displayName = "Button";
