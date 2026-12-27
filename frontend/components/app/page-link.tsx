import { ExternalLink } from "lucide-react";

/** Opens a saved web page. Shows the site, so that people see where they are going. */
export function PageLink({ url }: { url: string }) {
  return (
    <a href={url} target="_blank" rel="noopener noreferrer" className="inline-flex max-w-full items-center gap-1 text-primary hover:underline">
      <ExternalLink className="size-3.5 shrink-0" /> <span className="truncate">{siteOf(url)}</span>
    </a>
  );
}

function siteOf(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}
