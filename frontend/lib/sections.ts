// Records sections, shared by the server route and the client screen.
export const SECTIONS = ["stock", "parties", "entries", "cash"] as const;
export type Section = (typeof SECTIONS)[number];
