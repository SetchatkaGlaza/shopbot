import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router";
import { auth } from "./lib/api";
import Layout from "./components/Layout";
import { Spinner, Toaster } from "./components/ui";
import Login from "./pages/Login";
const Dashboard = lazy(() => import("./pages/Dashboard"));
const Orders = lazy(() => import("./pages/Orders"));
const Products = lazy(() => import("./pages/Products"));
const Clients = lazy(() => import("./pages/Clients"));
const Broadcasts = lazy(() => import("./pages/Broadcasts"));
const Promos = lazy(() => import("./pages/Promos"));
const BotPage = lazy(() => import("./pages/BotPage"));
const SettingsPage = lazy(() => import("./pages/Settings"));

// Каждый раздел грузится отдельным файлом: первая загрузка админки быстрее.
const page = (el: ReactNode) => <Suspense fallback={<Spinner />}>{el}</Suspense>;

export default function App() {
  const [authed, setAuthed] = useState(Boolean(auth.token));
  useEffect(() => {
    const h = () => setAuthed(false);
    window.addEventListener("shopbot:logout", h);
    return () => window.removeEventListener("shopbot:logout", h);
  }, []);

  if (!authed) return (<><Login onLogin={() => setAuthed(true)} /><Toaster /></>);
  return (
    <>
      <Routes>
        <Route element={<Layout onLogout={() => { auth.clear(); setAuthed(false); }} />}>
          <Route index element={page(<Dashboard />)} />
          <Route path="orders" element={page(<Orders />)} />
          <Route path="products" element={page(<Products />)} />
          <Route path="clients" element={page(<Clients />)} />
          <Route path="broadcasts" element={page(<Broadcasts />)} />
          <Route path="promos" element={page(<Promos />)} />
          <Route path="bot" element={page(<BotPage />)} />
          <Route path="settings" element={page(<SettingsPage />)} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
      <Toaster />
    </>
  );
}
