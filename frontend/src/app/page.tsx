"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, Loader2, Upload } from "lucide-react";
import {
  ApiError,
  clearStoredUserId,
  draftEmail,
  getMatches,
  getStoredUserId,
  listOutreach,
  MatchItem,
  OutreachItem,
} from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";

function emailStatusVariant(status: string): "emerald" | "amber" | "zinc" {
  if (status === "verified") return "emerald";
  if (status === "likely") return "amber";
  return "zinc";
}

function strengthLabel(m: MatchItem): string {
  const raw = m.label || (m.score >= 0.75 ? "Strong" : m.score >= 0.5 ? "Good" : "Possible");
  return raw === "Weak" ? "Possible" : raw;
}

function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export default function OverviewPage() {
  const router = useRouter();
  const { toast } = useToast();

  const [userId, setUserId] = useState<number | null>(null);
  const [matches, setMatches] = useState<MatchItem[]>([]);
  const [outreach, setOutreach] = useState<OutreachItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [draftingId, setDraftingId] = useState<number | null>(null);

  useEffect(() => {
    const id = getStoredUserId();
    setUserId(id);
    if (!id) {
      setLoading(false);
      return;
    }

    Promise.all([getMatches(id), listOutreach(id)])
      .then(([m, o]) => {
        setMatches(m);
        setOutreach(o);
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 404) {
          clearStoredUserId();
          setUserId(null);
          window.dispatchEvent(new Event("reachout-profile-updated"));
          return;
        }
        toast({
          title: "Could not load overview",
          description: err instanceof Error ? err.message : "Check backend connection",
          kind: "error",
        });
      })
      .finally(() => setLoading(false));
  }, [toast]);

  async function handleDraft(matchId: number) {
    setDraftingId(matchId);
    try {
      const email = await draftEmail({ match_id: matchId });
      toast({ title: "Draft created", kind: "success" });
      router.push(`/compose/${email.id}`);
    } catch (err) {
      toast({
        title: "Failed to draft email",
        description: err instanceof Error ? err.message : undefined,
        kind: "error",
      });
      setDraftingId(null);
    }
  }

  const totalMatched = matches.length;
  const totalDrafted = outreach.length;
  const totalSent = outreach.filter((o) => o.email_status === "sent" || o.stage !== "Drafted").length;
  const verifiedFounders = matches.filter((m) => m.founder.email_status === "verified").length;
  const verifiedRate = totalMatched > 0 ? Math.round((verifiedFounders / totalMatched) * 100) : 0;

  const topMatches = matches.slice(0, 6);
  const recentActivity = outreach.slice(0, 6);

  if (loading) {
    return (
      <div className="space-y-8">
        <Skeleton className="h-9 w-48" />
        <Skeleton className="h-24 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight tracking-tight">Overview</h1>
          <p className="mt-1 text-[15px] text-[#6B6B66] dark:text-[#9A9A92]">
            Your founder matches, drafts, and test-send activity.
          </p>
        </div>
        {!userId && (
          <Link href="/onboarding">
            <Button>
              <Upload className="h-4 w-4" />
              Add your background
            </Button>
          </Link>
        )}
      </div>

      {!userId && (
        <Card className="p-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1">
              <p className="text-[15px] font-medium">No profile loaded yet</p>
              <p className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                Upload a PDF CV or add your background manually to rank matching founders.
              </p>
            </div>
            <Link href="/onboarding">
              <Button>
                Get started
                <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
          </div>
        </Card>
      )}

      {/* Single divided summary strip instead of 4 separate boxes */}
      <Card>
        <div className="grid grid-cols-2 divide-y divide-[#E8E7E3] dark:divide-[#272724] lg:grid-cols-4 lg:divide-x lg:divide-y-0">
          <div className="p-5">
            <p className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">Founders matched</p>
            <p className="mt-1.5 font-mono text-2xl font-semibold">
              {userId ? totalMatched : "—"}
            </p>
          </div>
          <div className="p-5">
            <p className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">Emails drafted</p>
            <p className="mt-1.5 font-mono text-2xl font-semibold">
              {userId ? totalDrafted : "—"}
            </p>
          </div>
          <div className="p-5">
            <p className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">Test emails sent</p>
            <p className="mt-1.5 font-mono text-2xl font-semibold">
              {userId ? totalSent : "—"}
            </p>
          </div>
          <div className="p-5">
            <p className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">Verified email rate</p>
            <p className="mt-1.5 font-mono text-2xl font-semibold">
              {userId ? `${verifiedRate}%` : "—"}
            </p>
          </div>
        </div>
      </Card>

      <div className="grid gap-8 lg:grid-cols-3">
        {/* Top matches list */}
        <div className="space-y-3 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-[15px] font-semibold">Top matches</h2>
            <Link
              href="/matches"
              className="inline-flex items-center gap-1 text-[13px] font-medium text-[#2A6F68] hover:underline dark:text-[#4BA39A]"
            >
              View all
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          <Card>
            {topMatches.length === 0 ? (
              <div className="px-6 py-12 text-center">
                <p className="text-[15px] font-medium">No matches yet</p>
                <p className="mt-1 text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                  Add your background on My profile to see ranked founders.
                </p>
              </div>
            ) : (
              <div className="divide-y divide-[#E8E7E3] dark:divide-[#272724]">
                {topMatches.map((m) => {
                  const pct = Math.round(m.score * 100);
                  const emailStatus = m.founder.email_status || "unverified";
                  return (
                    <div
                      key={m.id}
                      className="flex flex-wrap items-center justify-between gap-4 px-5 py-4 transition-colors hover:bg-[#FAF9F6] dark:hover:bg-[#1B1B18]"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <Link
                            href={`/founder/${m.founder_id}`}
                            className="text-[15px] font-medium hover:text-[#2A6F68] dark:hover:text-[#4BA39A]"
                          >
                            {m.founder.name}
                          </Link>
                          <span className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                            {m.founder.role} · {m.founder.startup.name}
                          </span>
                        </div>
                        <p className="mt-0.5 truncate text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                          {m.reasons}
                        </p>
                      </div>

                      <div className="flex items-center gap-3">
                        <div className="text-right">
                          <span className="text-[13px] font-medium">{strengthLabel(m)}</span>
                          <span className="ml-1.5 font-mono text-[12px] text-[#6B6B66] dark:text-[#9A9A92]">
                            {pct}%
                          </span>
                        </div>
                        <Badge variant={emailStatusVariant(emailStatus)}>{emailStatus}</Badge>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={draftingId === m.id}
                          onClick={() => handleDraft(m.id)}
                        >
                          {draftingId === m.id ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            "Draft"
                          )}
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>

        {/* Recent activity feed (no extra card boxes per item, just clean dividers) */}
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-[15px] font-semibold">Recent activity</h2>
            <Link
              href="/tracker"
              className="inline-flex items-center gap-1 text-[13px] font-medium text-[#2A6F68] hover:underline dark:text-[#4BA39A]"
            >
              Tracker
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {recentActivity.length === 0 ? (
            <div className="border-t border-[#E8E7E3] pt-6 text-[13px] text-[#6B6B66] dark:border-[#272724] dark:text-[#9A9A92]">
              No outreach activity yet.
            </div>
          ) : (
            <div className="divide-y divide-[#E8E7E3] border-t border-[#E8E7E3] dark:divide-[#272724] dark:border-[#272724]">
              {recentActivity.map((item) => (
                <Link
                  key={item.id}
                  href={`/compose/${item.email_id}`}
                  className="block py-3.5 transition-colors hover:opacity-80"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[13px] font-medium">{item.founder_name}</span>
                    <span className="font-mono text-[12px] text-[#6B6B66] dark:text-[#9A9A92]">
                      {formatTime(item.updated_at)}
                    </span>
                  </div>
                  <p className="mt-0.5 truncate text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                    {item.stage} · {item.subject}
                  </p>
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
