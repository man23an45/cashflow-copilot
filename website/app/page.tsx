import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { Features, FinalCta, HowItWorks, Hero, ProductPreview, Problems, Solution, Trust } from "@/components/Landing";

// Landing page: value, problem, solution, how it works, features, product preview, trust, final CTA.
export default function HomePage() {
  return (
    <>
      <a href="#main" className="skip-link">Skip to content</a>
      <SiteHeader />
      <main id="main">
        <Hero />
        <Problems />
        <Solution />
        <HowItWorks />
        <Features />
        <ProductPreview />
        <Trust />
        <FinalCta />
      </main>
      <SiteFooter />
    </>
  );
}
