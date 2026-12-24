"use client";

import { LogOut } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Wordmark } from "@/components/wordmark";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

const LINKS = [
  ["/", "Ask"],
  ["/review", "Review"],
  ["/graph", "Graph"],
  ["/research", "Research"],
  ["/activity", "Activity"],
] as const;

export function TopBar() {
  const path = usePathname();
  const router = useRouter();
  return (
    <header className="flex items-center gap-2 px-3 py-1.5 sm:gap-6">
      <Link href="/" aria-label="NEXUS home" className="shrink-0 rounded-sm px-1">
        <Wordmark />
      </Link>
      <nav aria-label="Main" className="flex min-w-0 flex-1 gap-1 overflow-x-auto">
        {LINKS.map(([href, label]) => (
          <Link
            key={href}
            href={href}
            aria-current={path === href ? "page" : undefined}
            className={cn(
              "rounded-md px-2.5 py-1.5 whitespace-nowrap",
              path === href ? "bg-ink/10 font-semibold" : "text-soft hover:bg-ink/6 hover:text-ink",
            )}
          >
            {label}
          </Link>
        ))}
      </nav>
      <div className="flex shrink-0">
        <ThemeToggle />
        <Button
          variant="ghost"
          size="icon"
          aria-label="Sign out"
          onClick={() => api("/auth/logout", { method: "POST" }).finally(() => router.replace("/login"))}
        >
          <LogOut />
        </Button>
      </div>
    </header>
  );
}
