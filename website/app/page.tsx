import { JoinPilot } from "@/components/JoinPilot";
import { Motion } from "@/components/Motion";
import { DayStory, Faq, Hero, Trust, Works } from "@/components/Sections";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { en } from "@/lib/strings/en";

// The advert: signboard + a phone that plays a day and then takes your message, the day
// on a chalkboard, what it works with as price tags, the shop's rules, questions, joining.
export default function HomePage() {
  return (
    <>
      <a href="#main" className="skip-link">{en.skip}</a>
      <SiteHeader />
      <main id="main">
        <Hero />
        <DayStory />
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
