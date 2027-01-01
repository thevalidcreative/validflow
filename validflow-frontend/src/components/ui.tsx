import { AlertTriangle, Check, LoaderCircle, X } from "lucide-react";
import {
  createContext, type ReactNode, useCallback, useContext, useEffect, useId, useMemo, useRef, useState,
} from "react";

export function Spinner({ label }: { label: string }) {
  return (
    <p role="status" className="flex items-center gap-2 text-soft">
      <LoaderCircle size={16} className="animate-spin" aria-hidden /> {label}
    </p>
  );
}

export function Skeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading" className="space-y-3 p-4">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="skeleton h-9" />
      ))}
    </div>
  );
}

export function ErrorNote({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-lg bg-bad-wash p-3">
      <AlertTriangle size={18} className="mt-0.5 shrink-0 text-bad" aria-hidden />
      <p className="min-w-0 flex-1 break-words">{message}</p>
      {retry && (
        <button type="button" className="font-semibold underline" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-6 py-10 text-center">
      <p className="text-base font-semibold">{title}</p>
      <div className="mx-auto mt-1 max-w-md text-soft">{children}</div>
    </div>
  );
}

export function Switch({
  checked, onChange, label, disabled,
}: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button
      type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled}
      onClick={() => onChange(!checked)}
      className={`relative h-6 w-10 shrink-0 rounded-full border-[1.5px] border-ink disabled:opacity-50 ${checked ? "bg-signal" : "bg-panel"}`}
    >
      <span
        className={`absolute top-1/2 size-3.5 -translate-y-1/2 rounded-full transition-[left] ${checked ? "left-[20px] bg-[#15171a]" : "left-[3px] bg-edge"}`}
      />
    </button>
  );
}

/** A setting with its explanation on the left and a control on the right. */
export function SettingRow({
  title, about, children,
}: { title: string; about?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-3">
      <div className="min-w-0 flex-1 basis-60">
        <p className="font-medium">{title}</p>
        {about && <div className="text-soft">{about}</div>}
      </div>
      {children}
    </div>
  );
}

export function Dialog({
  title, children, onClose, actions,
}: { title: string; children: ReactNode; onClose: () => void; actions: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref} aria-labelledby={id}
      onCancel={(e) => { e.preventDefault(); onClose(); }}
      className="m-auto w-[min(30rem,calc(100vw-2rem))] rounded-xl border-[1.5px] border-ink bg-panel p-5 text-ink"
    >
      <h2 id={id} className="text-lg">{title}</h2>
      <div className="mt-2 space-y-3">{children}</div>
      <div className="mt-5 flex flex-wrap justify-end gap-2">{actions}</div>
    </dialog>
  );
}

interface Question { title: string; body: ReactNode; yes: string; danger?: boolean }
interface Toast { id: number; text: string; bad?: boolean; action?: { label: string; run: () => void } }
interface Feedback {
  toast: (text: string, options?: Omit<Toast, "id" | "text">) => void;
  confirm: (q: Question) => Promise<boolean>;
}
const FeedbackContext = createContext<Feedback | null>(null);

export function useFeedback(): Feedback {
  const value = useContext(FeedbackContext);
  if (!value) throw new Error("useFeedback needs FeedbackProvider");
  return value;
}

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [question, setQuestion] = useState<(Question & { answer: (v: boolean) => void }) | null>(null);
  const next = useRef(1);

  const close = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const value = useMemo<Feedback>(
    () => ({
      toast: (text, options) => {
        const id = next.current++;
        setToasts((t) => [...t.slice(-2), { id, text, ...options }]);
        // Long enough to reach the button inside, and errors stay longer.
        setTimeout(() => close(id), options?.bad ? 12000 : 8000);
      },
      confirm: (q) => new Promise((answer) => setQuestion({ ...q, answer })),
    }),
    [close],
  );
  const reply = (v: boolean) => {
    question?.answer(v);
    setQuestion(null);
  };

  return (
    <FeedbackContext.Provider value={value}>
      {children}
      {question && (
        <Dialog
          title={question.title} onClose={() => reply(false)}
          actions={
            <>
              <button type="button" className="btn" onClick={() => reply(false)}>Cancel</button>
              <button type="button" className={`btn ${question.danger ? "btn-danger" : "btn-main"}`} onClick={() => reply(true)}>
                {question.yes}
              </button>
            </>
          }
        >
          {question.body}
        </Dialog>
      )}
      <div aria-live="polite" className="fixed right-4 bottom-4 z-50 flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2">
        {toasts.map((t) => (
          <div key={t.id} className="flex items-start gap-3 rounded-lg border-[1.5px] border-ink bg-panel p-3">
            {t.bad ? (
              <AlertTriangle size={18} className="mt-0.5 shrink-0 text-bad" aria-hidden />
            ) : (
              <Check size={18} className="mt-0.5 shrink-0 text-good" aria-hidden />
            )}
            <p className="min-w-0 flex-1 break-words">{t.text}</p>
            {t.action && (
              <button
                type="button" className="font-semibold underline"
                onClick={() => { t.action?.run(); close(t.id); }}
              >
                {t.action.label}
              </button>
            )}
            <button type="button" aria-label="Close message" onClick={() => close(t.id)}>
              <X size={16} aria-hidden />
            </button>
          </div>
        ))}
      </div>
    </FeedbackContext.Provider>
  );
}
