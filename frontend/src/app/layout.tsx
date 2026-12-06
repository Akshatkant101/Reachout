import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/AppShell";
import { ToastProvider } from "@/components/ui/toast";

export const metadata: Metadata = {
  title: {
    default: "Reachout",
    template: "%s — Reachout",
  },
  description:
    "Match with Indian startup founders, verify claims against your profile, and test-send cold emails.",
  applicationName: "Reachout",
  icons: {
    icon: [{ url: "/favicon.jpg", type: "image/jpeg" }],
    shortcut: "/favicon.jpg",
    apple: "/favicon.jpg",
  },
  openGraph: {
    title: "Reachout",
    description:
      "Match with Indian startup founders, verify claims against your profile, and test-send cold emails.",
    type: "website",
    siteName: "Reachout",
    images: [{ url: "/favicon.jpg" }],
  },
  twitter: {
    card: "summary",
    title: "Reachout",
    description:
      "Match with Indian startup founders, verify claims against your profile, and test-send cold emails.",
    images: ["/favicon.jpg"],
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#FAFAF8] font-sans text-[#1A1A18] antialiased dark:bg-[#0E0E0D] dark:text-[#F2F2EE]">
        <ToastProvider>
          <AppShell>{children}</AppShell>
        </ToastProvider>
      </body>
    </html>
  );
}
