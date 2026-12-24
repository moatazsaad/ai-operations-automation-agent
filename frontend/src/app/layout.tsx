import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { Providers } from "./providers";
import "./globals.css";

// One family, two cuts: Geist for reading, Geist Mono for codes, column
// heads and figures in tables. next/font downloads both at build time and
// serves them from this origin, so there is no runtime request to Google.
const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "AI Procurement Control Tower",
  description:
    "An AI operations agent over live supplier, inventory and purchase-order data: rule-ranked risk, agent investigation through read-only tools, and human-approved actions.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f9fafb" },
    { media: "(prefers-color-scheme: dark)", color: "#0d0e11" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      // next-themes sets the "dark" class on this element after the page
      // loads (it has to run client-side to read the saved preference), so
      // the server-rendered HTML and the first client render briefly
      // disagree on this one attribute. suppressHydrationWarning tells React
      // that's expected here, instead of logging a false-positive warning.
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
