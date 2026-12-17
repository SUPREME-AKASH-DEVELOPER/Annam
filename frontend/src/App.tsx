import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import Shell from "./components/Shell";
import { LogoMark } from "./components/Logo";
import { useAuth } from "./lib/auth";

const Admin = lazy(() => import("./pages/Admin"));
const Feed = lazy(() => import("./pages/Feed"));
const Home = lazy(() => import("./pages/Home"));
const Impact = lazy(() => import("./pages/Impact"));
const Inventory = lazy(() => import("./pages/Inventory"));
const Login = lazy(() => import("./pages/Login"));
const Overview = lazy(() => import("./pages/Overview"));
const Pickups = lazy(() => import("./pages/Pickups"));
const Recovery = lazy(() => import("./pages/Recovery"));
const Scan = lazy(() => import("./pages/Scan"));
const Settings = lazy(() => import("./pages/Settings"));
const Signup = lazy(() => import("./pages/Signup"));
const Surplus = lazy(() => import("./pages/Surplus"));

function Splash() {
  return (
    <div className="flex min-h-full items-center justify-center bg-paper">
      <div className="text-center">
        <span className="mx-auto flex h-12 w-12 animate-pulse items-center justify-center rounded-xl bg-shell text-saffron">
          <LogoMark size={26} />
        </span>
        <p className="mt-3 font-mono text-[10px] uppercase tracking-[0.18em] text-ink-muted">
          Annam
        </p>
      </div>
    </div>
  );
}

/** Business only routes send an NGO to the feed, and the reverse. */
function Guard({ allow, children }: { allow: "business" | "ngo"; children: JSX.Element }) {
  const { session } = useAuth();
  const kind = session?.organization?.kind;
  if (kind && kind !== allow && kind !== "recovery") {
    return <Navigate to={allow === "business" ? "/feed" : "/overview"} replace />;
  }
  return children;
}

function AppRoutes() {
  const { session, ready, isNgo, isAdmin } = useAuth();

  if (!ready) return <Splash />;
  if (!session) {
    return (
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );
  }

  const home = isAdmin ? "/console" : isNgo ? "/feed" : "/overview";

  // The administrator has no tenant, so none of the tenant screens can load
  // for them. They get the console, the settings page and nothing else.
  if (isAdmin) {
    return (
      <Routes>
        <Route element={<Shell />}>
          <Route path="/console" element={<Admin />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/console" replace />} />
        </Route>
      </Routes>
    );
  }

  return (
    <Routes>
      <Route path="/login" element={<Navigate to={home} replace />} />
      <Route path="/signup" element={<Navigate to={home} replace />} />
      <Route element={<Shell />}>
        <Route path="/overview" element={<Guard allow="business"><Overview /></Guard>} />
        <Route path="/inventory" element={<Guard allow="business"><Inventory /></Guard>} />
        <Route path="/surplus" element={<Guard allow="business"><Surplus /></Guard>} />
        <Route path="/scan" element={<Guard allow="business"><Scan /></Guard>} />
        <Route path="/feed" element={<Guard allow="ngo"><Feed /></Guard>} />
        <Route path="/pickups" element={<Pickups />} />
        <Route path="/recovery" element={<Recovery />} />
        <Route path="/impact" element={<Impact />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<Navigate to={home} replace />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <Suspense fallback={<Splash />}>
      <AppRoutes />
    </Suspense>
  );
}
