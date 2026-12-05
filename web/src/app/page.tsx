import HeroStage from "@/components/landing/HeroStage";
import { FinalCta, Footer, Guardrails, HeroText, HowItWorks, Proof, SiteNav, Stack } from "@/components/landing/Sections";

export default function Home() {
  return (
    <div className="glow-top">
      <div className="mistral-stripe" aria-hidden><i /><i /><i /><i /><i /></div>
      <SiteNav />
      <main>
        <HeroText />
        <HeroStage />
        <Proof />
        <HowItWorks />
        <Guardrails />
        <Stack />
        <FinalCta />
      </main>
      <div className="mistral-stripe" aria-hidden><i /><i /><i /><i /><i /></div>
      <Footer />
    </div>
  );
}
