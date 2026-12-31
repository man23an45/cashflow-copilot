import { Gate } from "@/components/AccountGate";
import { RecordsFrame } from "@/components/RecordsFrame";
import { Slide } from "@/components/Slide";

// The title and the four section tabs stay put while the section under them changes.
export default function RecordsLayout({ children }: { children: React.ReactNode }) {
  return <Gate label="Records"><Slide><RecordsFrame>{children}</RecordsFrame></Slide></Gate>;
}
