import Link from "next/link";

import { Logo } from "@/components/logo";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      <main className="flex flex-col px-6 py-8 sm:px-12">
        <Link href="/" className="self-start">
          <Logo />
        </Link>
        <div className="m-auto w-full max-w-sm py-12">{children}</div>
      </main>
      <aside className="hidden flex-col justify-end bg-[linear-gradient(160deg,oklch(0.17_0.05_298)_20%,oklch(0.36_0.2_292))] p-14 text-white lg:flex">
        <div className="orb mb-auto size-56 rounded-full" aria-hidden />
        <p className="max-w-md text-4xl leading-tight font-semibold tracking-tight text-balance">
          Stop planning. Start getting things done.
        </p>
        <p className="mt-4 max-w-sm text-white/70">
          Say what you need to do. Approve the plan. DOIT handles the order, the timing and the follow-up.
        </p>
      </aside>
    </div>
  );
}
