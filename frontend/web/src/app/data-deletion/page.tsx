import type { Metadata } from "next";
import {
  APP_NAME,
  CONTACT_EMAIL,
  LegalLink,
  LegalList,
  LegalPage,
  LegalSection,
  LegalSteps,
} from "@/components/LegalPage";

export const metadata: Metadata = {
  title: `Data Deletion — ${APP_NAME}`,
  description: `How to disconnect accounts and request deletion of your data from ${APP_NAME}.`,
};

export default function DataDeletionPage() {
  return (
    <LegalPage
      title="User Data Deletion"
      intro={
        <p>
          This page explains how to remove your data from {APP_NAME}. You can disconnect an
          individual Facebook Page or Instagram account at any time, request deletion of your
          whole account and all associated data, and revoke the app’s access on Meta’s side.
          Each option is described below.
        </p>
      }
    >
      <LegalSection title="Option A: Disconnect a Page or Instagram account in the app">
        <p>
          Disconnecting removes that account’s stored access token from our systems, so the app
          can no longer publish to it, read its comments, or fetch its analytics. Your app
          account and any other connected accounts are not affected.
        </p>
        <LegalSteps
          items={[
            <>
              Sign in to {APP_NAME} and open the <strong className="text-foreground">Pages</strong>{" "}
              section.
            </>,
            "Find the Facebook Page (or linked Instagram account) you want to remove.",
            <>
              Choose <strong className="text-foreground">Disconnect</strong> for that Page and confirm.
            </>,
            "The Page’s stored access token is deleted, and the app stops accessing that Page or Instagram account.",
          ]}
        />
      </LegalSection>

      <LegalSection title="Option B: Delete your whole account and all your data">
        <p>
          To delete your {APP_NAME} account and the data associated with it, email us from the
          email address on your account so we can verify the request is yours:
        </p>
        <LegalSteps
          items={[
            <>
              Send an email to{" "}
              <LegalLink href={`mailto:${CONTACT_EMAIL}?subject=Account%20and%20data%20deletion%20request`}>
                {CONTACT_EMAIL}
              </LegalLink>{" "}
              from the email address you use to sign in to the app.
            </>,
            <>
              Use the subject line “Account and data deletion request” and state clearly that you
              want your account and all associated data deleted.
            </>,
            "We will confirm receipt and may ask a brief follow-up question to verify your identity.",
            "We delete your data within 30 days of verifying your request and send you a confirmation email when deletion is complete.",
          ]}
        />
        <p>When your account is deleted, we delete:</p>
        <LegalList
          items={[
            "Your account, including your email address and password hash.",
            "All connected Facebook Page and Instagram credentials, including every stored access token.",
            "Content you created or scheduled in the app, including posts, media, and agent/influencer settings.",
            "Engagement and analytics data we stored for your connected accounts.",
          ]}
        />
        <p>
          Content already published to Facebook or Instagram stays on those platforms — deleting
          your {APP_NAME} account does not remove posts from Meta. To remove published content,
          delete it in Facebook or Instagram. We may retain limited records where required by
          law or for legitimate security purposes, and residual copies in backups are removed as
          backups cycle.
        </p>
      </LegalSection>

      <LegalSection title="Option C: Remove the app in Facebook or Instagram settings">
        <p>
          You can also revoke the app’s access on Meta’s side. When you remove the app in
          Facebook and ask Meta to delete your data, Meta sends us a data-deletion request
          through its callback, and we automatically delete the Facebook connection data for
          the Pages you connected through Facebook Login: the stored Page access tokens, the
          linked Instagram identifiers, the app-scoped Facebook user identifier we stored to
          match the request, and the comments, analytics, and Page metrics we had fetched from
          Meta for those Pages. Agents feeding those Pages are paused and their queued or
          scheduled posts are cancelled. Meta shows you a confirmation code and a status link
          for the request. This does not delete your {APP_NAME} account or content you created
          in the app — use Option B for that — and content already published to Facebook or
          Instagram stays on Meta’s platforms. If you connected a Page by pasting an access
          token manually instead of through Facebook Login, Meta’s request cannot be matched
          to that connection, so disconnect it with Option A (or use Option B) as well.
        </p>
        <LegalSteps
          items={[
            <>
              <strong className="text-foreground">Facebook:</strong> open Facebook Settings, go to{" "}
              <strong className="text-foreground">Apps and Websites</strong>, find {APP_NAME}, and
              choose <strong className="text-foreground">Remove</strong>.
            </>,
            <>
              <strong className="text-foreground">Instagram:</strong> open Instagram Settings, go to{" "}
              <strong className="text-foreground">Apps and websites</strong> (under website
              permissions / connected apps), find {APP_NAME}, and remove its access.
            </>,
            "Meta then revokes the access tokens it issued to the app for your account and, when you ask it to delete your data, sends us the deletion request described above.",
          ]}
        />
      </LegalSection>

      <LegalSection title="Questions">
        <p>
          If you need help with any of these steps, or you want to check the status of a
          deletion request, email us at{" "}
          <LegalLink href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</LegalLink>. See also our{" "}
          <LegalLink href="/privacy">Privacy Policy</LegalLink> for how we handle your data.
        </p>
      </LegalSection>
    </LegalPage>
  );
}
