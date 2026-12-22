import { QueryClientProvider } from "@tanstack/react-query";
import { Tooltip } from "radix-ui";
import { BrowserRouter, Route, Routes } from "react-router";

import { AdminLayout } from "@/admin/AdminLayout";
import { adminPages } from "@/admin/pages";
import { queryClient } from "@/api/query";
import { FirstPasswordPage } from "@/auth/FirstPasswordPage";
import { LoginPage } from "@/auth/LoginPage";
import { useSession } from "@/auth/session";
import { ChatPage } from "@/chat/ChatPage";
import { NewChatPage } from "@/chat/NewChatPage";
import { Shell } from "@/layout/Shell";
import { SettingsPage } from "@/settings/SettingsPage";
import { Empty, QueryState } from "@/ui/State";
import { ToastProvider } from "@/ui/Toast";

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
