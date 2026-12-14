import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type PropsWithChildren,
} from "react";
import type { Session } from "@supabase/supabase-js";
import { getSupabaseClient, isSupabaseConfigured } from "../../../lib/supabase";
import {
  beginAuthInitialization,
  setAccessToken,
} from "../../../lib/auth-token";

interface AuthContextValue {
  session: Session | null;
  isLoading: boolean;
  isConfigured: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string, fullName: string) => Promise<boolean>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: PropsWithChildren) {
  const [session, setSession] = useState<Session | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let active = true;
    let authEventVersion = 0;
    let unsubscribe: (() => void) | undefined;
    const completeInitialization = beginAuthInitialization();

    void (async () => {
      try {
        const client = await getSupabaseClient();
        if (!active) return;
        if (!client) {
          setAccessToken(null);
          setSession(null);
          return;
        }

        const { data: subscription } = client.auth.onAuthStateChange(
          (_event, currentSession) => {
            if (!active) return;
            authEventVersion += 1;
            setAccessToken(currentSession?.access_token ?? null);
            setSession(currentSession);
          },
        );
        unsubscribe = () => subscription.subscription.unsubscribe();

        const versionBeforeRestore = authEventVersion;
        const { data, error } = await client.auth.getSession();
        if (!active) return;
        if (error) {
          console.error("Could not restore the Supabase session.");
          if (authEventVersion === versionBeforeRestore) {
            setAccessToken(null);
            setSession(null);
          }
        } else if (authEventVersion === versionBeforeRestore) {
          setAccessToken(data.session?.access_token ?? null);
          setSession(data.session);
        }
      } catch {
        if (active) {
          console.error("Could not initialize Supabase authentication.");
          setAccessToken(null);
          setSession(null);
        }
      } finally {
        completeInitialization();
        if (active) setIsLoading(false);
      }
    })();

    return () => {
      active = false;
      unsubscribe?.();
      completeInitialization();
    };
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      isLoading,
      isConfigured: isSupabaseConfigured,
      async signIn(email, password) {
        const client = await getSupabaseClient();
        if (!client) throw new Error("Supabase authentication is not configured.");
        const { data, error } = await client.auth.signInWithPassword({ email, password });
        if (error) throw error;
        setAccessToken(data.session.access_token);
        setSession(data.session);
      },
      async signUp(email, password, fullName) {
        const client = await getSupabaseClient();
        if (!client) throw new Error("Supabase authentication is not configured.");
        const { data, error } = await client.auth.signUp({
          email,
          password,
          options: { data: { full_name: fullName } },
        });
        if (error) throw error;
        setAccessToken(data.session?.access_token ?? null);
        setSession(data.session);
        return data.session !== null;
      },
      async signOut() {
        const client = await getSupabaseClient();
        if (!client) return;
        const { error } = await client.auth.signOut();
        if (error) throw error;
        setAccessToken(null);
        setSession(null);
      },
    }),
    [isLoading, session],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider.");
  return context;
}
