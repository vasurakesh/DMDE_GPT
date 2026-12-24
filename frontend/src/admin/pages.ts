import type { ComponentType } from "react";

import { AgentsPage } from "./AgentsPage";
import { AuditPage } from "./AuditPage";
import { GroupsPage } from "./GroupsPage";
import { KnowledgePage } from "./KnowledgePage";
import { MemoryPage } from "./MemoryPage";
import { ModelsPage } from "./ModelsPage";
import { OverviewPage } from "./OverviewPage";
import { ProjectsPage } from "./ProjectsPage";
import { RolesPage } from "./RolesPage";
import { SkillsPage } from "./SkillsPage";
import { UsersPage } from "./UsersPage";

export interface AdminPage {
  path: string;
  label: string;
  permission: string;
  Page: ComponentType;
}

export const adminPages: AdminPage[] = [
  { path: "overview", label: "Overview", permission: "system.view", Page: OverviewPage },
  { path: "users", label: "Users", permission: "users.view", Page: UsersPage },
  { path: "groups", label: "Groups", permission: "groups.manage", Page: GroupsPage },
  { path: "roles", label: "Roles", permission: "users.view", Page: RolesPage },
  { path: "models", label: "Models", permission: "models.manage", Page: ModelsPage },
  { path: "knowledge", label: "Knowledge", permission: "knowledge.admin", Page: KnowledgePage },
  { path: "skills", label: "Skills", permission: "skills.review", Page: SkillsPage },
  { path: "agents", label: "Agents", permission: "agents.manage", Page: AgentsPage },
  { path: "projects", label: "Projects", permission: "projects.admin", Page: ProjectsPage },
  { path: "memory", label: "Memory", permission: "memory.admin", Page: MemoryPage },
  { path: "audit", label: "Audit log", permission: "audit.view", Page: AuditPage },
];
