import { getSupabaseClient } from "./supabase";

let currentAccessToken: string | null = null;
let tokenRevision = 0;
let authInitializationPromise: Promise<void> | null = null;
let resolveAuthInitialization: (() => void) | null = null;
let sessionLookup: Promise<string | null> | null = null;
let sessionRefresh: Promise<string | null> | null = null;

function createAuthInitialization(): void {
  authInitializationPromise = new Promise<void>((resolve) => {
    resolveAuthInitialization = resolve;
  });
}

createAuthInitialization();

export function beginAuthInitialization(): () => void {
  if (!authInitializationPromise) createAuthInitialization();
  const initialization = authInitializationPromise;
  const resolve = resolveAuthInitialization;
  let completed = false;

  return () => {
    if (completed) return;
    completed = true;
    resolve?.();
    if (authInitializationPromise === initialization) {
      authInitializationPromise = null;
      resolveAuthInitialization = null;
    }
  };
}

export function setAccessToken(token: string | null): void {
  currentAccessToken = token;
  tokenRevision += 1;
}

async function waitForAuthInitialization(): Promise<void> {
  await authInitializationPromise;
}

async function refreshSessionAccessToken(): Promise<string | null> {
  if (!sessionRefresh) {
    const revisionAtStart = tokenRevision;
    sessionRefresh = (async () => {
      const client = await getSupabaseClient();
      if (!client) return null;
      const { data, error } = await client.auth.refreshSession();
      if (error) throw new Error("Could not refresh the Supabase session.");
      if (tokenRevision !== revisionAtStart) return currentAccessToken;
      const token = data.session?.access_token ?? null;
      setAccessToken(token);
      return token;
    })();
  }

  const pendingRefresh = sessionRefresh;
  try {
    return await pendingRefresh;
  } finally {
    if (sessionRefresh === pendingRefresh) sessionRefresh = null;
  }
}

async function readCurrentAccessToken(): Promise<string | null> {
  const client = await getSupabaseClient();
  if (!client) return currentAccessToken;

  const revisionAtStart = tokenRevision;
  const { data, error } = await client.auth.getSession();
  if (error) throw new Error("Could not retrieve the Supabase session.");
  if (tokenRevision !== revisionAtStart) return currentAccessToken;

  const session = data.session;
  if (!session) {
    setAccessToken(null);
    return null;
  }

  const refreshBeforeSeconds = 30;
  if (
    typeof session.expires_at === "number"
    && session.expires_at <= Date.now() / 1000 + refreshBeforeSeconds
  ) {
    return refreshSessionAccessToken();
  }

  setAccessToken(session.access_token);
  return session.access_token;
}

export async function getAccessToken(): Promise<string | null> {
  await waitForAuthInitialization();
  if (!sessionLookup) sessionLookup = readCurrentAccessToken();

  const pendingLookup = sessionLookup;
  try {
    return await pendingLookup;
  } finally {
    if (sessionLookup === pendingLookup) sessionLookup = null;
  }
}

export async function refreshAccessToken(): Promise<string | null> {
  await waitForAuthInitialization();
  return refreshSessionAccessToken();
}
