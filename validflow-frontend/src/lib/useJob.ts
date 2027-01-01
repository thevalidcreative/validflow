import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Job } from "./types";

interface JobState<T> {
  running: boolean;
  done: number;
  total: number | null;
  result: T | null;
  error: string | null;
}
const idle = { running: false, done: 0, total: null, result: null, error: null };

/** Run a background task on the engine and follow its progress. */
export function useJob<T>() {
  const [state, setState] = useState<JobState<T>>(idle);
  const turn = useRef(0);
  const jobId = useRef<string | null>(null);

  const cancel = useCallback(() => {
    turn.current++;
    if (jobId.current) void api.cancelJob(jobId.current).catch(() => {});
    jobId.current = null;
  }, []);

  const start = useCallback(
    async (begin: () => Promise<Job<T>>, keepResult = false): Promise<T | null> => {
      cancel();
      const mine = turn.current;
      setState((s) => ({ ...idle, running: true, result: keepResult ? s.result : null }));
      try {
        let job = await begin();
        if (mine !== turn.current) {
          void api.cancelJob(job.id).catch(() => {});
          return null;
        }
        jobId.current = job.id;
        for (let wait = 60; job.status === "running"; wait = Math.min(wait * 1.5, 500)) {
          await new Promise((r) => setTimeout(r, wait));
          job = await api.job<T>(job.id);
          if (mine !== turn.current) return null;
          const { done, total } = job;
          if (job.status === "running") setState((s) => ({ ...s, done, total }));
        }
        jobId.current = null;
        setState({
          running: false, done: job.done, total: job.total, result: job.result,
          error: job.status === "failed" ? (job.error ?? "Something went wrong") : null,
        });
        return job.status === "done" ? job.result : null;
      } catch (e) {
        if (mine === turn.current) {
          jobId.current = null;
          setState({ ...idle, error: (e as Error).message });
        }
        return null;
      }
    },
    [cancel],
  );

  const reset = useCallback(() => {
    cancel();
    setState(idle);
  }, [cancel]);

  useEffect(() => cancel, [cancel]);
  return { ...state, start, reset };
}
