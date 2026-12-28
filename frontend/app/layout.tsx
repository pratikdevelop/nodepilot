import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = { title: "NodePilot | Bitcoin Node Operations", description: "Monitor Bitcoin Core nodes with confidence." };
export default function RootLayout({ children }: Readonly<{children: React.ReactNode}>) {
  return <html lang="en"><body>{children}</body></html>;
}
