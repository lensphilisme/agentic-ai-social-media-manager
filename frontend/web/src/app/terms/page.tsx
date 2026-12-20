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
  title: `Terms of Service — ${APP_NAME}`,
  description: `The terms that govern your use of ${APP_NAME}.`,
};

export default function TermsPage() {
  return (
    <LegalPage
      title="Terms of Service"
      intro={
        <p>
          These Terms of Service (“Terms”) govern your use of {APP_NAME} (“the app”, “we”, “us”).
          By creating an account or using the app, you agree to these Terms. If you do not agree,
          do not use the app.
        </p>
      }
    >
      <LegalSection title="1. The service">
        <p>
          {APP_NAME} is an AI-assisted social media management tool. It helps you create,
          schedule, and publish posts, view and reply to comments, and review engagement and
          analytics for Facebook Pages you manage and the Instagram professional accounts linked
          to those Pages. Features may change over time as we improve the service.
        </p>
      </LegalSection>

      <LegalSection title="2. Your account">
        <LegalList
          items={[
            "You must provide accurate account information and keep it up to date.",
            "You are responsible for safeguarding your password and any authenticator or recovery codes, and for all activity that occurs under your account.",
            "Tell us promptly at the contact email below if you suspect unauthorized access to your account.",
            "You must be at least 18 years old, or the age of majority in your jurisdiction, to use the app.",
          ]}
        />
      </LegalSection>

      <LegalSection title="3. Your content and connected accounts">
        <p>
          You own the content you create, upload, generate, or schedule in the app, and you are
          responsible for it. You must have the rights and permissions needed for every Facebook
          Page and Instagram account you connect, and for all content you publish through the
          app, including any text, images, video, music, and trademarks. By using the app, you
          grant us the limited permission needed to store, process, and publish your content at
          your direction — for example, sending a scheduled post to Meta when its time comes.
        </p>
      </LegalSection>

      <LegalSection title="4. Acceptable use">
        <p>You agree not to use the app to:</p>
        <LegalList
          items={[
            "Send spam, or publish bulk, repetitive, deceptive, or unsolicited content.",
            "Violate Meta’s Platform Terms, Developer Policies, Community Standards, or any other applicable Meta policy.",
            "Publish content that is unlawful, infringing, harassing, hateful, or otherwise harmful, or that impersonates another person or brand.",
            "Connect or act on Pages or accounts you do not own or do not have permission to manage.",
            "Send direct messages to people who have not interacted with your Page or account, or use comment-to-message automation to spam, mislead, or message anyone who has asked you to stop.",
            "Attempt to gain unauthorized access to the app, other users’ accounts, or our systems; interfere with the service; or misuse the app’s APIs or rate limits.",
            "Use the app in any way that breaks applicable law or regulation.",
          ]}
        />
      </LegalSection>

      <LegalSection title="5. Meta platforms">
        <p>
          The app works with Facebook and Instagram through Meta’s APIs. Your use of those
          platforms remains subject to Meta’s own terms and policies, including the Meta
          Platform Terms and Community Standards, and you are responsible for complying with
          them. Meta may change its APIs, permissions, or policies, which may affect features of
          the app. {APP_NAME} is not endorsed by or affiliated with Meta Platforms, Inc.
        </p>
      </LegalSection>

      <LegalSection title="6. AI-generated content">
        <p>
          The app can help draft and generate text, images, and other content using AI. AI output
          can be inaccurate, incomplete, or unsuitable, and may not be unique. You are
          responsible for reviewing AI-generated content before publishing it, for making sure
          it is accurate and lawful, and for any disclosure of AI-generated content that the
          law or Meta’s policies require. Publishing content — whether written by you or
          generated with AI assistance — is your decision and your responsibility.
        </p>
      </LegalSection>

      <LegalSection title="7. Availability and no warranty">
        <p>
          We work to keep the app available and reliable, but we do not guarantee uninterrupted
          or error-free operation, and scheduled publishing depends on third-party services
          including Meta’s APIs. The app is provided “as is” and “as available”, without
          warranties of any kind, whether express or implied, including implied warranties of
          merchantability, fitness for a particular purpose, and non-infringement, to the
          fullest extent permitted by law.
        </p>
      </LegalSection>

      <LegalSection title="8. Limitation of liability">
        <p>
          To the fullest extent permitted by law, we will not be liable for any indirect,
          incidental, special, consequential, or punitive damages, or for lost profits, lost
          data, or loss of goodwill, arising from your use of the app. Our total liability for
          any claim arising from these Terms or the app is limited to the amount you paid us for
          the app in the twelve months before the claim arose, or, if you have not paid us, one
          hundred US dollars (US$100). Nothing in these Terms limits liability that cannot be
          limited under applicable law.
        </p>
      </LegalSection>

      <LegalSection title="9. Suspension and termination">
        <p>
          You may stop using the app at any time and may request deletion of your account and
          data as described in our{" "}
          <LegalLink href="/data-deletion">Data Deletion instructions</LegalLink>. We may
          suspend or terminate your access if you violate these Terms, misuse the service, or
          create risk for other users, Meta’s platforms, or us. Sections that by their nature
          should survive termination — including content responsibility, warranty disclaimers,
          and liability limits — will survive.
        </p>
      </LegalSection>

      <LegalSection title="10. Privacy">
        <p>
          Our <LegalLink href="/privacy">Privacy Policy</LegalLink> explains what information we
          collect and how we use it. By using the app, you agree to that policy.
        </p>
      </LegalSection>

      <LegalSection title="11. Changes to these Terms">
        <p>
          We may update these Terms from time to time. When we do, we will revise the effective
          date at the top of this page. Material changes will be communicated through the app or
          by email where appropriate. Continuing to use the app after a change takes effect
          means you accept the updated Terms.
        </p>
      </LegalSection>

      <LegalSection title="12. Contact us">
        <p>
          Questions about these Terms? Email us at{" "}
          <LegalLink href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</LegalLink>.
        </p>
      </LegalSection>
    </LegalPage>
  );
}
