import { cn } from "@/lib/utils";

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "animate-pulse rounded-lg bg-[#ECEBE6] dark:bg-[#22221F]",
        className
      )}
    />
  );
}
