import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "IIPCS | Integrated Industrial Production Continuity System",
  description:
    "Early-Warning Risk Intelligence, Predictive ML Anomaly Detection, Production Continuity Agent, and Tata Motors Commercial Vehicles Industry Intelligence.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#0B1120] text-slate-200 antialiased">
        {children}
      </body>
    </html>
  );
}
