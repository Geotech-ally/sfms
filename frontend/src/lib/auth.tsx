import { useQuery, useQueryClient } from "@tanstack/react-query";
import React, { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";

import {
  apiFetch,
  getAccessToken,
  getAccessTokenChangeEvent,
  getActiveSchoolId,
  refreshAccessToken,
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
  role_name: string;
  additional_roles: Array<{ code: string; name: string }>;
  dashboard_key: string;
  permissions: string[];
  is_default: boolean;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  phone_number: string;
  is_platform_admin: boolean;
  platform_permissions: string[];
  memberships: MembershipSummary[];
}

type SessionState = "loading" | "authenticated" | "unauthenticated" | "error";

interface AuthContextValue {
  user: UserProfile | null;
  isLoading: boolean;
  sessionState: SessionState;
  authError: string | null;
  activeSchoolId: string | null;
  activeMembership: MembershipSummary | null;
  platformPermissions: string[];
  selectSchool: (schoolId: string) => Promise<void>;
  hasPermission: (permission: string) => boolean;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [sessionReady, setSessionReady] = useState(false);
  const [bootstrapError, setBootstrapError] = useState<string | null>(null);
  const [hasToken, setHasToken] = useState(Boolean(getAccessToken()));
  const hasTokenRef = useRef(Boolean(getAccessToken()));
  const [activeSchoolId, setActiveSchoolIdState] = useState(getActiveSchoolId());

  useEffect(() => {
    const handleTokenChange = () => {
      const nextHasToken = Boolean(getAccessToken());
      if (nextHasToken !== hasTokenRef.current) queryClient.clear();
      hasTokenRef.current = nextHasToken;
      setHasToken(nextHasToken);
    };
    window.addEventListener(getAccessTokenChangeEvent(), handleTokenChange);
    refreshAccessToken()
      .catch((error: Error) => setBootstrapError(error.message))
      .finally(() => setSessionReady(true));
    return () => {
      window.removeEventListener(getAccessTokenChangeEvent(), handleTokenChange);
    };
  }, []);

  const {
    data: user = null,
    isLoading: profileLoading,
    error: profileError,
  } = useQuery<UserProfile>({
    queryKey: ["auth", "me"],
    queryFn: () => apiFetch<UserProfile>("/accounts/me/"),
    enabled: sessionReady && hasToken,
    retry: false,
  });

  const activeMembership =
    user?.memberships.find((membership) => membership.school_id === activeSchoolId) || null;

  useEffect(() => {
    if (!user) return;
    const selectedIsValid = user.memberships.some(
      (membership) => membership.school_id === activeSchoolId,
    );
    if (selectedIsValid) return;

    const defaultMembership =
      user.memberships.find((membership) => membership.is_default) || user.memberships[0];
    if (!defaultMembership) {
      setActiveSchoolId(null);
      setActiveSchoolIdState(null);
      return;
    }

    apiFetch("/accounts/select-school/", {
      method: "POST",
      body: JSON.stringify({ school_id: defaultMembership.school_id }),
    }).then(() => {
      setActiveSchoolId(defaultMembership.school_id);
      setActiveSchoolIdState(defaultMembership.school_id);
    }).catch(() => {
      setActiveSchoolId(null);
      setActiveSchoolIdState(null);
      setBootstrapError("Unable to activate your selected school membership.");
    });
  }, [user, activeSchoolId]);

  useEffect(() => {
    if (profileError && (profileError as { status?: number }).status === 401) {
      setAccessToken(null);
    }
  }, [profileError]);

  const selectSchool = async (schoolId: string) => {
    if (!user?.memberships.some((membership) => membership.school_id === schoolId)) {
      throw new Error("No active membership exists for the selected school.");
    }
    await apiFetch("/accounts/select-school/", {
      method: "POST",
      body: JSON.stringify({ school_id: schoolId }),
    });
    setActiveSchoolId(schoolId);
    setActiveSchoolIdState(schoolId);
    await queryClient.invalidateQueries();
  };

  const logout = async () => {
    await apiFetch("/auth/logout/", { method: "POST", body: "{}" });
    setAccessToken(null);
    setActiveSchoolId(null);
    setActiveSchoolIdState(null);
    queryClient.clear();
    window.location.href = "/login";
  };

  const hasPermission = (permission: string) =>
    Boolean(activeMembership?.permissions.includes(permission));

  const profileStatus = (profileError as { status?: number } | null)?.status;
  const authError =
    bootstrapError ||
    (profileError && profileStatus !== 401
      ? "Unable to retrieve your account. Check your connection and try again."
      : null);
  const sessionState: SessionState = !sessionReady
    ? "loading"
    : authError
      ? "error"
    : hasToken && !profileLoading && user
      ? "authenticated"
      : hasToken && profileLoading
        ? "loading"
        : "unauthenticated";
  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading: sessionState === "loading",
      sessionState,
      authError,
      activeSchoolId,
      activeMembership,
      platformPermissions: user?.platform_permissions || [],
      selectSchool,
      hasPermission,
      logout,
    }),
    [user, sessionState, authError, activeSchoolId, activeMembership],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
