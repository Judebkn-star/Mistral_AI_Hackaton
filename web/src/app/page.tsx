import HeroStage from "@/components/landing/HeroStage";
import { FinalCta, Footer, Guardrails, HeroText, HowItWorks, Proof, SiteNav, Stack } from "@/components/landing/Sections";

export default function Home() {
  return (
    <div className="glow-top">
      <SiteNav />
      <main>
        <HeroText />
        <HeroStage />
        <HowItWorks />
        <Proof />
        <Guardrails />
        <Stack />
        <FinalCta />
      </main>
      <Footer />
    </div>
  );
}
