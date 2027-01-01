import { inDesktop, pickFolder } from "@/lib/desktop";
import { useFeedback } from "./ui";

/** A folder path that can be typed, or picked when the desktop app is running. */
export function FolderInput({
  value, onChange, label, placeholder, id,
}: { value: string; onChange: (v: string) => void; label: string; placeholder?: string; id?: string }) {
  const { toast } = useFeedback();
  const browse = async () => {
    try {
      const picked = await pickFolder(value);
      if (picked) onChange(picked);
    } catch (e) {
      toast(`The folder picker didn’t open: ${e}`, { bad: true });
    }
  };
  return (
    <div className="flex min-w-0 flex-1 gap-2">
      <input
        id={id} className="field min-w-0 flex-1" aria-label={label} value={value} spellCheck={false}
        placeholder={placeholder ?? "~/Documents/…"} onChange={(e) => onChange(e.target.value)}
      />
      {inDesktop && (
        <button type="button" className="btn" onClick={() => void browse()} aria-label={`Browse: ${label}`}>
          Browse
        </button>
      )}
    </div>
  );
}
