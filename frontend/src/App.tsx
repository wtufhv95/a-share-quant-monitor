import React, { useEffect, useState } from "react";
import { api, clearStoredToken, getStoredToken, setUnauthorizedHandler } from "./api/client";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";

export function App() {
  const [authenticated, setAuthenticated] = useState<boolean>(false);
  const [checking, setChecking] = useState<boolean>(true);
  const [dark, setDark] = useState<boolean>(() => {
    const saved = localStorage.getItem("aqm_theme");
    return saved ? saved === "dark" : true;
  });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("aqm_theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    setUnauthorizedHandler(() => setAuthenticated(false));
    const token = getStoredToken();
    if (!token) {
      setAuthenticated(false);
      setChecking(false);
      return;
    }
    api
      .verifyAuth()
      .then(() => setAuthenticated(true))
      .catch(() => {
        clearStoredToken();
        setAuthenticated(false);
      })
      .finally(() => setChecking(false));
  }, []);

  if (checking) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-300 text-sm">
        正在校验访问凭证...
      </div>
    );
  }

  if (!authenticated) {
    return <LoginPage onLoginSuccess={() => setAuthenticated(true)} />;
  }

  return (
    <DashboardPage
      dark={dark}
      onToggleTheme={() => setDark((d) => !d)}
      onLogout={() => setAuthenticated(false)}
    />
  );
}

export default App;
