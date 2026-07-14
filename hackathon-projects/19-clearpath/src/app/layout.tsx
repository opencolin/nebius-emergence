import type { Metadata } from "next";
import { Barlow, Barlow_Condensed, IBM_Plex_Mono, Instrument_Serif, Space_Grotesk } from "next/font/google";
import { ClerkProvider } from "@clerk/nextjs";
import "./globals.css";
import { clerkEnabled, AFTER_AUTH_URL, SIGN_IN_URL, SIGN_UP_URL } from "@/lib/auth";

// Industry design direction — Barlow (body) + Barlow Condensed (headings). See globals.css.
const barlow = Barlow({
  variable: "--font-barlow",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

const barlowCondensed = Barlow_Condensed({
  variable: "--font-barlow-condensed",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

// IBM Plex Mono — the "machine / audit-log" voice: coordinates, hashes, tabular readouts.
const plexMono = IBM_Plex_Mono({
  variable: "--font-plex-mono",
  subsets: ["latin"],
  weight: ["400", "500", "600"],
});

// Instrument Serif — the "law / record" voice: the landing's editorial display headline.
const instrumentSerif = Instrument_Serif({
  variable: "--font-instrument-serif",
  subsets: ["latin"],
  weight: ["400"],
  style: ["normal", "italic"],
});

// Brand wordmark face — see src/components/logo.tsx.
const spaceGrotesk = Space_Grotesk({
  variable: "--font-space-grotesk",
  subsets: ["latin"],
  weight: ["500", "600", "700"],
});

export const metadata: Metadata = {
  title: "ClearPath — Trade Compliance AI agent",
  description: "Mission control for verified trade-compliance decisions.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const body = (
    <html
      lang="en"
      className={`${barlow.variable} ${barlowCondensed.variable} ${plexMono.variable} ${instrumentSerif.variable} ${spaceGrotesk.variable} h-full antialiased`}
    >
      <body className="h-full">{children}</body>
    </html>
  );

  // Only mount ClerkProvider when keys are configured — otherwise it throws on
  // boot and would take the whole app (incl. the existing features) down with it.
  if (!clerkEnabled) return body;

  return (
    <ClerkProvider
      signInUrl={SIGN_IN_URL}
      signUpUrl={SIGN_UP_URL}
      signInFallbackRedirectUrl={AFTER_AUTH_URL}
      signUpFallbackRedirectUrl={AFTER_AUTH_URL}
      afterSignOutUrl="/"
      appearance={{
        variables: {
          colorBackground: "#f4f4f5",
          colorPrimary: "#5980a6",
          colorForeground: "#1d1f20",
          colorInput: "#eaeaec",
          colorInputForeground: "#1d1f20",
          fontFamily: "Barlow, ui-sans-serif, system-ui, sans-serif",
        },
      }}
    >
      {body}
    </ClerkProvider>
  );
}
