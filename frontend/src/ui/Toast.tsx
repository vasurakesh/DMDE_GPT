import { Toast } from "radix-ui";
import { createContext, type ReactNode, useCallback, useContext, useState } from "react";

interface Item {
  id: number;
  text: string;
  failed: boolean;
}

const ToastContext = createContext<(text: string, failed?: boolean) => void>(() => {});

export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Item[]>([]);
  const show = useCallback((text: string, failed = false) => {
    setItems((old) => [...old.slice(-2), { id: Date.now() + Math.random(), text, failed }]);
  }, []);
  return (
    <ToastContext value={show}>
      <Toast.Provider duration={5000}>
        {children}
        {items.map((item) => (
          <Toast.Root
            key={item.id}
            onOpenChange={(open) => !open && setItems((old) => old.filter((i) => i.id !== item.id))}
            className={`rounded-lg border px-4 py-3 shadow-lg ${item.failed ? "bg-danger-soft text-danger" : "bg-raised"}`}
          >
            <Toast.Description>{item.text}</Toast.Description>
          </Toast.Root>
        ))}
        <Toast.Viewport className="fixed right-4 bottom-4 z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2 outline-none" />
      </Toast.Provider>
    </ToastContext>
  );
}
