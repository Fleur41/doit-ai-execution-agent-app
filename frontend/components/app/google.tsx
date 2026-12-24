"use client";

import { useEffect } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useConnectGoogle, useDisconnectGoogle, useGoogle } from "@/services/queries";

/** What the server puts in the address when it sends the browser back from Google. */
const RESULTS: Record<string, { ok: boolean; text: string }> = {
  connected: { ok: true, text: "Google is connected." },
  partly: { ok: false, text: "Google is connected, but not everything was allowed." },
  cancelled: { ok: false, text: "Google was not connected." },
  expired: { ok: false, text: "That took too long, or it was opened in another browser. Please connect again." },
  failed: { ok: false, text: "Google did not accept the sign-in. Please connect again." },
};

export function GoogleSection() {
  const { data: google } = useGoogle();
  const connect = useConnectGoogle();
  const disconnect = useDisconnectGoogle();

  useEffect(() => {
    const url = new URL(window.location.href);
    const result = RESULTS[url.searchParams.get("google") ?? ""];
    if (!result) return;
    url.searchParams.delete("google");
    window.history.replaceState(null, "", url);
    // After this render, so that the toaster is there to receive it. The id stops a second one in development.
    setTimeout(() => (result.ok ? toast.success : toast.error)(result.text, { id: "google" }));
  }, []);

  if (!google) return null;
  const missing = [!google.can_send && "sending email", !google.can_schedule && "your calendar"].filter(Boolean).join(" and ");
  return (
    <section className="panel grid gap-3 p-6">
      <h2 className="text-lg font-semibold">Gmail and Google Calendar</h2>
      {google.email ? (
        <>
          <p>
            Connected as <span className="font-medium">{google.email}</span>
          </p>
          {missing ? (
            <p className="text-sm text-warning">Google did not allow {missing}. Connect again and tick every box.</p>
          ) : (
            <p className="text-sm text-muted-foreground">
              DOIT sends an email or adds a meeting only when you tap the button. It cannot read your email. The titles, times and
              places of your next two weeks of events go to the AI with each message.
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            {missing && (
              <Button disabled={connect.isPending} onClick={() => connect.mutate()}>
                Connect again
              </Button>
            )}
            <Button variant="outline" disabled={disconnect.isPending} onClick={() => disconnect.mutate()}>
              Disconnect
            </Button>
          </div>
        </>
      ) : google.available ? (
        <>
          <p className="text-sm text-muted-foreground">
            Let DOIT send your emails, answer questions about your meetings and plan around them. Nothing is sent or added until you tap
            the button. It cannot read your email. The titles, times and places of your next two weeks of events go to the AI with each
            message.
          </p>
          <Button className="justify-self-start" disabled={connect.isPending} onClick={() => connect.mutate()}>
            Connect Google
          </Button>
        </>
      ) : (
        <p className="text-sm text-muted-foreground">
          Google is not set up on this server yet. The steps are in docs/google.md in the project.
        </p>
      )}
    </section>
  );
}
