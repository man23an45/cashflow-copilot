import { redirect } from "next/navigation";

// Chat moved to the home page; old links and bookmarks to /chat land there.
export default function OldChatPage() {
  redirect("/");
}
