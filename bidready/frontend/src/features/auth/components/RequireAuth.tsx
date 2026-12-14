import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Navigate, Outlet } from "react-router-dom";
import { getApiErrorStatus } from "../../../lib/api-client";
import { getCurrentUser } from "../services/auth";
import { useAuth } from "../services/AuthProvider";

export function RequireAuth() {
  const { session, isLoading, signOut } = useAuth();
  const profile = useQuery({
    queryKey: ["auth", "me", session?.user.id],
    queryFn: getCurrentUser,
    enabled: Boolean(session) && !isLoading,
    retry: false,
  });

  useEffect(() => {
    if (getApiErrorStatus(profile.error) === 401) {
      void signOut().catch((error: unknown) => {
        console.error("Could not clear the expired Supabase session.", error);
      });
    }
  }, [profile.error, signOut]);

  if (isLoading || (session && profile.isPending)) {
    return <div className="auth-loading" role="status">Restoring your secure session…</div>;
  }
  if (!session) return <Navigate to="/login" replace />;
  if (profile.isError) {
    const status = getApiErrorStatus(profile.error);
    if (status === 401) return <Navigate to="/login" replace />;
    return (
      <div className="auth-loading" role="alert">
        BidReady could not verify your session with the API. Check the backend connection and try again.
      </div>
    );
  }
  return <Outlet />;
}
