"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import {
  clearStoredTokens,
  getMe,
  getStoredTokens,
  loginDemo,
  loginUser,
  registerUser,
} from "@/lib/api";
import type { LoginPayload, Profile, RegisterPayload, User } from "@/types/tempo";

interface AuthContextValue {
  user: User | null;
  profile: Profile | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (payload: LoginPayload) => Promise<void>;
  loginAsDemo: (reset?: boolean) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  logout: () => void;
  setUserState: (user: User) => void;
  setProfileState: (profile: Profile) => void;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const refreshMe = useCallback(async () => {
    const tokens = getStoredTokens();
    if (!tokens) {
      setUser(null);
      setProfile(null);
      setIsLoading(false);
      return;
    }
    try {
      const me = await getMe();
      setUser(me.user);
      setProfile(me.profile);
    } catch {
      clearStoredTokens();
      setUser(null);
      setProfile(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshMe();
  }, [refreshMe]);

  const login = useCallback(async (payload: LoginPayload) => {
    const me = await loginUser(payload);
    setUser(me.user);
    setProfile(me.profile);
  }, []);

  const loginAsDemo = useCallback(async (reset = true) => {
    const res = await loginDemo(reset);
    setUser(res.user);
    setProfile(res.profile);
  }, []);

  const register = useCallback(async (payload: RegisterPayload) => {
    const res = await registerUser(payload);
    setUser(res.user);
    setProfile(res.profile);
  }, []);

  const logout = useCallback(() => {
    clearStoredTokens();
    setUser(null);
    setProfile(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        profile,
        isLoading,
        isAuthenticated: Boolean(user),
        login,
        loginAsDemo,
        register,
        logout,
        setUserState: setUser,
        setProfileState: setProfile,
        refreshMe,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
