"use client";

import { cn } from "cn";
import {
  AudioLines,
  Bell,
  CalendarClock,
  ChartNoAxesColumn,
  House,
  ListTodo,
  LogOut,
  type LucideIcon,
  Settings,
  Timer,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useNow } from "@/hooks/use-now";
import { useSignOut, useUser } from "@/hooks/use-user";
import { focusRemaining } from "@/lib/focus";
import { clock, dueLabel } from "@/lib/format";
import { useActiveFocus, useMarkRemindersRead, useReminders } from "@/services/queries";
import type { FocusSession } from "@/types/api";

const NAV: { href: string; label: string; icon: LucideIcon }[] = [
  { href: "/dashboard", label: "Today", icon: House },
  { href: "/tasks", label: "Tasks", icon: ListTodo },
  { href: "/assistant", label: "Assistant", icon: AudioLines },
  { href: "/planner", label: "Planner", icon: CalendarClock },
  { href: "/focus", label: "Focus", icon: Timer },
  { href: "/analytics", label: "Progress", icon: ChartNoAxesColumn },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const user = useUser();
  const signOut = useSignOut();
  const { data: focus } = useActiveFocus();
  return (
    <div className="flex min-h-dvh flex-1">
      <aside className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col border-r p-4 lg:flex">
        <Link href="/dashboard" className="px-2 py-2">
          <Logo />
        </Link>
        <nav aria-label="Main" className="mt-6 grid gap-1">
          {NAV.map((item) => (
            <SideLink key={item.href} {...item} active={path === item.href} />
          ))}
        </nav>
        <div className="mt-auto grid gap-1">
          <SideLink href="/settings" label="Settings" icon={Settings} active={path === "/settings"} />
          <button
            onClick={signOut}
            className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-left text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            <LogOut className="size-5" /> Sign out
          </button>
          <p className="truncate px-3 pt-3 text-sm text-muted-foreground">{user.email}</p>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-2 bg-background/90 px-4 backdrop-blur sm:px-8">
          <Link href="/dashboard" className="lg:hidden">
            <Logo />
          </Link>
          <div className="ml-auto flex items-center gap-1">
            {focus && path !== "/focus" && <FocusPill session={focus} />}
            <Reminders timezone={user.preferences.timezone} />
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden"
              nativeButton={false}
              render={<Link href="/settings" aria-label="Settings" />}
            >
              <Settings />
            </Button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 pb-28 sm:px-8 lg:pb-12">{children}</main>
      </div>

      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-6 border-t bg-card pb-[env(safe-area-inset-bottom)] lg:hidden"
      >
        {NAV.map(({ href, label, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            aria-current={path === href ? "page" : undefined}
            className={cn(
              "flex flex-col items-center gap-1 pt-2.5 pb-2 text-xs text-muted-foreground",
              path === href && "font-medium text-primary",
            )}
          >
            <Icon className="size-5" />
            {label}
          </Link>
        ))}
      </nav>
    </div>
  );
}

function SideLink({ href, label, icon: Icon, active }: (typeof NAV)[number] & { active: boolean }) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-3 rounded-lg px-3 py-2.5 text-muted-foreground hover:bg-muted hover:text-foreground",
        active && "bg-accent font-medium text-accent-foreground hover:bg-accent",
      )}
    >
      <Icon className="size-5" /> {label}
    </Link>
  );
}

function FocusPill({ session }: { session: FocusSession }) {
  const now = useNow(1000);
  return (
    <Link href="/focus" className="flex items-center gap-2 rounded-full bg-accent px-3 py-1.5 text-sm text-accent-foreground">
      <Timer className="size-4" />
      <span className="font-mono tabular-nums">{clock(focusRemaining(session, now))}</span>
      <span className="hidden max-w-40 truncate sm:inline">{session.task_title ?? "Focus"}</span>
    </Link>
  );
}

function Reminders({ timezone }: { timezone: string }) {
  const { data } = useReminders();
  const markRead = useMarkRemindersRead();
  const unread = data?.unread ?? 0;
  return (
    <DropdownMenu onOpenChange={(open) => !open && unread > 0 && markRead.mutate(undefined)}>
      <DropdownMenuTrigger
        render={<Button variant="ghost" size="icon" aria-label={unread ? `Reminders, ${unread} unread` : "Reminders"} />}
      >
        <span className="relative">
          <Bell />
          {unread > 0 && <span className="absolute -top-0.5 -right-0.5 size-2 rounded-full bg-primary" />}
        </span>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80 p-2">
        <p className="px-2 py-1.5 font-medium">Reminders</p>
        {!data?.items.length && (
          <p className="px-2 pb-3 text-sm text-muted-foreground">Nothing yet. Reminders about your plan appear here.</p>
        )}
        <ul className="max-h-96 overflow-y-auto">
          {data?.items.map((r) => (
            <li key={r.id} className="flex gap-3 rounded-lg px-2 py-2 text-sm">
              <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", r.read_at ? "bg-border" : "bg-primary")} />
              <span className="min-w-0">
                <span className="block font-medium">{r.title}</span>
                <span className="block text-muted-foreground">{r.body}</span>
                <span className="block text-xs text-muted-foreground">{dueLabel(r.created_at, timezone)}</span>
              </span>
            </li>
          ))}
        </ul>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
