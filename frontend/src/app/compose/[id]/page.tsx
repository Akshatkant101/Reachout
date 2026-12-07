"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  Loader2,
  Paperclip,
  RefreshCw,
  Save,
  Send,
  X,
  XCircle,
} from "lucide-react";
import {
  draftEmail,
  EmailResponse,
  getEmail,
  getProfile,
  getStoredUserId,
  ProfileResponse,
  sendTestEmail,
  updateEmail,
} from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";

const GENERIC_PHRASES = [
  "from scratch",
  "recently",
  "years of experience",
  "align",
  "intrigued",
  "caught my attention",
  "excited",
  "passionate",
  "looking forward",
  "how i can contribute",
  "enthusiasm for",
  "hope this finds you well",
  "hope you are doing well",
  "to whom it may concern",
  "synergy",
  "rockstar",
  "ninja",
];

function countBodyWordsOnly(rawBody: string): number {
  const lines = rawBody.split("\n");
  const kept: string[] = [];
  for (const ln of lines) {
    const s = ln.trim();
    if (s === "Thanks,") break;
    if (/^(?:Resume|GitHub|Portfolio|LinkedIn):\s*https?:\/\//i.test(s)) continue;
    kept.push(ln);
  }
  const text = kept.join(" ").trim();
  return text ? text.split(/\s+/).length : 0;
}

export default function ComposePage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { toast } = useToast();
  const emailId = Number(params.id);

  const [email, setEmail] = useState<EmailResponse | null>(null);
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const [sending, setSending] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [sendError, setSendError] = useState<string | null>(null);
  const [attachments, setAttachments] = useState<File[]>([]);
  const [scenario, setScenario] = useState("auto");
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!Number.isFinite(emailId)) {
      setLoading(false);
      return;
    }
    const uid = getStoredUserId();
    Promise.all([
      getEmail(emailId),
      uid ? getProfile(uid).catch(() => null) : Promise.resolve(null),
    ])
      .then(([res, prof]) => {
        setEmail(res);
        setSubject(res.subject);
        setBody(res.body);
        setProfile(prof);
      })
      .catch((err) => {
        toast({
          title: "Failed to load draft",
          description: err instanceof Error ? err.message : undefined,
          kind: "error",
        });
      })
      .finally(() => setLoading(false));
  }, [emailId, toast]);

  const subjectOptions = useMemo(() => {
    if (!email) return [];
    if (email.subject_options && email.subject_options.length > 0) {
      return email.subject_options;
    }
    return [email.subject];
  }, [email]);

  const profileLinks = useMemo(() => {
    const fs = profile?.fact_sheet;
    if (!fs) return [];
    const entries: { key: string; label: string; url: string }[] = [
      { key: "resume", label: "Resume", url: (fs.resume_url || fs.links?.resume || "").trim() },
      { key: "github", label: "GitHub", url: (fs.github_url || fs.links?.github || "").trim() },
      {
        key: "portfolio",
        label: "Portfolio",
        url: (fs.portfolio_url || fs.links?.portfolio || "").trim(),
      },
      {
        key: "linkedin",
        label: "LinkedIn",
        url: (fs.linkedin_url || fs.links?.linkedin || "").trim(),
      },
    ];
    return entries.filter((e) => Boolean(e.url));
  }, [profile]);

  function toggleEmailLink(label: string, url: string, checked: boolean) {
    const targetLine = `${label}: ${url}`;
    setBody((prev) => {
      const lines = prev.split("\n");
      const filtered = lines.filter((ln) => ln.trim().toLowerCase() !== targetLine.toLowerCase());
      if (!checked) {
        return filtered.join("\n").replace(/\n{3,}/g, "\n\n").trimEnd();
      }
      return `${filtered.join("\n").trimEnd()}\n${targetLine}`;
    });
  }

  const qualityChecks = useMemo(() => {
    const words = countBodyWordsOnly(body);
    const hasPlaceholder = /\[link\]|\[url\]/i.test(body);
    const urls = body.match(/https?:\/\/[^\s)>\]"']+/gi) || [];
    const allowedLinks = new Set(profileLinks.map((l) => l.url.toLowerCase()));
    const hasUnknownUrl = urls.some((u) => !allowedLinks.has(u.trim().toLowerCase()));
    const linksOk = !hasPlaceholder && !hasUnknownUrl;
    const lower = `${subject} ${body}`.toLowerCase();
    const genericFound = GENERIC_PHRASES.find((p) => lower.includes(p));
    return {
      words,
      lengthOk: words >= 90 && words <= 170,
      linksOk,
      genericOk: !genericFound,
      genericFound,
    };
  }, [subject, body, profileLinks]);

  async function handleSave() {
    if (!email) return;
    setSaving(true);
    try {
      const updated = await updateEmail(email.id, subject, body);
      setEmail(updated);
      toast({
        title: updated.grounding_passed ? "Draft saved" : "Unsupported claim detected",
        kind: updated.grounding_passed ? "success" : "error",
      });
    } catch (err) {
      toast({
        title: "Failed to save edits",
        description: err instanceof Error ? err.message : undefined,
        kind: "error",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleRegenerate() {
    if (!email) return;
    setRegenerating(true);
    try {
      const fresh = await draftEmail({ match_id: email.match_id, scenario });
      toast({ title: "New draft generated", kind: "success" });
      router.push(`/compose/${fresh.id}`);
    } catch (err) {
      toast({
        title: "Failed to regenerate",
        description: err instanceof Error ? err.message : undefined,
        kind: "error",
      });
      setRegenerating(false);
    }
  }

  function handleFileSelect(e: React.ChangeEvent<HTMLInputElement>) {
    const picked = Array.from(e.target.files ?? []);
    e.target.value = "";
    if (picked.length === 0) return;
    const maxBytes = 10 * 1024 * 1024;
    const next = [...attachments];
    for (const file of picked) {
      if (file.size > maxBytes) {
        toast({
          title: "File too large",
          description: `${file.name} exceeds the 10 MB limit.`,
          kind: "error",
        });
        continue;
      }
      if (next.length >= 5) {
        toast({
          title: "Attachment limit reached",
          description: "You can attach up to 5 files per email.",
          kind: "error",
        });
        break;
      }
      if (!next.some((f) => f.name === file.name && f.size === file.size)) {
        next.push(file);
      }
    }
    setAttachments(next);
  }

  function removeAttachment(index: number) {
    setAttachments((prev) => prev.filter((_, i) => i !== index));
  }

  async function handleSend() {
    if (!email) return;
    setSending(true);
    setSendError(null);
    try {
      const updated = await updateEmail(email.id, subject, body);
      setEmail(updated);
      const res = await sendTestEmail(updated.id, attachments);
      setEmail({ ...updated, status: res.status });
      setSentTo(res.sent_to);
      setAttachments([]);
      toast({
        title: "Test email sent",
        description: `Delivered to ${res.sent_to}`,
        kind: "success",
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to send test email.";
      setSendError(msg);
      toast({ title: "Send failed", description: msg, kind: "error" });
    } finally {
      setSending(false);
    }
  }

  if (loading) {
    return (
      <div className="grid gap-8 lg:grid-cols-3">
        <Skeleton className="h-[520px] rounded-xl lg:col-span-2" />
        <Skeleton className="h-[400px] rounded-xl" />
      </div>
    );
  }

  if (!email) {
    return (
      <Card className="p-10 text-center">
        <p className="text-[15px]">Email draft not found.</p>
        <Link href="/matches" className="mt-3 inline-block text-[13px] font-medium text-[#2A6F68]">
          ← Back to Matches
        </Link>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/matches"
          className="inline-flex items-center gap-1.5 text-[13px] text-[#6B6B66] hover:text-[#1A1A18] dark:text-[#9A9A92] dark:hover:text-[#F2F2EE]"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Matches
        </Link>
        <div className="flex items-center gap-2">
          <Badge variant={email.draft_path === "template" ? "amber" : "teal"}>
            {email.draft_path === "template"
              ? `Basic draft: ${email.fallback_reason || "AI model unavailable"}`
              : email.draft_mode || "AI draft"}
          </Badge>
          <Badge variant={email.status === "sent" ? "teal" : "zinc"}>{email.status}</Badge>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Main email composer (8 cols) */}
        <div className="lg:col-span-8">
          <Card className="overflow-hidden">
            {/* Email header block: To / Subject / Tone */}
            <div className="divide-y divide-[#E8E7E3] border-b border-[#E8E7E3] dark:divide-[#272724] dark:border-[#272724]">
              <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[14px]">
                  <span className="w-14 shrink-0 text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">To</span>
                  <span className="font-medium">{email.founder_name}</span>
                  <span className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                    · {email.startup_name} (test-locked)
                  </span>
                </div>
              </div>

              <div className="space-y-2.5 px-4 py-3.5 sm:px-6">
                <div className="flex items-center gap-3">
                  <span className="w-14 shrink-0 text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                    Subject
                  </span>
                  <input
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                    aria-label="Email subject"
                    className="min-w-0 w-full bg-transparent text-[15px] font-medium text-[#1A1A18] focus:outline-none dark:text-[#F2F2EE]"
                  />
                </div>

                <div className="flex flex-wrap items-center gap-2 sm:pl-[68px]">
                  {subjectOptions.map((opt) => (
                    <button
                      key={opt}
                      type="button"
                      onClick={() => setSubject(opt)}
                      className={`rounded-md border px-2.5 py-1 text-[12px] transition-colors ${
                        subject === opt
                          ? "border-[#2A6F68]/40 bg-[#2A6F68]/10 text-[#2A6F68] dark:text-[#7AC4BC]"
                          : "border-[#E5E4DF] bg-[#FAFAF8] text-[#6B6B66] hover:text-[#1A1A18] dark:border-[#2A2A27] dark:bg-[#111110] dark:text-[#9A9A92]"
                      }`}
                    >
                      {opt}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Clean email body */}
            <div className="px-4 py-5 sm:px-6">
              <textarea
                rows={13}
                value={body}
                onChange={(e) => setBody(e.target.value)}
                aria-label="Email body"
                className="w-full resize-y bg-transparent text-[15px] leading-[1.7] text-[#1A1A18] focus:outline-none dark:text-[#F2F2EE]"
              />

              {profileLinks.length > 0 && (
                <div className="mt-3 flex flex-wrap items-center gap-4 border-t border-[#E8E7E3] pt-3 text-[13px] dark:border-[#272724]">
                  <span className="text-[#6B6B66] dark:text-[#9A9A92]">Include links:</span>
                  {profileLinks.map((item) => {
                    const included = body.toLowerCase().includes(item.url.toLowerCase());
                    return (
                      <label key={item.key} className="inline-flex cursor-pointer items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={included}
                          onChange={(e) => toggleEmailLink(item.label, item.url, e.target.checked)}
                          className="h-3.5 w-3.5 rounded border-[#D6D5D0] accent-[#2A6F68]"
                        />
                        <span>{item.label}</span>
                      </label>
                    );
                  })}
                </div>
              )}

              <div className="mt-3 flex flex-wrap items-center gap-2.5 border-t border-[#E8E7E3] pt-3 text-[13px] dark:border-[#272724]">
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  accept=".pdf,.doc,.docx,.txt,.png,.jpg,.jpeg"
                  onChange={handleFileSelect}
                  className="hidden"
                  aria-label="Attach documents"
                />
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="inline-flex items-center gap-1.5 rounded-md border border-[#E8E7E3] bg-[#FAFAF8] px-2.5 py-1 text-[12px] font-medium text-[#1A1A18] transition hover:border-[#D6D5D0] dark:border-[#272724] dark:bg-[#141413] dark:text-[#F2F2EE]"
                >
                  <Paperclip className="h-3.5 w-3.5 text-[#6B6B66] dark:text-[#9A9A92]" />
                  Attach files
                </button>
                {attachments.length === 0 ? (
                  <span className="text-[12px] text-[#8E8E87] dark:text-[#787872]">
                    Optional (PDF, DOCX, TXT, PNG/JPG, up to 5 files, 10 MB each)
                  </span>
                ) : (
                  attachments.map((file, idx) => (
                    <span
                      key={`${file.name}-${file.size}`}
                      className="inline-flex items-center gap-1.5 rounded-md border border-[#E8E7E3] bg-[#FAFAF8] px-2 py-1 text-[12px] text-[#1A1A18] dark:border-[#272724] dark:bg-[#141413] dark:text-[#F2F2EE]"
                    >
                      <span className="max-w-[180px] truncate">{file.name}</span>
                      <button
                        type="button"
                        onClick={() => removeAttachment(idx)}
                        aria-label={`Remove ${file.name}`}
                        className="text-[#8E8E87] hover:text-[#1A1A18] dark:hover:text-[#F2F2EE]"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))
                )}
              </div>

              {sendError && (
                <div
                  role="alert"
                  className="mt-4 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-[13px] text-red-700 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-300"
                >
                  <XCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{sendError}</span>
                </div>
              )}

              {sentTo && (
                <div className="mt-4 flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-[13px] text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/40 dark:text-emerald-300">
                  <span>Test email delivered to {sentTo}.</span>
                  <Link href="/tracker" className="font-medium underline">
                    View in Tracker
                  </Link>
                </div>
              )}
            </div>

            {/* Footer actions */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#E8E7E3] bg-[#FAF9F6] px-4 py-3.5 dark:border-[#272724] dark:bg-[#131311] sm:px-6">
              <div className="flex flex-wrap gap-2">
                <Button variant="outline" size="sm" onClick={handleSave} disabled={saving}>
                  {saving ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Save className="h-3.5 w-3.5" />
                  )}
                  Save &amp; check
                </Button>
                <select
                  aria-label="Outreach scenario"
                  value={scenario}
                  onChange={(e) => setScenario(e.target.value)}
                  className="h-8 rounded-lg border border-[#E2E1DC] bg-white px-2.5 text-[12px] text-[#1A1A18] focus:border-[#2A6F68] focus:outline-none dark:border-[#2A2A27] dark:bg-[#161614] dark:text-[#F2F2EE]"
                >
                  <option value="auto">Auto scenario</option>
                  <option value="founder">Startup founder</option>
                  <option value="internship">Internship</option>
                  <option value="full_time">Full-time SWE</option>
                  <option value="hiring_manager">Hiring manager</option>
                  <option value="referral">Referral</option>
                  <option value="hiring_post">Hiring post</option>
                  <option value="intro_chat">Intro chat</option>
                  <option value="freelance">Freelance</option>
                </select>
                <Button variant="ghost" size="sm" onClick={handleRegenerate} disabled={regenerating}>
                  {regenerating ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <RefreshCw className="h-3.5 w-3.5" />
                  )}
                  Regenerate
                </Button>
              </div>

              <Button
                onClick={handleSend}
                disabled={sending || !email.grounding_passed}
                title={
                  !email.grounding_passed
                    ? "Resolve unsupported claims before sending"
                    : undefined
                }
              >
                {sending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Send className="h-4 w-4" />
                )}
                Send test email
              </Button>
            </div>
          </Card>
        </div>

        {/* Narrow right column: plain dividers + whitespace, no extra boxes */}
        <aside className="space-y-6 rounded-xl border border-[#E8E7E3] bg-white p-5 dark:border-[#272724] dark:bg-[#161614] lg:col-span-4 lg:self-start">
          <section className="space-y-4">
            <h2 className="text-[15px] font-semibold">Checked against your profile</h2>

            {!email.grounding_passed && (
              <p className="text-[13px] text-red-600 dark:text-red-400">
                Unsupported claims found. Edit or regenerate before sending.
              </p>
            )}

            <div className="space-y-2">
              <p className="text-[13px] font-medium text-[#6B6B66] dark:text-[#9A9A92]">About you</p>
              {email.candidate_claims && email.candidate_claims.length > 0 ? (
                <ul className="space-y-2 text-[13px]">
                  {email.candidate_claims.map((c) => (
                    <li key={c.claim} className="flex items-start gap-2">
                      {c.supported ? (
                        <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#2A6F68] dark:text-[#4BA39A]" />
                      ) : (
                        <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-600 dark:text-red-400" />
                      )}
                      <span className={c.supported ? "" : "text-red-600 dark:text-red-400"}>
                        {c.claim}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                  No candidate claims detected.
                </p>
              )}
            </div>

            <div className="space-y-2 border-t border-[#E8E7E3] pt-4 dark:border-[#272724]">
              <p className="text-[13px] font-medium text-[#6B6B66] dark:text-[#9A9A92]">
                About them
              </p>
              {email.startup_claims && email.startup_claims.length > 0 ? (
                <ul className="space-y-2 text-[13px]">
                  {email.startup_claims.map((c) => (
                    <li key={c.claim} className="flex items-start gap-2">
                      {c.supported ? (
                        <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#2A6F68] dark:text-[#4BA39A]" />
                      ) : (
                        <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-600 dark:text-red-400" />
                      )}
                      <span className={c.supported ? "" : "text-red-600 dark:text-red-400"}>
                        {c.claim}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                  No startup claims detected.
                </p>
              )}
            </div>
          </section>

          <section className="space-y-3 border-t border-[#E8E7E3] pt-6 dark:border-[#272724]">
            <h2 className="text-[15px] font-semibold">Before you send</h2>
            <ul className="space-y-2 text-[13px]">
              <li className="flex items-center justify-between">
                <span className="flex items-center gap-2">
                  {qualityChecks.lengthOk ? (
                    <Check className="h-3.5 w-3.5 text-[#2A6F68] dark:text-[#4BA39A]" />
                  ) : (
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
                  )}
                  Length (110–150w body)
                </span>
                <span className="font-mono text-[12px] text-[#6B6B66] dark:text-[#9A9A92]">
                  {qualityChecks.words}w
                </span>
              </li>

              <li className="flex items-center justify-between">
                <span className="flex items-center gap-2">
                  {qualityChecks.linksOk ? (
                    <Check className="h-3.5 w-3.5 text-[#2A6F68] dark:text-[#4BA39A]" />
                  ) : (
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
                  )}
                  Verified links only
                </span>
                <span className="text-[12px] text-[#6B6B66] dark:text-[#9A9A92]">
                  {qualityChecks.linksOk ? "Clean" : "Check"}
                </span>
              </li>

              <li className="flex items-center justify-between">
                <span className="flex items-center gap-2">
                  {qualityChecks.genericOk ? (
                    <Check className="h-3.5 w-3.5 text-[#2A6F68] dark:text-[#4BA39A]" />
                  ) : (
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
                  )}
                  No generic phrases
                </span>
                <span className="text-[12px] text-[#6B6B66] dark:text-[#9A9A92]">
                  {qualityChecks.genericOk ? "Clean" : qualityChecks.genericFound}
                </span>
              </li>
            </ul>
          </section>
        </aside>
      </div>
    </div>
  );
}
