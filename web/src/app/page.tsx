import PixelScene, { PixelBands } from "@/components/PixelScene";
import HeroStage from "@/components/landing/HeroStage";
import { FinalCta, Footer, Guardrails, HeroText, HowItWorks, Proof, SiteNav, Stack } from "@/components/landing/Sections";

export default function Home() {
  return (
    <div className="glow-top">
      <div className="mistral-stripe" aria-hidden><i /><i /><i /><i /><i /></div>
      <SiteNav />
      <main>
        <section className="px-grid relative min-h-[600px] border-b border-line">
          <PixelScene />
          <div className="relative z-10">
            <HeroText />
          </div>
        </section>
        <HeroStage />
        <Proof />
        <HowItWorks />
        <Guardrails />
        <Stack />
        <FinalCta />
      </main>
      <div className="mistral-stripe" aria-hidden><i /><i /><i /><i /><i /></div>
      <Footer />
      <PixelBands />
    </div>
  );
}
