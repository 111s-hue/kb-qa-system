import { createContext, useContext } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type { User } from "./types";

interface AuthValue { user?: User; loading: boolean; refresh: () => Promise<unknown> }
const AuthContext = createContext<AuthValue>({ loading: true, refresh: async () => undefined });

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const query = useQuery({
    queryKey: ["me"],
    queryFn: () => api<User>("/api/auth/me"),
    retry: false,
  });
  return <AuthContext.Provider value={{ user: query.data, loading: query.isLoading, refresh: query.refetch }}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);
