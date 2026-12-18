import { DayStory } from "@/components/DayStory";
import { JoinPilot } from "@/components/JoinPilot";
import { Hero, Trust, Works } from "@/components/Sections";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { en } from "@/lib/strings/en";

// Landing: live demo first, then a real day at the counter, why it's safe,
// what it works with, and the pilot sign-up.
export default function HomePage() {
  return (
    <>
      <a href="#main" className="skip-link">{en.skip}</a>
      <SiteHeader />
      <main id="main">
        <Hero />
        <DayStory />
        <Trust />
        <Works />
        <JoinPilot />
      </main>
      <SiteFooter />
    </>
  );
}
