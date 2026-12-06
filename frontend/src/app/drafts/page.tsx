"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { getStoredUserId, listOutreach, OutreachItem } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";

function statusVariant(item: OutreachItem): "teal" | "zinc" {
  return item.email_status === "sent" ? "teal" : "zinc";
}

export default function DraftsPage() {
  const { toast } = useToast();
  const [items, setItems] = useState<OutreachItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const userId = getStoredUserId();
    listOutreach(userId)
      .then(setItems)
      .catch((err) => {
        toast({
          title: "Could not load drafts",
          description: err instanceof Error ? err.message : undefined,
          kind: "error",
        });
      })
      .finally(() => setLoading(false));
  }, [toast]);

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-9 w-40" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight tracking-tight">Drafts</h1>
          <p className="mt-1 text-[15px] text-[#6B6B66] dark:text-[#9A9A92]">
            Review, edit, and send your drafted emails.
          </p>
        </div>
        <Link href="/matches">
          <Button variant="outline">Browse matches</Button>
        </Link>
      </div>

      <Card>
        {items.length === 0 ? (
          <div className="px-6 py-12 text-center">
            <p className="text-[15px] font-medium">No drafts yet</p>
            <p className="mt-1 text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
              Pick a founder from Matches to generate your first email.
            </p>
            <Link href="/matches" className="mt-4 inline-block">
              <Button>Go to Matches</Button>
            </Link>
          </div>
        ) : (
          <div className="divide-y divide-[#E8E7E3] dark:divide-[#272724]">
            {items.map((item) => (
              <Link
                key={item.id}
                href={`/compose/${item.email_id}`}
                className="flex flex-wrap items-center justify-between gap-4 px-5 py-4 transition-colors hover:bg-[#FAF9F6] dark:hover:bg-[#1B1B18]"
              >
                <div className="min-w-0 flex-1 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[15px] font-medium">{item.founder_name}</span>
                    <span className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                      · {item.startup_name}
                    </span>
                    <Badge variant={statusVariant(item)}>{item.email_status}</Badge>
                  </div>
                  <p className="truncate text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                    {item.subject}
                  </p>
                </div>

                <span className="inline-flex items-center gap-1 text-[13px] font-medium text-[#2A6F68] dark:text-[#4BA39A]">
                  Open
                  <ArrowUpRight className="h-3.5 w-3.5" />
                </span>
              </Link>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
