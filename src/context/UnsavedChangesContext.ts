import { createContext } from "react";

export const UnsavedChangesContext = createContext<{
  report: (hasChanges: boolean) => void;
  confirmDiscard: () => boolean;
} | null>(null);
