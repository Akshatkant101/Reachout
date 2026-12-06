"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { Loader2, Search } from "lucide-react";
import {
  ApiError,
  clearStoredUserId,
  draftEmail,
  getMatches,
  getStoredUserId,
  MatchItem,
} from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";

type SortKey = "score" | "founder" | "startup";

const AVATAR_TONES = [
  "bg-[#E3EFEA] text-[#235D57] dark:bg-[#1E3530] dark:text-[#8AD3C9]",
  "bg-[#E7EBF5] text-[#2F4B7C] dark:bg-[#1E2738] dark:text-[#9AB4E3]",
  "bg-[#F3EAE2] text-[#7A4E2D] dark:bg-[#33251B] dark:text-[#E0B18B]",
  "bg-[#ECE9F3] text-[#4E3D75] dark:bg-[#272236] dark:text-[#BEB0E3]",
  "bg-[#EBECE8] text-[#45473E] dark:bg-[#242621] dark:text-[#C5C7BC]",
];

function getInitials(name: string): string {
  const parts = name.replace(/\(.*?\)/g, "").trim().split(/\s+/);
  return parts
    .slice(0, 2)
    .map((p) => p[0] || "")
    .join("")
    .toUpperCase();
}

function getAvatarTone(name: string): string {
  let hash = 0;
  for (let i = 0; i < name.length; i++) {
    hash = (hash * 31 + name.charCodeAt(i)) % AVATAR_TONES.length;
  }
  return AVATAR_TONES[Math.abs(hash) % AVATAR_TONES.length];
}

function emailStatusVariant(status: string): "emerald" | "amber" | "zinc" {
  if (status === "verified") return "emerald";
  if (status === "likely") return "amber";
  return "zinc";
}

function strengthLabel(m: MatchItem): "Strong" | "Good" | "Possible" {
  const raw = m.label || (m.score >= 0.75 ? "Strong" : m.score >= 0.5 ? "Good" : "Possible");
  if (raw === "Strong") return "Strong";
  if (raw === "Good") return "Good";
  return "Possible";
}

function MatchesContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { toast } = useToast();

  const [userId, setUserId] = useState<number | null>(null);
  const [matches, setMatches] = useState<MatchItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [draftingMatchId, setDraftingMatchId] = useState<number | null>(null);

  const [query, setQuery] = useState(searchParams.get("q") || "");
  const [sectorFilter, setSectorFilter] = useState("All");
  const [cityFilter, setCityFilter] = useState("All");
  const [emailFilter, setEmailFilter] = useState("All");
  const [sortBy, setSortBy] = useState<SortKey>("score");

  useEffect(() => {
    setQuery(searchParams.get("q") || "");
  }, [searchParams]);

  useEffect(() => {
    const id = getStoredUserId();
    setUserId(id);
    if (!id) {
      setLoading(false);
      return;
    }
    getMatches(id)
      .then(setMatches)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 404) {
          clearStoredUserId();
          setUserId(null);
          window.dispatchEvent(new Event("reachout-profile-updated"));
          return;
        }
        toast({
          title: "Failed to load matches",
          description: err instanceof Error ? err.message : undefined,
          kind: "error",
        });
      })
      .finally(() => setLoading(false));
  }, [toast]);

  const sectors = useMemo(() => {
    const set = new Set(matches.map((m) => m.founder.startup.sector).filter(Boolean));
    return ["All", ...Array.from(set).sort()];
  }, [matches]);

  const cities = useMemo(() => {
    const set = new Set(matches.map((m) => m.founder.startup.city).filter(Boolean));
    return ["All", ...Array.from(set).sort()];
  }, [matches]);

  const emailStatuses = useMemo(() => {
    const set = new Set(matches.map((m) => m.founder.email_status || "unverified"));
    return ["All", ...Array.from(set).sort()];
  }, [matches]);

  const showEmailFilter = emailStatuses.length > 2;

  const filteredAndSorted = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = matches.filter((m) => {
      if (sectorFilter !== "All" && m.founder.startup.sector !== sectorFilter) return false;
      if (cityFilter !== "All" && m.founder.startup.city !== cityFilter) return false;
      if (emailFilter !== "All" && (m.founder.email_status || "unverified") !== emailFilter) {
        return false;
      }
      if (!q) return true;
      const haystack = [
        m.founder.name,
        m.founder.role,
        m.founder.college,
        m.founder.skills,
        m.founder.startup.name,
        m.founder.startup.sector,
        m.founder.startup.city,
        m.reasons,
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });

    return [...filtered].sort((a, b) => {
      if (sortBy === "score") return b.score - a.score;
      if (sortBy === "founder") return a.founder.name.localeCompare(b.founder.name);
      return a.founder.startup.name.localeCompare(b.founder.startup.name);
    });
  }, [matches, sectorFilter, cityFilter, emailFilter, query, sortBy]);

  async function handleDraft(e: React.MouseEvent, matchId: number) {
    e.stopPropagation();
    setDraftingMatchId(matchId);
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
      setDraftingMatchId(null);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-9 w-48" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-96 w-full rounded-xl" />
      </div>
    );
  }

  if (!userId) {
    return (
      <Card className="p-10 text-center">
        <h1 className="text-[20px] font-semibold">No profile loaded yet</h1>
        <p className="mt-1.5 text-[14px] text-[#6B6B66] dark:text-[#9A9A92]">
          Upload your CV or add your background to see ranked founder matches.
        </p>
        <Link href="/onboarding" className="mt-5 inline-block">
          <Button>Add your background</Button>
        </Link>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-[24px] font-semibold leading-tight tracking-tight sm:text-[28px]">
            Matches
          </h1>
          <p className="mt-1 text-[14px] text-[#6B6B66] dark:text-[#9A9A92] sm:text-[15px]">
            Founders ranked by profile similarity and shared background.
          </p>
        </div>
        <span className="text-[13px] font-medium text-[#6B6B66] dark:text-[#9A9A92]">
          {filteredAndSorted.length} {filteredAndSorted.length === 1 ? "founder" : "founders"}
        </span>
      </div>

      {/* Responsive filter bar */}
      <div className="flex flex-col gap-2.5 md:flex-row md:items-center">
        <div className="relative w-full md:min-w-[220px] md:flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-[#9A9A92]" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by founder, startup, or reason..."
            aria-label="Filter matches"
            className="pl-8"
          />
        </div>

        <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap sm:items-center">
          <select
            aria-label="Filter by sector"
            value={sectorFilter}
            onChange={(e) => setSectorFilter(e.target.value)}
            className="h-9 w-full rounded-lg border border-[#E2E1DC] bg-white px-3 text-[13px] text-[#1A1A18] focus:border-[#2A6F68] focus:outline-none dark:border-[#2A2A27] dark:bg-[#161614] dark:text-[#F2F2EE] sm:w-auto"
          >
            {sectors.map((sec) => (
              <option key={sec} value={sec}>
                {sec === "All" ? "All sectors" : sec}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by city"
            value={cityFilter}
            onChange={(e) => setCityFilter(e.target.value)}
            className="h-9 w-full rounded-lg border border-[#E2E1DC] bg-white px-3 text-[13px] text-[#1A1A18] focus:border-[#2A6F68] focus:outline-none dark:border-[#2A2A27] dark:bg-[#161614] dark:text-[#F2F2EE] sm:w-auto"
          >
            {cities.map((city) => (
              <option key={city} value={city}>
                {city === "All" ? "All cities" : city}
              </option>
            ))}
          </select>

          {showEmailFilter && (
            <select
              aria-label="Filter by email status"
              value={emailFilter}
              onChange={(e) => setEmailFilter(e.target.value)}
              className="h-9 w-full rounded-lg border border-[#E2E1DC] bg-white px-3 text-[13px] text-[#1A1A18] focus:border-[#2A6F68] focus:outline-none dark:border-[#2A2A27] dark:bg-[#161614] dark:text-[#F2F2EE] sm:w-auto"
            >
              {emailStatuses.map((st) => (
                <option key={st} value={st}>
                  {st === "All" ? "All email status" : st}
                </option>
              ))}
            </select>
          )}

          <select
            aria-label="Sort matches"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortKey)}
            className="col-span-2 h-9 w-full rounded-lg border border-[#E2E1DC] bg-white px-3 text-[13px] text-[#1A1A18] focus:border-[#2A6F68] focus:outline-none dark:border-[#2A2A27] dark:bg-[#161614] dark:text-[#F2F2EE] sm:col-span-1 sm:w-auto"
          >
            <option value="score">Sort: Best match</option>
            <option value="founder">Sort: Founder</option>
            <option value="startup">Sort: Startup</option>
          </select>
        </div>
      </div>

      {/* Row-based list inside one main card */}
      <Card>
        {filteredAndSorted.length === 0 ? (
          <div className="px-6 py-12 text-center">
            <p className="text-[15px] font-medium">No founders match these filters</p>
            <button
              onClick={() => {
                setSectorFilter("All");
                setCityFilter("All");
                setEmailFilter("All");
                setQuery("");
              }}
              className="mt-2 text-[13px] font-medium text-[#2A6F68] hover:underline dark:text-[#4BA39A]"
            >
              Reset filters
            </button>
          </div>
        ) : (
          <div className="divide-y divide-[#E8E7E3] dark:divide-[#272724]">
            {filteredAndSorted.map((m) => {
              const pct = Math.round(m.score * 100);
              const strength = strengthLabel(m);
              const emailStatus = m.founder.email_status || "unverified";
              return (
                <div
                  key={m.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => router.push(`/founder/${m.founder_id}`)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      router.push(`/founder/${m.founder_id}`);
                    }
                  }}
                  className="flex cursor-pointer flex-col gap-3 px-4 py-3.5 transition-colors hover:bg-[#FAF9F6] focus:bg-[#FAF9F6] focus:outline-none dark:hover:bg-[#1B1B18] dark:focus:bg-[#1B1B18] sm:flex-row sm:items-center sm:justify-between sm:px-5 sm:py-4"
                >
                  <div className="flex min-w-0 flex-1 items-start gap-3.5">
                    <div
                      className={`mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[13px] font-semibold ${getAvatarTone(
                        m.founder.name
                      )}`}
                    >
                      {getInitials(m.founder.name)}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                        <span className="text-[15px] font-semibold text-[#1A1A18] dark:text-[#F2F2EE]">
                          {m.founder.name}
                        </span>
                        <span className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                          {m.founder.role} · {m.founder.startup.name}
                        </span>
                      </div>
                      <p className="mt-1 line-clamp-2 text-[13px] text-[#6B6B66] dark:text-[#9A9A92] sm:truncate">
                        {m.reasons}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-4 pl-12 sm:shrink-0 sm:justify-end sm:pl-0">
                    <div className="w-28 space-y-1">
                      <div className="flex items-center justify-between text-[12px]">
                        <span className="font-medium">{strength}</span>
                        <span className="font-mono text-[#6B6B66] dark:text-[#9A9A92]">{pct}%</span>
                      </div>
                      <div className="h-1 w-full overflow-hidden rounded-full bg-[#ECEBE6] dark:bg-[#2A2A27]">
                        <div
                          className="h-full rounded-full bg-[#2A6F68] dark:bg-[#4BA39A]"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>

                    {(emailStatus === "verified" || emailStatus === "likely") && (
                      <Badge variant={emailStatusVariant(emailStatus)}>{emailStatus}</Badge>
                    )}

                    <Button
                      size="sm"
                      variant="outline"
                      disabled={draftingMatchId === m.id}
                      onClick={(e) => handleDraft(e, m.id)}
                    >
                      {draftingMatchId === m.id ? (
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
  );
}

export default function MatchesPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full rounded-xl" />}>
      <MatchesContent />
    </Suspense>
  );
}
