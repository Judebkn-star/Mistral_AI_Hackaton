import type { Metadata } from "next";
import { GeistSans } from "geist/font";
import { GeistMono } from "geist/font/mono";
import { SentinelleProvider } from "@/lib/store";
import "@fontsource-variable/inter";
import "./globals.css";

export const metadata: Metadata = {
  title: "Sentinelle · l'agent d'astreinte",
  description: "Timestral voit venir. Les agents débattent. L'humain décide.",
};

// Pose le thème avant le premier rendu, pour éviter un éclair de la mauvaise couleur.
const themeScript = `(function(){try{var t=localStorage.getItem("sentinelle-theme");if(t!=="light"&&t!=="dark"){t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"}document.documentElement.dataset.theme=t}catch(e){document.documentElement.dataset.theme="light"}})();`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="fr"
      suppressHydrationWarning
      className={`${GeistSans.variable} ${GeistMono.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="min-h-full flex flex-col font-sans">
        <SentinelleProvider>{children}</SentinelleProvider>
      </body>
    </html>
  );
}
