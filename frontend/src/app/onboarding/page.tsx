"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Save, Upload } from "lucide-react";
import {
  ApiError,
  clearStoredUserId,
  createProfile,
  FactSheet,
  getProfile,
  getStoredUserId,
  setStoredUserId,
  updateProfile,
  uploadCv,
} from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";

const EMPTY_FACTS: FactSheet = {
  name: "",
  college: "",
  degree: "",
  city: "",
  skills: [],
  past_companies: [],
  projects: [],
  interests: [],
  summary: "",
  links: {
    portfolio: "",
    github: "",
    linkedin: "",
    resume: "",
  },
};

function splitCsv(val: string): string[] {
  return val
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function splitLines(val: string): string[] {
  return val
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);
}

export default function OnboardingPage() {
  const router = useRouter();
  const { toast } = useToast();

  const [userId, setUserId] = useState<number | null>(null);
  const [facts, setFacts] = useState<FactSheet>(EMPTY_FACTS);
  const [skillsText, setSkillsText] = useState("");
  const [companiesText, setCompaniesText] = useState("");
  const [interestsText, setInterestsText] = useState("");
  const [projectsText, setProjectsText] = useState("");
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);

  const isInferred = (field: string) => (facts.inferred_fields || []).includes(field);
  const clearInferred = (field: string) => {
    setFacts((prev) => ({
      ...prev,
      inferred_fields: (prev.inferred_fields || []).filter((f) => f !== field),
    }));
  };

  const hydrateFacts = (id: number, fs: FactSheet) => {
    setUserId(id);
    setStoredUserId(id);
    window.dispatchEvent(new Event("reachout-profile-updated"));
    setFacts(fs);
    setSkillsText(fs.skills.join(", "));
    setCompaniesText(fs.past_companies.join(", "));
    setInterestsText(fs.interests.join(", "));
    setProjectsText(fs.projects.join("\n"));
  };

  useEffect(() => {
    const existingId = getStoredUserId();
    if (!existingId) return;
    getProfile(existingId)
      .then((res) => hydrateFacts(res.id, res.fact_sheet))
      .catch((err) => {
        if (err instanceof ApiError && err.status === 404) {
          clearStoredUserId();
          setUserId(null);
          window.dispatchEvent(new Event("reachout-profile-updated"));
        }
      });
  }, []);

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const res = await uploadCv(file);
      hydrateFacts(res.id, res.fact_sheet);
      toast({
        title: "CV parsed",
        description: "Review your details below and save to match.",
        kind: "success",
      });
    } catch (err) {
      toast({
        title: "Could not read CV",
        description: err instanceof Error ? err.message : undefined,
        kind: "error",
      });
    } finally {
      setUploading(false);
    }
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const linksObj = {
        resume: (facts.links?.resume || facts.resume_url || "").trim(),
        github: (facts.links?.github || facts.github_url || "").trim(),
        portfolio: (facts.links?.portfolio || facts.portfolio_url || "").trim(),
        linkedin: (facts.links?.linkedin || facts.linkedin_url || "").trim(),
      };
      const updated: FactSheet = {
        ...facts,
        links: linksObj,
        resume_url: linksObj.resume,
        github_url: linksObj.github,
        portfolio_url: linksObj.portfolio,
        linkedin_url: linksObj.linkedin,
        skills: splitCsv(skillsText),
        past_companies: splitCsv(companiesText),
        interests: splitCsv(interestsText),
        projects: splitLines(projectsText),
      };
      const res = userId
        ? await updateProfile(userId, updated.name || "Candidate", updated)
        : await createProfile(updated.name || "Candidate", updated);
      hydrateFacts(res.id, res.fact_sheet);
      toast({ title: "Profile saved", kind: "success" });
      router.push("/matches");
    } catch (err) {
      toast({
        title: "Failed to save profile",
        description: err instanceof Error ? err.message : undefined,
        kind: "error",
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-[28px] font-semibold leading-tight tracking-tight">My profile</h1>
        <p className="mt-1 text-[15px] text-[#6B6B66] dark:text-[#9A9A92]">
          Upload a PDF CV or fill in your background directly. Only these facts are used in emails.
        </p>
      </div>

      {/* Main profile card */}
      <Card className="divide-y divide-[#E8E7E3] dark:divide-[#272724]">
        {/* Upload row */}
        <div className="p-6">
          <label className="flex cursor-pointer items-center justify-between gap-4 rounded-xl border border-dashed border-[#D6D5D0] bg-[#FAFAF8] px-5 py-4 transition-colors hover:border-[#2A6F68] dark:border-[#32322E] dark:bg-[#111110]">
            <div className="flex items-center gap-3.5">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#2A6F68]/10 text-[#2A6F68] dark:text-[#4BA39A]">
                {uploading ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Upload className="h-4 w-4" />
                )}
              </div>
              <div>
                <p className="text-[14px] font-medium">
                  {uploading ? "Reading PDF..." : "Upload a PDF CV"}
                </p>
                <p className="text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
                  Extracts education, past companies, skills, projects, and links.
                </p>
              </div>
            </div>
            <span className="text-[13px] font-medium text-[#2A6F68] dark:text-[#4BA39A]">
              Choose file
            </span>
            <input
              type="file"
              accept=".pdf,application/pdf"
              className="hidden"
              onChange={handleFileUpload}
              disabled={uploading}
            />
          </label>
        </div>

        {/* Editable background form */}
        <form onSubmit={handleSave} className="space-y-5 p-6">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="flex items-center gap-2 text-[13px] font-medium">
                Full name
                {isInferred("name") && <Badge variant="amber">auto-guessed</Badge>}
              </span>
              <Input
                value={facts.name}
                onChange={(e) => {
                  clearInferred("name");
                  setFacts((prev) => ({ ...prev, name: e.target.value }));
                }}
                placeholder="Akshat Kant"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="flex items-center gap-2 text-[13px] font-medium">
                City
                {isInferred("city") && <Badge variant="amber">auto-guessed</Badge>}
              </span>
              <Input
                value={facts.city}
                onChange={(e) => {
                  clearInferred("city");
                  setFacts((prev) => ({ ...prev, city: e.target.value }));
                }}
                placeholder="Bengaluru"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="flex items-center gap-2 text-[13px] font-medium">
                College
                {isInferred("college") && <Badge variant="amber">auto-guessed</Badge>}
              </span>
              <Input
                value={facts.college}
                onChange={(e) => {
                  clearInferred("college");
                  setFacts((prev) => ({ ...prev, college: e.target.value }));
                }}
                placeholder="IIT Roorkee"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="flex items-center gap-2 text-[13px] font-medium">
                Degree
                {isInferred("degree") && <Badge variant="amber">auto-guessed</Badge>}
              </span>
              <Input
                value={facts.degree}
                onChange={(e) => {
                  clearInferred("degree");
                  setFacts((prev) => ({ ...prev, degree: e.target.value }));
                }}
                placeholder="B.Tech CSE"
              />
            </label>
          </div>

          <label className="block space-y-1.5">
            <span className="flex items-center gap-2 text-[13px] font-medium">
              Skills (comma-separated)
              {isInferred("skills") && <Badge variant="amber">auto-guessed</Badge>}
            </span>
            <Input
              value={skillsText}
              onChange={(e) => {
                clearInferred("skills");
                setSkillsText(e.target.value);
              }}
              placeholder="Python, FastAPI, React, Next.js"
            />
          </label>

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="flex items-center gap-2 text-[13px] font-medium">
                Past companies (comma-separated)
                {isInferred("past_companies") && <Badge variant="amber">auto-guessed</Badge>}
              </span>
              <Input
                value={companiesText}
                onChange={(e) => {
                  clearInferred("past_companies");
                  setCompaniesText(e.target.value);
                }}
                placeholder="Flipkart, Razorpay"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="flex items-center gap-2 text-[13px] font-medium">
                Interests (comma-separated)
                {isInferred("interests") && <Badge variant="amber">auto-guessed</Badge>}
              </span>
              <Input
                value={interestsText}
                onChange={(e) => {
                  clearInferred("interests");
                  setInterestsText(e.target.value);
                }}
                placeholder="AI/ML, DevTools"
              />
            </label>
          </div>

          <label className="block space-y-1.5">
            <span className="flex items-center gap-2 text-[13px] font-medium">
              Projects (one per line)
              {isInferred("projects") && <Badge variant="amber">auto-guessed</Badge>}
            </span>
            <Textarea
              rows={3}
              value={projectsText}
              onChange={(e) => {
                clearInferred("projects");
                setProjectsText(e.target.value);
              }}
              placeholder="Built a multi-agent research assistant using Python and FastAPI"
            />
          </label>

          <label className="block space-y-1.5">
            <span className="flex items-center gap-2 text-[13px] font-medium">
              Summary
              {isInferred("summary") && <Badge variant="amber">auto-guessed</Badge>}
            </span>
            <Textarea
              rows={2}
              value={facts.summary}
              onChange={(e) => {
                clearInferred("summary");
                setFacts((prev) => ({ ...prev, summary: e.target.value }));
              }}
              placeholder="Short factual summary used for matching"
            />
          </label>

          <div className="space-y-3 border-t border-[#E8E7E3] pt-5 dark:border-[#272724]">
            <span className="block text-[13px] font-medium">
              Personal links (all provided links are included in your cold emails)
            </span>
            <div className="grid gap-3 sm:grid-cols-2">
              <Input
                value={facts.links?.github || ""}
                onChange={(e) =>
                  setFacts((prev) => ({
                    ...prev,
                    links: { ...(prev.links || {}), github: e.target.value },
                  }))
                }
                placeholder="GitHub URL (https://github.com/...)"
                aria-label="GitHub URL"
              />
              <Input
                value={facts.links?.portfolio || ""}
                onChange={(e) =>
                  setFacts((prev) => ({
                    ...prev,
                    links: { ...(prev.links || {}), portfolio: e.target.value },
                  }))
                }
                placeholder="Portfolio URL (https://...)"
                aria-label="Portfolio URL"
              />
              <Input
                value={facts.links?.linkedin || ""}
                onChange={(e) =>
                  setFacts((prev) => ({
                    ...prev,
                    links: { ...(prev.links || {}), linkedin: e.target.value },
                  }))
                }
                placeholder="LinkedIn URL (optional)"
                aria-label="LinkedIn URL"
              />
              <Input
                value={facts.links?.resume || ""}
                onChange={(e) =>
                  setFacts((prev) => ({
                    ...prev,
                    links: { ...(prev.links || {}), resume: e.target.value },
                  }))
                }
                placeholder="Resume URL (optional)"
                aria-label="Resume URL"
              />
            </div>
          </div>

          <div className="flex justify-end pt-2">
            <Button type="submit" disabled={saving}>
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
              Save &amp; find matches
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
