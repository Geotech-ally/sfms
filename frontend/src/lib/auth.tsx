import { useQuery, useQueryClient } from "@tanstack/react-query";
import React, { createContext, useContext, useEffect } from "react";

import {
  apiFetch,
  getAccessToken,
  getActiveSchoolId,
  setAccessToken,
  setActiveSchoolId,
} from "./api";

export interface MembershipSummary {
  id: string;
  school_id: string;
  school_name: string;
  school_code: string;
  school_status: string;
  role: string;
  is_default: boolean;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  phone_number: string;
  is_platform_admin: boolean;
  memberships: MembershipSummary[];
}

interface AuthContextValue {
  user: UserProfile | null;
  isLoading: boolean;
  activeSchoolId: string | null;
  activeMembership: MembershipSummary | null;
  selectSchool: (schoolId: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const hasToken = Boolean(getAccessToken());

  const { data: user = null, isLoading } = useQuery<UserProfile>({
    queryKey: ["auth", "me"],
    queryFn: () => apiFetch<UserProfile>("/accounts/me/"),
    enabled: hasToken,
    retry: false,
  });

  const activeSchoolId = getActiveSchoolId();

  useEffect(() => {
    if (user && user.memberships.length > 0 && !activeSchoolId) {
      const def = user.memberships.find((m) => m.is_default) || user.memberships[0];
      setActiveSchoolId(def.school_id);
      queryClient.invalidateQueries();
    }
  }, [user, activeSchoolId, queryClient]);

  const activeMembership =
    user?.memberships.find((m) => m.school_id === activeSchoolId) || null;

  const selectSchool = (schoolId: string) => {
    setActiveSchoolId(schoolId);
    queryClient.invalidateQueries();
  };

  const logout = () => {
    setAccessToken(null);
    setActiveSchoolId(null);
    queryClient.clear();
    window.location.href = "/login";
  };

  return (
    <AuthContext.Provider
      value={{ user, isLoading, activeSchoolId, activeMembership, selectSchool, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
