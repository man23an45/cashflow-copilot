import { Chits } from "@/components/Chits";
import { JoinPilot } from "@/components/JoinPilot";
import { Motion } from "@/components/Motion";
import { DayStory, Faq, Hero, Trust, Works } from "@/components/Sections";
import { SpeakSpotlight, SummarySpotlight } from "@/components/Spotlights";
import { Stuck } from "@/components/Stuck";
import { TryIt } from "@/components/TryIt";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { site, type Lang } from "@/lib/strings";

// The advert, in either language: the chalkboard with the app in a 3D phone, loose
// chits turning into one clear page, try it yourself, Hinglish
// and voice, a day at the shop, the morning summary and pay links, what is stuck outside, what it works with, the rules on a
// khata page, questions, joining. / renders it in Hinglish, /en in English.
export function Landing({ lang }: { lang: Lang }) {
  const s = site(lang);
  return (
    <>
      <a href="#main" className="skip-link">{s.skip}</a>
      <SiteHeader lang={lang} />
      <main id="main">
        <Hero lang={lang} />
        <Chits lang={lang} />
        <TryIt lang={lang} />
        <SpeakSpotlight lang={lang} />
        <DayStory lang={lang} />
        <SummarySpotlight lang={lang} />
        <Stuck lang={lang} />
        <Works lang={lang} />
        <Trust lang={lang} />
        <Faq lang={lang} />
        <JoinPilot lang={lang} />
      </main>
      <SiteFooter lang={lang} />
      <Motion />
    </>
  );
}
