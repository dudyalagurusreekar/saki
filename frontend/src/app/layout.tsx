import type { Metadata, Viewport } from "next";
import "./globals.css";
import Providers from "./providers";

// ✅ SEO + App Identity
export const metadata: Metadata = {
  title: {
    default: "Saki AI",
    template: "%s | Saki AI",
  },
  description: "AI Close Companion powered by FastAPI + Next.js",
  applicationName: "Saki AI",
};

// ✅ Mobile responsiveness
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  maximumScale: 1,
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
    >
      <body className="h-screen w-screen overflow-hidden bg-slate-50 text-slate-900 antialiased">
        <Providers>
          <div className="h-screen w-screen overflow-hidden flex flex-col">
            {children}
          </div>
        </Providers>
      </body>
    </html>
  );
}