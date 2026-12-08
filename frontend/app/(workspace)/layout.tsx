import { AppShell } from "@/components/AppShell";
import { WorkspaceProvider } from "@/lib/workspace";

// Every workspace screen shares one state provider and one shell, so moving
// between Today, Chat, Records and Settings keeps the draft, the conversation
// and any open entry slip.
export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return (
    <WorkspaceProvider>
      <AppShell>{children}</AppShell>
    </WorkspaceProvider>
  );
}
