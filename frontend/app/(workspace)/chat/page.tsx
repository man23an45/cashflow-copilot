import type { Metadata } from "next";

import { ChatScreen } from "@/components/ChatScreen";

export const metadata: Metadata = { title: "Chat · Cashflow Copilot" };

export default function ChatPage() {
  return <ChatScreen />;
}
