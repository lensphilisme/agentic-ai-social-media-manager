import { TopBar } from "@/components/TopBar";
import { NotificationsCenter } from "@/components/NotificationsCenter";
import { workspaceData } from "@/lib/workspace";

export default async function NotificationsPage() {
  const { zone } = await workspaceData();
  return (
    <div className="space-y-7">
      <TopBar title="Notifications" />
      <p className="text-sm text-muted">
        Publish results, Instagram cross-post problems, comments needing a reply,
        quota warnings, and Page connection issues — collected in one inbox.
      </p>
      <NotificationsCenter zone={zone} />
    </div>
  );
}
