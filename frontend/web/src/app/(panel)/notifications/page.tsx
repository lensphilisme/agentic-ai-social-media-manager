import { TopBar } from "@/components/TopBar";
import { DT } from "@/components/LocalizedDeep";
import { NotificationsCenter } from "@/components/NotificationsCenter";
import { WebhooksPanel } from "@/components/WebhooksPanel";
import { workspaceData } from "@/lib/workspace";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Notifications · Agentic Panel" };

export default async function NotificationsPage() {
  const { zone } = await workspaceData();
  return (
    <div className="space-y-7">
      <TopBar title={<DT k="notificationsTitle" en={"Notifications"} />} />
      <p className="text-sm text-muted"><DT k="notifPageIntro" en={"Publish results, Instagram cross-post problems, comments needing a reply, daily-limit warnings, and Page connection problems — collected in one inbox."} /></p>
      <NotificationsCenter zone={zone} />
      <WebhooksPanel />
    </div>
  );
}
