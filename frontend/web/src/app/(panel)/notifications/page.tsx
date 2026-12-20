import { TopBar } from "@/components/TopBar";
import { NotificationsCenter } from "@/components/NotificationsCenter";
import { WebhooksPanel } from "@/components/WebhooksPanel";
import { workspaceData } from "@/lib/workspace";

export default async function NotificationsPage() {
  const { zone } = await workspaceData();
  return (
    <div className="space-y-7">
      <TopBar title="Notifications" />
      <p className="text-sm text-muted">
        Publish results, Instagram cross-post problems, comments needing a reply,
        daily-limit warnings, and Page connection problems — collected in one inbox.
      </p>
      <NotificationsCenter zone={zone} />
      <WebhooksPanel />
    </div>
  );
}
