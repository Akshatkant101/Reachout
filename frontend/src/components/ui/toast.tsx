"use client";

import React, { createContext, useCallback, useContext, useState } from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { cn } from "@/lib/utils";

type ToastKind = "success" | "error" | "info";

interface ToastItem {
  id: number;
  title: string;
  description?: string;
  kind: ToastKind;
}

interface ToastContextValue {
  toast: (opts: { title: string; description?: string; kind?: ToastKind }) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: number) => {
    setItems((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const toast = useCallback(
    ({ title, description, kind = "info" }: { title: string; description?: string; kind?: ToastKind }) => {
      const id = Date.now() + Math.floor(Math.random() * 1000);
      setItems((prev) => [...prev, { id, title, description, kind }]);
      setTimeout(() => dismiss(id), 4000);
    },
    [dismiss]
  );

  return (
    <ToastContext.Provider value={{ toast }}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0"
      >
        {items.map((item) => (
          <div
            key={item.id}
            role="status"
            className={cn(
              "pointer-events-auto flex items-start gap-3 rounded-xl border bg-white p-3.5 shadow-lg shadow-black/5 dark:bg-[#161614] dark:shadow-black/40",
              item.kind === "success" && "border-emerald-200 dark:border-emerald-900/60",
              item.kind === "error" && "border-red-200 dark:border-red-900/60",
              item.kind === "info" && "border-[#E8E7E3] dark:border-[#272724]"
            )}
          >
            {item.kind === "success" && <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />}
            {item.kind === "error" && <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600 dark:text-red-400" />}
            {item.kind === "info" && <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#2A6F68]" />}
            <div className="min-w-0 flex-1">
              <p className="text-[13px] font-medium text-[#1A1A18] dark:text-[#F2F2EE]">{item.title}</p>
              {item.description && <p className="mt-0.5 text-[12px] text-[#6B6B66] dark:text-[#9A9A92]">{item.description}</p>}
            </div>
            <button
              onClick={() => dismiss(item.id)}
              aria-label="Dismiss notification"
              className="rounded p-0.5 text-[#9A9A92] hover:bg-[#F1F0EC] hover:text-[#1A1A18] dark:hover:bg-[#22221F] dark:hover:text-[#F2F2EE]"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used within ToastProvider");
  }
  return ctx;
}
