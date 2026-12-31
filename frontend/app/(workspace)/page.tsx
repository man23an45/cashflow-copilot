import type { Metadata } from "next";

import { ChatScreen } from "@/components/ChatScreen";
import { Slide } from "@/components/Slide";

// The app opens on Chat: asking is the main thing owners do. Today lives at /today.
export const metadata: Metadata = { title: "Chat · Cashflow Copilot" };

export default function ChatPage() {
  return <Slide><ChatScreen /></Slide>;
}
