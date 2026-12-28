import { Video } from "lucide-react";

import { buttonVariants } from "@/components/ui/button";

/** Opens the video call of a meeting, if it has one. */
export function JoinLink({ link, title }: { link?: string; title: string }) {
  if (!link?.startsWith("https://")) return null;
  return (
    <a
      href={link}
      target="_blank"
      rel="noreferrer"
      aria-label={`Join ${title}`}
      className={buttonVariants({ size: "sm", className: "shrink-0 rounded-full" })}
    >
      <Video /> Join
    </a>
  );
}
