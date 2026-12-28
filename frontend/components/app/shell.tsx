"use client";

import { cn } from "cn";
import {
  AudioLines,
  Bell,
  CalendarClock,
  Captions,
  Folder,
  ChartNoAxesColumn,
  House,
  ListTodo,
  LogOut,
  type LucideIcon,
  Search,
  Settings,
  Timer,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import { toast } from "sonner";

import { Capture } from "@/components/app/capture";
import { ReminderActions } from "@/components/app/reminder-actions";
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
import { useMeetingRecorder } from "@/lib/meeting-recorder";
import { useActiveFocus, useMarkRemindersRead, useReminders } from "@/services/queries";
import type { FocusSession } from "@/types/api";

const NAV: { href: string; label: string; icon: LucideIcon }[] = [
  { href: "/dashboard", label: "Today", icon: House },
  { href: "/tasks", label: "Tasks", icon: ListTodo },
  { href: "/projects", label: "Projects", icon: Folder },
  { href: "/assistant", label: "Assistant", icon: AudioLines },
  { href: "/planner", label: "Planner", icon: CalendarClock },
  { href: "/focus", label: "Focus", icon: Timer },
  { href: "/meetings", label: "Minutes", icon: Captions },
  { href: "/analytics", label: "Progress", icon: ChartNoAxesColumn },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const user = useUser();
  const signOut = useSignOut();
  const { data: focus } = useActiveFocus();
  const router = useRouter();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() !== "k" || !(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey) return;
      e.preventDefault();
      if (!document.querySelector('[role="dialog"]')) router.push("/search"); // a form that is open would be lost
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router]);
  return (
    <div className="flex min-h-dvh flex-1">
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col overflow-y-auto border-r bg-card p-4 lg:flex">
        <Link href="/dashboard" className="px-2 py-2">
          <Logo />
        </Link>
        <Link href="/settings" className="mt-3 flex items-center gap-3 rounded-2xl border p-2.5 hover:bg-muted">
          <span className="fill-accent-gradient grid size-9 shrink-0 place-items-center rounded-full font-semibold text-white" aria-hidden>
            {user.full_name.trim()[0].toUpperCase()}
          </span>
          <span className="min-w-0">
            <span className="block truncate text-sm font-medium">{user.full_name}</span>
            <span className="block truncate text-xs text-muted-foreground">{user.email}</span>
          </span>
        </Link>
        <nav aria-label="Main" className="mt-5 grid gap-1">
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
          {path !== "/assistant" && (
            <div className="fill-accent-gradient mt-3 rounded-2xl p-4 text-white [@media(max-height:760px)]:hidden">
              <p className="font-semibold">Talk to DOIT</p>
              <p className="mt-1 text-sm text-white/85">Say what you need to finish and get a plan.</p>
              <Link href="/assistant" className="mt-3 inline-flex items-center gap-2 rounded-full bg-white px-4 py-2 text-sm font-medium text-[oklch(0.4_0.2_292)]">
                <AudioLines className="size-4" /> Start talking
              </Link>
            </div>
          )}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-2 bg-background/90 px-4 backdrop-blur sm:px-8">
          <Link href="/dashboard" className="lg:hidden">
            <Logo />
          </Link>
          <div className="ml-auto flex items-center gap-1">
            <RecordingPill />
            {focus && path !== "/focus" && <FocusPill session={focus} />}
            <Capture />
            <Button variant="ghost" size="icon" nativeButton={false} render={<Link href="/search" aria-label="Search" title="Search (Ctrl K or ⌘ K)" />}>
              <Search />
            </Button>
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
        className="fixed inset-x-4 bottom-[max(1rem,env(safe-area-inset-bottom))] z-30 mx-auto flex h-17 max-w-md items-center justify-between rounded-full border bg-card px-3 shadow-xl lg:hidden"
      >
        {NAV.filter(({ href }) => !["/projects", "/focus", "/meetings"].includes(href)).map(({ href, label, icon: Icon }) =>
          href === "/assistant" ? (
            <Link
              key={href}
              href={href}
              aria-label={label}
              aria-current={path === href ? "page" : undefined}
              className="fill-accent-gradient -mt-8 grid size-17 place-items-center rounded-full text-white shadow-[0_0_28px_oklch(0.6_0.25_305/60%)]"
            >
              <Icon className="size-7" />
            </Link>
          ) : (
            <Link
              key={href}
              href={href}
              aria-current={path === href ? "page" : undefined}
              className={cn(
                "flex w-14 flex-col items-center gap-0.5 rounded-2xl py-1.5 text-[0.6875rem] text-muted-foreground",
                path === href && "bg-accent font-medium text-accent-foreground",
              )}
            >
              <Icon className="size-5" />
              {label}
            </Link>
          ),
        )}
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
        "flex items-center gap-3 rounded-xl px-3 py-2.5 text-muted-foreground hover:bg-muted hover:text-foreground",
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

/** Recording goes on while the user moves around, so it is always in sight. */
function RecordingPill() {
  const recorder = useMeetingRecorder();
  const now = useNow(1000);
  if (recorder.step === "idle") return null;
  return (
    <Link href="/meetings" className="flex items-center gap-2 rounded-full bg-destructive/12 px-3 py-1.5 text-sm text-destructive">
      <span className="size-2.5 rounded-full bg-destructive" />
      {recorder.step === "recording" ? `Recording ${clock(Math.max(0, (now - recorder.startedAt) / 1000))}` : "Recording not sent yet"}
    </Link>
  );
}

function Reminders({ timezone }: { timezone: string }) {
  const { data } = useReminders();
  const markRead = useMarkRemindersRead();
  const unread = data?.unread ?? 0;
  const announced = useRef(new Set<string>());
  useEffect(() => {
    for (const r of data?.items ?? []) {
      const key = r.id + r.created_at; // a snoozed one arrives again with a new time
      if (r.kind !== "asked" || r.read_at || announced.current.has(key) || Date.parse(r.created_at) < Date.now() - 3 * 60_000) continue;
      announced.current.add(key);
      toast(r.title, { description: r.body, duration: 30_000 });
    }
  }, [data]);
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
                {r.kind === "weekly" ? (
                  <Link href="/review" className="block font-medium underline underline-offset-4">
                    {r.title}
                  </Link>
                ) : (
                  <span className="block font-medium">{r.title}</span>
                )}
                <span className="block text-muted-foreground">{r.body}</span>
                <span className="block text-xs text-muted-foreground">{dueLabel(r.created_at, timezone)}</span>
                <ReminderActions reminder={r} timezone={timezone} />
              </span>
            </li>
          ))}
        </ul>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
