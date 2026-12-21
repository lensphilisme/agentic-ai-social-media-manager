import type { Metadata } from "next";
import {
  APP_NAME,
  CONTACT_EMAIL,
  LegalLink,
  LegalList,
  LegalPage,
  LegalSection,
} from "@/components/LegalPage";

export const metadata: Metadata = {
  title: `Privacy Policy — ${APP_NAME}`,
  description: `How ${APP_NAME} collects, uses, stores, and deletes your data.`,
};

export default function PrivacyPage() {
  return (
    <LegalPage
      title="Privacy Policy"
      intro={
        <p>
          This Privacy Policy explains what information {APP_NAME} (“the app”, “we”, “us”)
          collects, how we use it, and the choices you have. If you have any questions, contact
          us at <LegalLink href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</LegalLink>.
        </p>
      }
    >
      <LegalSection title="1. What the app does">
        <p>
          {APP_NAME} is an AI-assisted social media management tool. At your direction, it helps
          you create, schedule, and publish posts, view and reply to comments, and review
          engagement and analytics for Facebook Pages you manage and the Instagram professional
          accounts linked to those Pages. The app acts only on the Pages and accounts you connect
          and only within the permissions you grant through Meta’s login flow.
        </p>
      </LegalSection>

      <LegalSection title="2. Information we collect">
        <LegalList
          items={[
            <>
              <strong className="text-foreground">Account information:</strong> the email address you
              register with and a securely hashed version of your password. We never store your
              password in plain text. If you enable two-step verification, we also store the
              related authenticator secret and hashed recovery codes.
            </>,
            <>
              <strong className="text-foreground">Connected Page and Instagram information:</strong>{" "}
              the identifiers and names of the Facebook Pages you connect, and of any Instagram
              professional accounts linked to those Pages, so the app can show you which accounts
              it manages. When you connect through Facebook Login we also store the app-scoped
              Facebook user identifier Meta assigns you for this app (not your public profile
              identifier), solely so that a data-deletion request you make through Meta can be
              matched to, and delete, your connection.
            </>,
            <>
              <strong className="text-foreground">Meta access tokens:</strong> the access tokens Meta
              issues when you connect a Page or Instagram account. These tokens let the app
              publish and read data on your behalf, as you direct. They are stored encrypted (see
              “Storage and security” below).
            </>,
            <>
              <strong className="text-foreground">Content you create:</strong> posts, captions,
              images, videos, schedules, agent/influencer settings, templates, and other content
              you create, upload, generate, or schedule in the app.
            </>,
            <>
              <strong className="text-foreground">Engagement and analytics data:</strong> comments,
              reactions, impressions, reach, follower counts, and similar performance data that
              we fetch from Meta’s APIs for the Pages and Instagram accounts you connect, so we
              can display analytics and help you manage comments.
            </>,
            <>
              <strong className="text-foreground">Messages and public Page data (only if you enable
              those features):</strong> if comment-to-DM automation is ever enabled for an agent and
              Meta grants the messaging permissions it needs, the comment that triggered a message
              and the message sent are recorded so the same person is never messaged twice. If you
              track another Page&apos;s public metrics for comparison, we store that Page&apos;s public name,
              follower/fan counts and public post engagement summaries. Instagram engagement
              (likes, comments, reach) is only collected if Meta grants the Instagram insights
              permission; until then it is not collected at all.
            </>,
            <>
              <strong className="text-foreground">Session and technical data:</strong> session
              identifiers, sign-in and security events, and basic technical information (such as
              browser type and IP address) needed to operate the app securely and diagnose
              problems.
            </>,
          ]}
        />
        <p>
          We do not ask for or collect your Facebook or Instagram password. Connection to Meta
          happens through Meta’s own authorization flow.
        </p>
      </LegalSection>

      <LegalSection title="3. How we use information">
        <LegalList
          items={[
            "To provide the service: create, schedule, and publish content, manage comments, and show analytics for the accounts you connect, at your direction.",
            "To authenticate you, keep your account secure, and prevent abuse.",
            "To operate, maintain, troubleshoot, and improve the app.",
            "To communicate with you about your account, including responding to support and data-deletion requests.",
          ]}
        />
        <p>
          We do not sell your personal information, and we do not use your data to serve
          advertising. Data obtained from Meta’s APIs is used only to provide the features
          described above, in line with Meta’s Platform Terms.
        </p>
      </LegalSection>

      <LegalSection title="4. Storage and security">
        <p>
          Your data is stored in a database operated for us by our hosting and database
          providers. Meta access tokens are encrypted at rest before storage and are decrypted
          only when needed to make an authorized API request on your behalf. Passwords are stored
          only as one-way hashes. Access to production data is restricted, and connections to
          the app are encrypted in transit using HTTPS. No system is perfectly secure, but we
          take reasonable technical and organizational measures to protect your information.
        </p>
      </LegalSection>

      <LegalSection title="5. Third parties">
        <LegalList
          items={[
            <>
              <strong className="text-foreground">Meta Platforms:</strong> Facebook and Instagram.
              When you connect an account, data flows between the app and Meta’s APIs as needed
              to publish content, read comments, and fetch analytics. Meta’s handling of your
              data is governed by Meta’s own privacy policy and terms.
            </>,
            <>
              <strong className="text-foreground">Hosting and database providers:</strong> the
              providers that host the app, its database, and any stored media. They process data
              only to provide that infrastructure to us.
            </>,
            <>
              <strong className="text-foreground">AI providers:</strong> where AI features are used to
              help draft or generate content at your request, the prompts and content you submit
              for generation may be processed by the AI provider that powers that feature.
            </>,
          ]}
        />
        <p>
          We do not share your personal information with third parties for their own marketing,
          and we do not sell it. We may disclose information if required by law or to protect
          the rights, safety, and security of our users and the service.
        </p>
      </LegalSection>

      <LegalSection title="6. AI-generated content and disclosure">
        <p>
          Content created with the app may be drafted or generated with AI assistance, at your
          direction and under the settings of the agent or influencer you configure. You can review
          content before it publishes and can require your approval for an agent&apos;s posts. Where the
          law or Meta&apos;s policies require AI-generated content to be disclosed or labelled, that
          disclosure is your responsibility as the Page owner, and the app does not remove any
          disclosure you add. Prompts and content you submit for AI generation may be processed by the AI provider powering that feature, as described under “Third parties” above.
        </p>
      </LegalSection>

      <LegalSection title="7. Data retention">
        <p>
          We keep your account information, connected Page/Instagram credentials, content, and
          analytics for as long as your account is active and the connection remains in place.
          When you disconnect a Page or Instagram account in the app, its stored access token is
          deleted immediately and the app stops accessing that account. If you remove the app in
          your Facebook settings and ask Meta to delete your data, Meta notifies us through its
          data-deletion callback and we automatically delete the connection data described in
          our <LegalLink href="/data-deletion">Data Deletion instructions</LegalLink> (stored
          tokens, linked Instagram identifiers, the app-scoped Facebook user identifier, and
          comments/analytics fetched from Meta for those Pages), pausing the agents that fed
          them; your app account and content you created in the app are kept unless you also
          request account deletion. We keep a record of each such request containing only a
          confirmation code, a one-way hash of the app-scoped identifier, and deletion counts,
          so its status can be checked. Analytics snapshots,
          comment records and message-send records for a connected account are kept while the
          account stays connected so your history and safeguards (for example, never messaging the
          same comment twice) keep working, and are deleted with your account. When you request
          deletion of your account, we delete your account and
          associated data within 30 days of verifying the request, as described in our{" "}
          <LegalLink href="/data-deletion">Data Deletion instructions</LegalLink>. We may retain
          limited records where required by law or for legitimate security purposes, and residual
          copies in backups are removed as backups cycle.
        </p>
      </LegalSection>

      <LegalSection title="8. Your rights and choices">
        <LegalList
          items={[
            "Access and correct your account information from within the app, or by contacting us.",
            <>
              Disconnect any connected Facebook Page or Instagram account at any time in the app,
              which deletes its stored access token. See our{" "}
              <LegalLink href="/data-deletion">Data Deletion instructions</LegalLink> for the
              steps.
            </>,
            <>
              Request deletion of your account and all associated data by following the{" "}
              <LegalLink href="/data-deletion">Data Deletion instructions</LegalLink> or by
              emailing us at{" "}
              <LegalLink href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</LegalLink>.
            </>,
            "Revoke the app’s access at any time in your Facebook or Instagram settings, which stops Meta from sharing further data with the app.",
          ]}
        />
        <p>
          Depending on where you live, you may also have rights to access, correct, export, or
          object to the processing of your personal information. Contact us and we will respond
          in line with applicable law.
        </p>
      </LegalSection>

      <LegalSection title="9. Children">
        <p>
          The app is not directed at children and is intended for people who manage Facebook
          Pages or Instagram professional accounts. You must be at least 18 years old, or the age
          of majority in your jurisdiction, to use the app. We do not knowingly collect personal
          information from children. If you believe a child has provided us personal information,
          contact us and we will delete it.
        </p>
      </LegalSection>

      <LegalSection title="10. Changes to this policy">
        <p>
          We may update this Privacy Policy from time to time. When we do, we will revise the
          effective date at the top of this page. Material changes will be communicated through
          the app or by email where appropriate. Continuing to use the app after a change takes
          effect means you accept the updated policy.
        </p>
      </LegalSection>

      <LegalSection title="11. Contact us">
        <p>
          For privacy questions, access requests, or deletion requests, email us at{" "}
          <LegalLink href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</LegalLink>.
        </p>
      </LegalSection>
    </LegalPage>
  );
}
