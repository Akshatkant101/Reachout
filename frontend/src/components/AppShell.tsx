"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import React, { useEffect, useRef, useState } from "react";
import {
  FileText,
  Kanban,
  LayoutDashboard,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Search,
  Settings,
  ShieldCheck,
  Sun,
  UserCircle2,
  Users,
  X,
} from "lucide-react";
import {
  API_BASE,
  ApiError,
  checkHealth,
  clearStoredUserId,
  getProfile,
  getStoredUserId,
  ProfileResponse,
  setStoredUserId,
} from "@/lib/api";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard, exact: true },
  { href: "/matches", label: "Matches", icon: Users, exact: false },
  { href: "/drafts", label: "Drafts", icon: FileText, exact: false },
  { href: "/tracker", label: "Tracker", icon: Kanban, exact: false },
  { href: "/onboarding", label: "My profile", icon: UserCircle2, exact: false },
];

function getBreadcrumb(pathname: string): string {
  if (pathname === "/") return "Overview";
  if (pathname.startsWith("/matches")) return "Matches";
  if (pathname.startsWith("/founder/")) return "Founder profile";
  if (pathname.startsWith("/compose/")) return "Compose";
  if (pathname.startsWith("/drafts")) return "Drafts";
  if (pathname.startsWith("/tracker")) return "Tracker";
  if (pathname.startsWith("/onboarding")) return "My profile";
  return "Dashboard";
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "/";
  const router = useRouter();
  const { toast } = useToast();
  const searchRef = useRef<HTMLInputElement>(null);

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [darkMode, setDarkMode] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [apiHealthy, setApiHealthy] = useState<boolean | null>(null);
  const [manualIdInput, setManualIdInput] = useState("");

  useEffect(() => {
    const savedTheme = window.localStorage.getItem("reachout_theme");
    const isDark = savedTheme === "dark";
    setDarkMode(isDark);
    document.documentElement.classList.toggle("dark", isDark);
  }, []);

  function toggleTheme() {
    setDarkMode((prev) => {
      const next = !prev;
      document.documentElement.classList.toggle("dark", next);
      window.localStorage.setItem("reachout_theme", next ? "dark" : "light");
      return next;
    });
  }

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    const syncProfile = () => {
      const id = getStoredUserId();
      if (!id) {
        setProfile(null);
        setManualIdInput("");
        return;
      }
      setManualIdInput(String(id));
      getProfile(id)
        .then((res) => setProfile(res))
        .catch((err) => {
          if (err instanceof ApiError && err.status === 404) {
            clearStoredUserId();
          }
          setProfile(null);
        });
    };

    syncProfile();
    window.addEventListener("reachout-profile-updated", syncProfile);
    return () => window.removeEventListener("reachout-profile-updated", syncProfile);
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    if (!settingsOpen) return;
    checkHealth().then(setApiHealthy);
  }, [settingsOpen]);

  function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    const q = searchQuery.trim();
    router.push(q ? `/matches?q=${encodeURIComponent(q)}` : "/matches");
  }

  function handleNewOutreach() {
    const id = getStoredUserId();
    router.push(id ? "/matches" : "/onboarding");
  }

  function handleSwitchProfile(e: React.FormEvent) {
    e.preventDefault();
    const parsed = Number(manualIdInput);
    if (!Number.isFinite(parsed) || parsed <= 0) {
      toast({ title: "Invalid profile ID", kind: "error" });
      return;
    }
    setStoredUserId(parsed);
    window.dispatchEvent(new Event("reachout-profile-updated"));
    setSettingsOpen(false);
    toast({ title: `Switched to Profile #${parsed}`, kind: "success" });
    router.refresh();
  }

  function handleClearProfile() {
    clearStoredUserId();
    setProfile(null);
    setManualIdInput("");
    window.dispatchEvent(new Event("reachout-profile-updated"));
    setSettingsOpen(false);
    toast({ title: "Cleared active profile", kind: "info" });
    router.push("/onboarding");
  }

  const initials = profile?.name
    ? profile.name
        .split(" ")
        .map((n) => n[0])
        .join("")
        .slice(0, 2)
        .toUpperCase()
    : "R";

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-[#F4F3EF] px-3 py-4 dark:bg-[#131311]">
      <div className="space-y-6">
        <div className={cn("flex items-center", collapsed ? "justify-center" : "justify-between px-1.5")}>
          <Link href="/" className="flex items-center gap-2.5 focus:outline-none">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#2A6F68] text-[13px] font-semibold text-white">
              R
            </div>
            {!collapsed && (
              <span className="text-[15px] font-semibold tracking-tight text-[#1A1A18] dark:text-[#F2F2EE]">
                Reachout
              </span>
            )}
          </Link>
          <button
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden rounded-md p-1.5 text-[#6B6B66] hover:bg-[#E9E8E3] hover:text-[#1A1A18] dark:text-[#8E8E86] dark:hover:bg-[#22221F] dark:hover:text-[#F2F2EE] lg:inline-flex"
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
          </button>
        </div>

        <nav className="space-y-0.5" aria-label="Primary navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = item.exact
              ? pathname === item.href
              : pathname.startsWith(item.href) ||
                (item.href === "/drafts" && pathname.startsWith("/compose/"));
            return (
              <Link
                key={item.href}
                href={item.href}
                title={collapsed ? item.label : undefined}
                className={cn(
                  "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[14px] font-medium transition-colors",
                  collapsed && "justify-center px-2",
                  active
                    ? "bg-white text-[#1A1A18] shadow-sm shadow-black/[0.03] dark:bg-[#1E1E1B] dark:text-[#F2F2EE]"
                    : "text-[#6B6B66] hover:bg-[#EAE9E4] hover:text-[#1A1A18] dark:text-[#9A9A92] dark:hover:bg-[#1C1C19] dark:hover:text-[#F2F2EE]"
                )}
              >
                <Icon className={cn("h-4 w-4 shrink-0", active && "text-[#2A6F68] dark:text-[#4BA39A]")} />
                {!collapsed && <span>{item.label}</span>}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="space-y-1.5 border-t border-[#E5E4DF] pt-3 dark:border-[#242421]">
        <button
          onClick={toggleTheme}
          title={collapsed ? (darkMode ? "Light mode" : "Dark mode") : undefined}
          className={cn(
            "flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium text-[#6B6B66] transition-colors hover:bg-[#EAE9E4] hover:text-[#1A1A18] dark:text-[#9A9A92] dark:hover:bg-[#1C1C19] dark:hover:text-[#F2F2EE]",
            collapsed && "justify-center px-2"
          )}
        >
          {darkMode ? <Sun className="h-4 w-4 shrink-0" /> : <Moon className="h-4 w-4 shrink-0" />}
          {!collapsed && <span>{darkMode ? "Light mode" : "Dark mode"}</span>}
        </button>

        <button
          onClick={() => setSettingsOpen(true)}
          title={collapsed ? "Settings" : undefined}
          className={cn(
            "flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium text-[#6B6B66] transition-colors hover:bg-[#EAE9E4] hover:text-[#1A1A18] dark:text-[#9A9A92] dark:hover:bg-[#1C1C19] dark:hover:text-[#F2F2EE]",
            collapsed && "justify-center px-2"
          )}
        >
          <Settings className="h-4 w-4 shrink-0" />
          {!collapsed && <span>Settings</span>}
        </button>

        <Link
          href="/onboarding"
          className={cn(
            "flex items-center gap-2.5 rounded-xl border border-[#E5E4DF] bg-white p-2 transition-colors hover:border-[#D3D2CC] dark:border-[#262623] dark:bg-[#181815] dark:hover:border-[#363632]",
            collapsed && "justify-center p-1.5"
          )}
        >
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#ECEBE6] text-[12px] font-semibold text-[#1A1A18] dark:bg-[#262622] dark:text-[#F2F2EE]">
            {initials}
          </div>
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <p className="truncate text-[13px] font-medium text-[#1A1A18] dark:text-[#F2F2EE]">
                {profile?.name || "No profile"}
              </p>
              <p className="truncate text-[12px] text-[#6B6B66] dark:text-[#8E8E86]">
                {profile ? profile.fact_sheet.college || "Profile ready" : "Add background"}
              </p>
            </div>
          )}
        </Link>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#FAFAF8] text-[#1A1A18] dark:bg-[#0E0E0D] dark:text-[#F2F2EE]">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "hidden shrink-0 border-r border-[#E8E7E3] transition-[width] duration-200 dark:border-[#242421] lg:block",
          collapsed ? "w-16" : "w-60"
        )}
      >
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile Sidebar Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/40"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 h-full w-64 border-r border-[#E8E7E3] bg-[#F4F3EF] dark:border-[#242421] dark:bg-[#131311]">
            <button
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
              className="absolute right-3 top-4 rounded-md p-1 text-[#6B6B66] hover:bg-[#EAE9E4] hover:text-[#1A1A18]"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-[#E8E7E3] bg-[#FAFAF8]/90 px-4 backdrop-blur-sm dark:border-[#242421] dark:bg-[#0E0E0D]/90 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="rounded-lg p-1.5 text-[#6B6B66] hover:bg-[#F1F0EC] hover:text-[#1A1A18] dark:hover:bg-[#22221F] lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2 text-[13px]">
              <span className="text-[#6B6B66] dark:text-[#8E8E86]">Reachout</span>
              <span className="text-[#C9C8C2] dark:text-[#3A3A36]">/</span>
              <span className="truncate font-medium text-[#1A1A18] dark:text-[#F2F2EE]">
                {getBreadcrumb(pathname)}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <form onSubmit={handleSearchSubmit} className="relative hidden sm:block">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#9A9A92]" />
              <Input
                ref={searchRef}
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search founders... (Ctrl+K)"
                aria-label="Search founders or startups"
                className="h-8 w-56 pl-8 text-[13px] lg:w-64"
              />
            </form>
            <Button size="sm" onClick={handleNewOutreach} className="shrink-0">
              <Plus className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">New outreach</span>
              <span className="sm:hidden">New</span>
            </Button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1360px] flex-1 px-4 py-5 sm:px-6 lg:px-8">{children}</main>
      </div>

      {/* Settings Modal */}
      {settingsOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Settings"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl border border-[#E8E7E3] bg-white p-6 shadow-xl dark:border-[#272724] dark:bg-[#161614]">
            <div className="flex items-center justify-between">
              <h2 className="text-[16px] font-semibold">Settings</h2>
              <button
                onClick={() => setSettingsOpen(false)}
                aria-label="Close settings"
                className="rounded-md p-1 text-[#6B6B66] hover:bg-[#F1F0EC] hover:text-[#1A1A18] dark:hover:bg-[#22221F]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-5 space-y-4 text-[13px]">
              <div className="flex items-center justify-between border-b border-[#E8E7E3] pb-3 dark:border-[#272724]">
                <div>
                  <p className="font-medium">Backend API</p>
                  <p className="text-[#6B6B66] dark:text-[#8E8E86]">{API_BASE}</p>
                </div>
                <Badge variant={apiHealthy ? "emerald" : apiHealthy === false ? "red" : "zinc"}>
                  {apiHealthy ? "Connected" : apiHealthy === false ? "Offline" : "Checking..."}
                </Badge>
              </div>

              <div className="flex items-start gap-2.5 rounded-lg bg-[#F5F4F0] p-3 text-[#4A4A45] dark:bg-[#1E1E1B] dark:text-[#B5B5AD]">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#2A6F68]" />
                <span>
                  Test mode is active. Emails are delivered only to your configured{" "}
                  <code>TEST_RECIPIENT</code> address.
                </span>
              </div>

              <form onSubmit={handleSwitchProfile} className="space-y-2 pt-1">
                <label className="block text-[13px] font-medium text-[#1A1A18] dark:text-[#F2F2EE]">
                  Active profile ID
                </label>
                <div className="flex gap-2">
                  <Input
                    type="number"
                    min={1}
                    value={manualIdInput}
                    onChange={(e) => setManualIdInput(e.target.value)}
                    placeholder="e.g. 1"
                    className="h-8 font-mono text-[13px]"
                  />
                  <Button type="submit" size="sm" variant="secondary">
                    Switch
                  </Button>
                  <Button type="button" size="sm" variant="outline" onClick={handleClearProfile}>
                    Reset
                  </Button>
                </div>
              </form>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
