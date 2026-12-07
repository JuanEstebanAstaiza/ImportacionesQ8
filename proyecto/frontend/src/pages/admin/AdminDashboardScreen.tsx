import { useEffect, useRef } from "react";
import type { SidebarCtrl } from "@/types/portal";
import { Sidebar } from "@shared/layout/Sidebar";
import { AppHeader, USER } from "@shared/layout/AppHeader";
import { AdminDashboard } from "@/pages/admin/AdminDashboard";
import { ADMIN_SECTION_BY_SCREEN, type AdminScreen } from "./adminSections";

export function AdminDashboardScreen({ sb, onRefreshGlobal, screen }: { sb: SidebarCtrl; onRefreshGlobal?: () => Promise<void>; screen: AdminScreen }) {
  const mainRef = useRef<HTMLElement | null>(null);
  const section = ADMIN_SECTION_BY_SCREEN[screen];
  useEffect(() => { mainRef.current?.scrollTo({ top: 0, behavior: "auto" }); }, [section]);
  return (
    <div className="flex h-screen bg-background overflow-hidden">
      <Sidebar {...sb} active={screen} />
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden bg-background">
        <AppHeader user={USER} sb={sb} />
        <main ref={mainRef} className="flex-1 overflow-y-auto px-6 py-6"><div className="max-w-6xl mx-auto"><div className="admin-dashboard"><AdminDashboard onRefreshGlobal={onRefreshGlobal} section={section} /></div></div></main>
      </div>
    </div>
  );
}
