import * as React from "react";
import { cn } from "@/lib/utils";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input
      ref={ref}
      className={cn(
        "flex h-9 w-full rounded-lg border border-[#E2E1DC] bg-white px-3 py-1.5 text-[14px] text-[#1A1A18] placeholder:text-[#9A9A92] transition-colors focus:border-[#2A6F68] focus:outline-none focus:ring-2 focus:ring-[#2A6F68]/15 disabled:cursor-not-allowed disabled:opacity-50 dark:border-[#2A2A27] dark:bg-[#111110] dark:text-[#F2F2EE] dark:placeholder:text-[#6B6B66] dark:focus:border-[#4BA39A]",
        className
      )}
      {...props}
    />
  )
);
Input.displayName = "Input";

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn(
      "flex w-full rounded-lg border border-[#E2E1DC] bg-white px-3 py-2 text-[15px] text-[#1A1A18] placeholder:text-[#9A9A92] transition-colors focus:border-[#2A6F68] focus:outline-none focus:ring-2 focus:ring-[#2A6F68]/15 disabled:cursor-not-allowed disabled:opacity-50 dark:border-[#2A2A27] dark:bg-[#111110] dark:text-[#F2F2EE] dark:placeholder:text-[#6B6B66] dark:focus:border-[#4BA39A]",
      className
    )}
    {...props}
  />
));
Textarea.displayName = "Textarea";
