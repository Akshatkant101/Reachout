"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowLeft, Loader2, Mail, MapPin } from "lucide-react";
import {
  draftEmail,
  FounderSummary,
  getFounder,
  getMatches,
  getStoredUserId,
  MatchItem,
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

export default function FounderProfilePage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { toast } = useToast();
  const founderId = Number(params.id);

  const [founder, setFounder] = useState<FounderSummary | null>(null);
  const [match, setMatch] = useState<MatchItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [drafting, setDrafting] = useState(false);

  useEffect(() => {
    if (!Number.isFinite(founderId)) {
      setLoading(false);
      return;
    }
    const userId = getStoredUserId();
    Promise.all([
      getFounder(founderId),
      userId ? getMatches(userId).catch(() => []) : Promise.resolve([]),
    ])
      .then(([f, allMatches]) => {
        setFounder(f);
        setMatch(allMatches.find((m) => m.founder_id === founderId) || null);
      })
      .catch((err) => {
        toast({
          title: "Failed to load founder",
          description: err instanceof Error ? err.message : undefined,
          kind: "error",
        });
      })
      .finally(() => setLoading(false));
  }, [founderId, toast]);

  async function handleDraft() {
    if (!founder) return;
    const userId = getStoredUserId();
    if (!match && !userId) {
      router.push("/onboarding");
      return;
    }
    setDrafting(true);
    try {
      const email = match
        ? await draftEmail({ match_id: match.id })
        : await draftEmail({ user_id: userId!, founder_id: founder.id });
      toast({ title: "Draft created", kind: "success" });
      router.push(`/compose/${email.id}`);
    } catch (err) {
      toast({
        title: "Could not draft email",
        description: err instanceof Error ? err.message : undefined,
        kind: "error",
      });
      setDrafting(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-32" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }

  if (!founder) {
    return (
      <Card className="p-10 text-center">
        <p className="text-[15px]">Founder not found.</p>
        <Link href="/matches" className="mt-3 inline-block text-[13px] font-medium text-[#2A6F68]">
          ← Back to Matches
        </Link>
      </Card>
    );
  }

  const s = founder.startup;
  const emailStatus = founder.email_status || "unverified";

  return (
    <div className="space-y-6">
      <Link
        href="/matches"
        className="inline-flex items-center gap-1.5 text-[13px] text-[#6B6B66] hover:text-[#1A1A18] dark:text-[#9A9A92] dark:hover:text-[#F2F2EE]"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Matches
      </Link>

      <Card className="divide-y divide-[#E8E7E3] dark:divide-[#272724]">
        {/* Header */}
        <div className="flex flex-wrap items-start justify-between gap-4 p-6">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-[28px] font-semibold leading-tight tracking-tight">
                {founder.name}
              </h1>
              <Badge variant={emailStatusVariant(emailStatus)}>{emailStatus}</Badge>
            </div>
            <p className="text-[15px] text-[#6B6B66] dark:text-[#9A9A92]">
              {founder.role} at <span className="font-medium text-[#1A1A18] dark:text-[#F2F2EE]">{s.name}</span>
            </p>
            <div className="flex flex-wrap items-center gap-2 text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
              <span>{s.sector}</span>
              <span>·</span>
              <span>{s.stage}</span>
              <span>·</span>
              <span className="inline-flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5" />
                {s.city}
              </span>
              <span>·</span>
              <span>{s.domain}</span>
            </div>
          </div>

          <Button onClick={handleDraft} disabled={drafting}>
            {drafting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Mail className="h-4 w-4" />}
            Draft email
          </Button>
        </div>

        {/* Why you match */}
        {match && (
          <div className="flex flex-wrap items-center justify-between gap-4 bg-[#FAF9F6] px-6 py-4 dark:bg-[#131311]">
            <div>
              <p className="text-[13px] font-medium text-[#6B6B66] dark:text-[#9A9A92]">
                Why you match
              </p>
              <p className="mt-0.5 text-[14px]">{match.reasons}</p>
            </div>
            <div className="text-right">
              <span className="text-[13px] font-medium">{strengthLabel(match)}</span>
              <span className="ml-2 font-mono text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                {Math.round(match.score * 100)}%
              </span>
            </div>
          </div>
        )}

        {/* Background & Startup in clean two-column divided layout */}
        <div className="grid divide-y divide-[#E8E7E3] dark:divide-[#272724] md:grid-cols-2 md:divide-x md:divide-y-0">
          <div className="space-y-4 p-6">
            <h2 className="text-[15px] font-semibold">Founder background</h2>
            <p className="text-[15px] leading-relaxed text-[#3D3D39] dark:text-[#D5D5CE]">
              {founder.bio}
            </p>
            <dl className="space-y-2.5 border-t border-[#E8E7E3] pt-4 text-[13px] dark:border-[#272724]">
              <div className="flex justify-between gap-4">
                <dt className="text-[#6B6B66] dark:text-[#9A9A92]">College</dt>
                <dd className="text-right font-medium">{founder.college || "—"}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-[#6B6B66] dark:text-[#9A9A92]">Past companies</dt>
                <dd className="text-right">{founder.past_companies || "—"}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-[#6B6B66] dark:text-[#9A9A92]">Skills</dt>
                <dd className="text-right">{founder.skills || "—"}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-[#6B6B66] dark:text-[#9A9A92]">Email</dt>
                <dd className="text-right">{founder.email || "—"}</dd>
              </div>
            </dl>
          </div>

          <div className="space-y-4 p-6">
            <h2 className="text-[15px] font-semibold">About {s.name}</h2>
            <div className="space-y-1.5">
              <p className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">What they build</p>
              <p className="text-[15px] leading-relaxed text-[#3D3D39] dark:text-[#D5D5CE]">
                {s.description}
              </p>
            </div>
            <div className="space-y-1.5 border-t border-[#E8E7E3] pt-4 dark:border-[#272724]">
              <p className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">Why work here</p>
              <p className="text-[15px] leading-relaxed text-[#3D3D39] dark:text-[#D5D5CE]">
                {s.why_work_here}
              </p>
            </div>
          </div>
        </div>
      </Card>
    </div>
  );
}
