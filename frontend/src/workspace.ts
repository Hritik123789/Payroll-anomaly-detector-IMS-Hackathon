import { createContext, useContext } from 'react';
import type { Run, Session } from './types';

export type Workspace = {
  user: Session; runs: Run[]; active?: Run; selectRun: (id: string) => void;
  flash: (message: string) => void; theme: string; toggleTheme: () => void; demo: boolean;
};
export const WorkspaceContext = createContext<Workspace | null>(null);
export function useWorkspace() {
  const context = useContext(WorkspaceContext);
  if (!context) throw new Error('Workspace is unavailable');
  return context;
}
