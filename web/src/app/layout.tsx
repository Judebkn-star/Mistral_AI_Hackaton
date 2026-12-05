import type { Metadata } from "next";
import { GeistSans } from "geist/font";
import { GeistMono } from "geist/font/mono";
import { SentinelleProvider } from "@/lib/store";
import "@fontsource-variable/inter";
import "./globals.css";

export const metadata: Metadata = {
  title: "Sentinelle · the on-call agent",
  description: "Timestral sees it coming. Agents debate. A human decides.",
};

// Sets the theme before first paint, to avoid a flash of the wrong colour.
const themeScript = `(function(){try{var t=localStorage.getItem("sentinelle-theme");if(t!=="light"&&t!=="dark"){t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"}document.documentElement.dataset.theme=t}catch(e){document.documentElement.dataset.theme="light"}})();`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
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
