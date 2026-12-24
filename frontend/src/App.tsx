import { QueryClientProvider } from "@tanstack/react-query";
import { Tooltip } from "radix-ui";
import { lazy, Suspense } from "react";
import { BrowserRouter, Route, Routes } from "react-router";

import { AdminLayout } from "@/admin/AdminLayout";
import { adminPages } from "@/admin/pages";
import { ApprovalsPage } from "@/agents/ApprovalsPage";
import { RunPage } from "@/agents/RunPage";
import { queryClient } from "@/api/query";
import { ArtifactPage } from "@/artifacts/ArtifactPage";
import { ArtifactsPage } from "@/artifacts/ArtifactsPage";
import { FirstPasswordPage } from "@/auth/FirstPasswordPage";
import { LoginPage } from "@/auth/LoginPage";
import { useSession } from "@/auth/session";
import { ChatPage } from "@/chat/ChatPage";
import { NewChatPage } from "@/chat/NewChatPage";
import { DocumentPage } from "@/knowledge/DocumentPage";
import { LibrariesPage } from "@/knowledge/LibrariesPage";
import { LibraryPage } from "@/knowledge/LibraryPage";
import { SearchPage } from "@/knowledge/SearchPage";
import { Shell } from "@/layout/Shell";
import { LearningPage } from "@/learning/LearningPage";
import { NotesPage } from "@/memory/NoteList";
import { NewNotePage, NotePage } from "@/memory/NotePage";
import { ProjectActivity, ProjectArtifacts, ProjectChats, ProjectLayout, ProjectMemory, ProjectNotes, ProjectSkills } from "@/projects/ProjectPage";
import { ProjectSettings } from "@/projects/ProjectSettings";
import { ProjectSources } from "@/projects/ProjectSources";
import { ProjectsPage } from "@/projects/ProjectsPage";
import { AnalyzePage } from "@/research/AnalyzePage";
import { ResearchLayout, ResearchPage } from "@/research/ResearchPage";
import { SettingsPage } from "@/settings/SettingsPage";
import { EditSkillPage, NewSkillPage } from "@/skills/SkillEditor";
import { SkillPage } from "@/skills/SkillPage";
import { SkillsLayout, SkillsPage } from "@/skills/SkillsPage";
import { Empty, Loading, QueryState } from "@/ui/State";
import { ToastProvider } from "@/ui/Toast";
import { WorkflowsPage } from "@/workflows/WorkflowsPage";

const WorkflowEditor = lazy(() => import("@/workflows/WorkflowEditor"));

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Tooltip.Provider delayDuration={400}>
        <ToastProvider>
          <BrowserRouter>
            <Pages />
          </BrowserRouter>
        </ToastProvider>
      </Tooltip.Provider>
    </QueryClientProvider>
  );
}

function Pages() {
  const session = useSession();
  return (
    <QueryState query={session}>
      {({ user }) => {
        if (!user) return <LoginPage />;
        if (user.must_change_password) return <FirstPasswordPage />;
        return (
          <Routes>
            <Route element={<Shell />}>
              <Route index element={<NewChatPage />} />
              <Route path="c/:id" element={<ChatPage />} />
              <Route path="projects">
                <Route index element={<ProjectsPage />} />
                <Route path=":id" element={<ProjectLayout />}>
                  <Route index element={<ProjectChats />} />
                  <Route path="sources" element={<ProjectSources />} />
                  <Route path="artifacts" element={<ProjectArtifacts />} />
                  <Route path="notes" element={<ProjectNotes />} />
                  <Route path="skills" element={<ProjectSkills />} />
                  <Route path="memory" element={<ProjectMemory />} />
                  <Route path="activity" element={<ProjectActivity />} />
                  <Route path="settings" element={<ProjectSettings />} />
                </Route>
              </Route>
              <Route path="artifacts">
                <Route index element={<ArtifactsPage />} />
                <Route path=":id" element={<ArtifactPage />} />
              </Route>
              <Route path="learning" element={<LearningPage />} />
              <Route path="approvals" element={<ApprovalsPage />} />
              <Route path="runs/:id" element={<RunPage />} />
              <Route path="research" element={<ResearchLayout />}>
                <Route index element={<ResearchPage />} />
                <Route path="analyze" element={<AnalyzePage />} />
              </Route>
              <Route element={<SkillsLayout />}>
                <Route path="skills" element={<SkillsPage />} />
                <Route path="skills/new" element={<NewSkillPage />} />
                <Route path="skills/:id" element={<SkillPage />} />
                <Route path="skills/:id/edit" element={<EditSkillPage />} />
                <Route path="workflows" element={<WorkflowsPage />} />
              </Route>
              {["workflows/new", "workflows/:id"].map((path) => (
                <Route
                  key={path}
                  path={path}
                  element={
                    <Suspense fallback={<Loading />}>
                      <WorkflowEditor />
                    </Suspense>
                  }
                />
              ))}
              <Route path="notes">
                <Route index element={<NotesPage />} />
                <Route path="new" element={<NewNotePage />} />
                <Route path=":id" element={<NotePage />} />
              </Route>
              <Route path="knowledge">
                <Route index element={<LibrariesPage />} />
                <Route path="search" element={<SearchPage />} />
                <Route path="libraries/:id" element={<LibraryPage />} />
                <Route path="documents/:id" element={<DocumentPage />} />
              </Route>
              <Route path="settings" element={<SettingsPage />} />
              <Route path="admin" element={<AdminLayout />}>
                {adminPages.map(({ path, Page }) => (
                  <Route key={path} path={path} element={<Page />} />
                ))}
              </Route>
              <Route path="*" element={<Empty title="This page does not exist" />} />
            </Route>
          </Routes>
        );
      }}
    </QueryState>
  );
}
