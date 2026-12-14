import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

interface UndoItem {
  id: number;
  message: string;
  onUndo: () => Promise<void>;
}

interface UndoContextValue {
  showUndo: (message: string, onUndo: () => Promise<void>) => void;
}

const UndoContext = createContext<UndoContextValue | null>(null);

export function UndoProvider({ children }: { children: ReactNode }) {
  const [item, setItem] = useState<UndoItem | null>(null);
  const [undoing, setUndoing] = useState(false);
  const timerRef = useRef<number | null>(null);

  const dismiss = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    setItem(null);
  }, []);

  const showUndo = useCallback(
    (message: string, onUndo: () => Promise<void>) => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
      const nextId = Date.now();
      setItem({ id: nextId, message, onUndo });
      timerRef.current = window.setTimeout(() => {
        setItem((curr) => (curr?.id === nextId ? null : curr));
      }, 10_000);
    },
    []
  );

  useEffect(() => dismiss, [dismiss]);

  async function handleUndo() {
    if (!item || undoing) return;
    setUndoing(true);
    try {
      await item.onUndo();
    } finally {
      setUndoing(false);
      dismiss();
    }
  }

  return (
    <UndoContext.Provider value={{ showUndo }}>
      {children}
      {item && (
        <div className="print:hidden fixed bottom-5 right-5 z-50 flex items-center gap-4 rounded-xl border border-stone-700 bg-stone-900 px-4 py-3 text-xs text-stone-100 shadow-lg">
          <span>{item.message}</span>
          <button
            type="button"
            disabled={undoing}
            onClick={() => void handleUndo()}
            className="font-semibold text-teal-300 underline-offset-4 hover:underline disabled:opacity-60"
          >
            {undoing ? "Reverting..." : "Undo"}
          </button>
          <button
            type="button"
            onClick={dismiss}
            className="text-stone-400 hover:text-white"
            aria-label="Dismiss notification"
          >
            Close
          </button>
        </div>
      )}
    </UndoContext.Provider>
  );
}

export function useUndo(): UndoContextValue {
  const ctx = useContext(UndoContext);
  if (!ctx) {
    throw new Error("useUndo must be used inside UndoProvider");
  }
  return ctx;
}
