import { useState, type FormEvent } from "react";
import { z } from "zod";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { getApiErrorMessage } from "../../../lib/api-client";
import { useAuth } from "../services/AuthProvider";

interface AuthPageProps {
  mode: "login" | "register";
}

const loginSchema = z.object({
  email: z.email(),
  password: z.string().min(8),
});

const registerSchema = loginSchema.extend({
  fullName: z.string().trim().min(1, "Enter your name.").max(200),
});

export function AuthPage({ mode }: AuthPageProps) {
  const { session, isLoading, isConfigured, signIn, signUp } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const registering = mode === "register";

  if (!isLoading && session) return <Navigate to="/" replace />;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setNotice("");
    const formData = new FormData(event.currentTarget);
    let email: string;
    let password: string;
    let fullName = "";
    if (registering) {
      const result = registerSchema.safeParse({
        fullName: String(formData.get("fullName") ?? ""),
        email: String(formData.get("email") ?? ""),
        password: String(formData.get("password") ?? ""),
      });
      if (!result.success) {
        setError(result.error.issues[0]?.message ?? "Check the form fields and try again.");
        return;
      }
      email = result.data.email;
      password = result.data.password;
      fullName = result.data.fullName;
    } else {
      const result = loginSchema.safeParse({
        email: String(formData.get("email") ?? ""),
        password: String(formData.get("password") ?? ""),
      });
      if (!result.success) {
        setError(result.error.issues[0]?.message ?? "Check the form fields and try again.");
        return;
      }
      email = result.data.email;
      password = result.data.password;
    }

    setIsSubmitting(true);
    try {
      if (registering) {
        const hasSession = await signUp(
          email,
          password,
          fullName,
        );
        if (hasSession) {
          navigate("/onboarding", { replace: true });
        } else {
          setNotice("Check your email to confirm your account, then sign in.");
        }
      } else {
        await signIn(email, password);
        navigate("/onboarding", { replace: true });
      }
    } catch (submitError) {
      setError(getApiErrorMessage(submitError, "Authentication failed. Please try again."));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-card">
        <Link className="brand auth-brand" to="/">
          <span className="brand-mark">B</span>
          <span>bidready</span>
        </Link>
        <p className="eyebrow">{registering ? "GET STARTED" : "WELCOME BACK"}</p>
        <h1>{registering ? "Create your account" : "Sign in to BidReady"}</h1>
        <p className="auth-description">
          {registering
            ? "Create a secure account to set up your procurement workspace."
            : "Use your BidReady account to continue to your workspace."}
        </p>

        {!isConfigured && (
          <div className="form-message error" role="alert">
            Authentication is not configured. Set VITE_SUPABASE_URL and
            VITE_SUPABASE_ANON_KEY in frontend/.env.local.
          </div>
        )}
        {error && <div className="form-message error" role="alert">{error}</div>}
        {notice && <div className="form-message success" role="status">{notice}</div>}

        <form className="auth-form" onSubmit={(event) => void submit(event)}>
          {registering && (
            <label>
              Full name
              <input name="fullName" autoComplete="name" required maxLength={200} />
            </label>
          )}
          <label>
            Email
            <input
              name="email"
              type="email"
              autoComplete="email"
              required
              maxLength={320}
            />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete={registering ? "new-password" : "current-password"}
              required
              minLength={8}
            />
          </label>
          <button
            className="primary-button auth-submit"
            type="submit"
            disabled={!isConfigured || isSubmitting}
          >
            {isSubmitting
              ? "Please wait…"
              : registering
                ? "Create account"
                : "Sign in"}
          </button>
        </form>

        <p className="auth-switch">
          {registering ? "Already have an account?" : "New to BidReady?"}{" "}
          <Link to={registering ? "/login" : "/register"}>
            {registering ? "Sign in" : "Create an account"}
          </Link>
        </p>
      </section>
    </main>
  );
}
