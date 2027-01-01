import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { createHashRouter, Navigate, RouterProvider, useRouteError } from "react-router-dom";
import { Shell } from "./components/Shell";
import { Spinner } from "./components/ui";
import { connect } from "./lib/api";
import { type EngineStatus, engineStatus, restartEngine } from "./lib/desktop";
import { Activity } from "./pages/Activity";
import { Cleanup } from "./pages/Cleanup";
import { Organise } from "./pages/Organise";
import { Overview } from "./pages/Overview";
import { RuleEditor } from "./pages/RuleEditor";
import { Rules } from "./pages/Rules";
import { Settings } from "./pages/Settings";

function Crashed() {
  const error = useRouteError();
  return (
    <main className="flex h-full flex-col items-center justify-center gap-4 p-6 text-center">
      <h1>This page stopped working</h1>
      <p className="max-w-md text-soft">
        Sorting carries on in the background, and your files are not affected.
        {error instanceof Error && ` (${error.message})`}
      </p>
      <button type="button" className="btn btn-main" onClick={() => window.location.reload()}>Reload</button>
    </main>
  );
}

const router = createHashRouter([
  {
    element: <Shell />,
    errorElement: <Crashed />,
    children: [
      { path: "/", element: <Overview /> },
      { path: "/rules", element: <Rules /> },
      { path: "/rules/new", element: <RuleEditor key="new" /> },
      { path: "/rules/:id", element: <RuleEditor /> },
      { path: "/organise", element: <Organise /> },
      { path: "/activity", element: <Activity /> },
      { path: "/cleanup", element: <Cleanup /> },
      { path: "/settings", element: <Settings /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

/** Wait for the engine, and reconnect if it restarts on another port. */
export function App() {
  const [status, setStatus] = useState<EngineStatus>({ state: "starting" });
  const queries = useQueryClient();

  const check = useCallback(async () => {
    const next = await engineStatus().catch(
      (e): EngineStatus => ({ state: "failed", message: String(e) }),
    );
    if (next.state === "ready") connect(next.url, next.token);
    setStatus((old) => {
      if (JSON.stringify(old) === JSON.stringify(next)) return old;
      if (next.state === "ready") void queries.invalidateQueries();
      return next;
    });
  }, [queries]);

  useEffect(() => {
    const first = setTimeout(check, 0);
    const timer = setInterval(check, status.state === "ready" ? 3000 : 400);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [check, status.state]);

  if (status.state === "ready") return <RouterProvider router={router} />;
  return (
    <main className="flex h-full flex-col items-center justify-center gap-4 p-6 text-center">
      <img src="/mark.svg" alt="" className="size-16 rounded-lg bg-white p-1" />
      {status.state === "starting" ? (
        <Spinner label="Starting ValidFlow" />
      ) : (
        <>
          <h1>ValidFlow can’t start</h1>
          <p className="max-w-md text-soft">{status.message}. Your files have not been changed.</p>
          <button
            type="button" className="btn btn-main"
            onClick={() => void restartEngine().then(() => setStatus({ state: "starting" }))}
          >
            Try again
          </button>
        </>
      )}
    </main>
  );
}
