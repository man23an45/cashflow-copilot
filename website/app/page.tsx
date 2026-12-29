import { JoinPilot } from "@/components/JoinPilot";
import { Motion } from "@/components/Motion";
import { DayStory, Faq, Hero, Trust, Works } from "@/components/Sections";
import { SpeakSpotlight, SummarySpotlight } from "@/components/Spotlights";
import { TryIt } from "@/components/TryIt";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { en } from "@/lib/strings/en";

// The advert: the chalkboard with the app in a 3D phone, Hinglish and voice, a day at the counter,
// the morning summary and pay links, try it yourself, what it works with, the rules, questions, joining.
export default function HomePage() {
  return (
    <>
      <a href="#main" className="skip-link">{en.skip}</a>
      <SiteHeader />
      <main id="main">
        <Hero />
        <SpeakSpotlight />
        <DayStory />
        <SummarySpotlight />
        <TryIt />
        <Works />
        <Trust />
        <Faq />
        <JoinPilot />
      </main>
      <SiteFooter />
      <Motion />
    </>
  );
}
