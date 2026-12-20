import { createContext, useContext, useMemo, useState } from "react";
import type { MeterId } from "../lib/api";

interface SourceContextValue {
  meterId: MeterId;
  setMeterId: (meter: MeterId) => void;
}

const SourceContext = createContext<SourceContextValue | null>(null);

export function SourceProvider({ children }: { children: React.ReactNode }) {
  const [meterId, setMeterId] = useState<MeterId>("MH01");
  const value = useMemo(() => ({ meterId, setMeterId }), [meterId]);
  return <SourceContext.Provider value={value}>{children}</SourceContext.Provider>;
}

export function useSource(): SourceContextValue {
  const context = useContext(SourceContext);
  if (!context) throw new Error("useSource must be used within SourceProvider");
  return context;
}
