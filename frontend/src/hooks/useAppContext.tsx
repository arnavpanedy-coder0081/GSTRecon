import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { Business, Job } from "@/types";
import { api } from "@/services/api";

interface AppContextValue {
  businesses: Business[];
  activeBusiness: Business | null;
  setActiveBusinessId: (id: number | null) => void;
  refreshBusinesses: () => Promise<void>;
  loadingBusinesses: boolean;
  theme: "light" | "dark";
  toggleTheme: () => void;
  setThemeMode: (mode: "light" | "dark") => void;
  activeJobs: Job[];
  refreshJobs: () => Promise<void>;
  backendConnected: boolean;
  appVersion: string;
}

const AppContext = createContext<AppContextValue | null>(null);
const ACTIVE_BIZ_KEY = "gstrecon_active_business_id";
const THEME_KEY = "gstrecon_theme";

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [activeId, setActiveId] = useState<number | null>(() => {
    const saved = localStorage.getItem(ACTIVE_BIZ_KEY);
    return saved ? Number(saved) : null;
  });
  const [loadingBusinesses, setLoadingBusinesses] = useState(true);
  const [backendConnected, setBackendConnected] = useState(true);
  const [appVersion, setAppVersion] = useState("1.0.0");
  const [activeJobs, setActiveJobs] = useState<Job[]>([]);
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const saved = localStorage.getItem(THEME_KEY);
    return saved === "dark" ? "dark" : "light";
  });

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") root.classList.add("dark");
    else root.classList.remove("dark");
    localStorage.setItem(THEME_KEY, theme);
  }, [theme]);

  const setThemeMode = useCallback((mode: "light" | "dark") => setTheme(mode), []);
  const toggleTheme = useCallback(() => setTheme((prev) => (prev === "dark" ? "light" : "dark")), []);

  const setActiveBusinessId = useCallback((id: number | null) => {
    setActiveId(id);
    if (id === null) localStorage.removeItem(ACTIVE_BIZ_KEY);
    else localStorage.setItem(ACTIVE_BIZ_KEY, String(id));
  }, []);

  const refreshBusinesses = useCallback(async () => {
    try {
      const list = await api.listBusinesses();
      setBusinesses(list);
      setBackendConnected(true);
      setActiveId((prev) => {
        if (list.length === 0) return null;
        if (prev && list.some((b) => b.id === prev)) return prev;
        localStorage.setItem(ACTIVE_BIZ_KEY, String(list[0].id));
        return list[0].id;
      });
    } catch {
      setBackendConnected(false);
    } finally {
      setLoadingBusinesses(false);
    }
  }, []);

  const refreshJobs = useCallback(async () => {
    try {
      const jobs = await api.listJobs(activeId ?? undefined);
      setActiveJobs(jobs.slice(0, 10));
    } catch {
      // ignore transient polling failure
    }
  }, [activeId]);

  useEffect(() => {
    api.health()
      .then((h) => {
        setBackendConnected(true);
        setAppVersion(h.version);
      })
      .catch(() => setBackendConnected(false));
    refreshBusinesses();
  }, [refreshBusinesses]);

  useEffect(() => {
    refreshJobs();
    const timer = window.setInterval(() => {
      refreshJobs();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [refreshJobs]);

  const activeBusiness = businesses.find((b) => b.id === activeId) ?? null;

  return (
    <AppContext.Provider
      value={{
        businesses,
        activeBusiness,
        setActiveBusinessId,
        refreshBusinesses,
        loadingBusinesses,
        theme,
        toggleTheme,
        setThemeMode,
        activeJobs,
        refreshJobs,
        backendConnected,
        appVersion,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useAppContext must be used within AppProvider");
  return ctx;
}
