import { ArrowRight, Mic } from "lucide-react";
import Link from "next/link";

import { PlanDemo } from "@/components/landing/plan-demo";
import { Logo } from "@/components/logo";
import { buttonVariants } from "@/components/ui/button";

const STEPS = [
  ["Say it", "Type or speak, in English or ten other Indian languages. No forms, no tags."],
  ["Approve it", "See every task, estimate and time slot before anything is saved. Edit what looks wrong."],
  ["Do it", "One task at a time with a focus timer, and a note of what interrupted you."],
  ["Recover", "Missed a slot? DOIT offers a new time that still fits the rest of your day."],
];

export default function LandingPage() {
  return (
    <div className="flex flex-1 flex-col overflow-x-clip">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-5">
        <Logo />
        <nav className="flex items-center gap-2">
          <Link href="/login" className={buttonVariants({ variant: "ghost", className: "h-10 px-4" })}>
            Sign in
          </Link>
          <Link href="/register" className={buttonVariants({ className: "h-10 px-4" })}>
            Get started
          </Link>
        </nav>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-6">
        <section className="grid items-center gap-14 py-14 lg:grid-cols-[1.05fr_1fr] lg:py-24">
          <div>
            <h1 className="text-5xl leading-[1.05] font-semibold tracking-tight text-balance sm:text-6xl">
              Stop planning. <span className="text-accent-gradient">Start getting things done.</span>
            </h1>
            <p className="mt-6 max-w-lg text-lg text-pretty text-muted-foreground">
              Tell DOIT what you need to finish and how long you have. It works out the steps, puts them on the clock,
              and stays with you until they&apos;re done.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-4">
              <Link href="/register" className={buttonVariants({ className: "h-12 px-6 text-base" })}>
                Plan my day <ArrowRight />
              </Link>
              <span className="inline-flex items-center gap-2 text-sm text-muted-foreground">
                <Mic className="size-4" /> Works by voice too
              </span>
            </div>
          </div>
          <PlanDemo />
        </section>
        <section className="border-t py-16">
          <h2 className="max-w-xl text-3xl font-semibold tracking-tight text-balance">
            From intention to finished, in one conversation
          </h2>
          <ol className="mt-10 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map(([title, text], i) => (
              <li key={title}>
                <span className="font-mono text-sm text-primary">{i + 1}</span>
                <h3 className="mt-2 text-lg font-medium">{title}</h3>
                <p className="mt-1 text-pretty text-muted-foreground">{text}</p>
              </li>
            ))}
          </ol>
        </section>
      </main>
      <footer className="border-t">
        <p className="mx-auto max-w-6xl px-6 py-6 text-sm text-muted-foreground">
          Planning by Sarvam 105B. Listening by Saaras. Speaking by Bulbul.
        </p>
      </footer>
    </div>
  );
}
