export interface WorkspaceUser {
  id: string;
  organization_id: string;
  first_name: string;
  last_name: string;
  display_name?: string;
  role: "OWNER" | "ADMIN" | "AGENT" | "CUSTOMER";
}

export interface SearchItem {
  id: string;
  title: string;
  subtitle: string;
  href: string;
  kind: "ticket" | "article";
}
