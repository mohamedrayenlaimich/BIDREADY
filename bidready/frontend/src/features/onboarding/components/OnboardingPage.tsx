import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { Link, Navigate, useNavigate } from "react-router-dom";
import {
  getApiErrorMessage,
  getApiErrorStatus,
} from "../../../lib/api-client";
import { createOrganization, getCurrentOrganization } from "../../organizations/services/organizations";
import { useAuth } from "../../auth/services/AuthProvider";

const organizationSchema = z.object({
  name: z.string().trim().min(1, "Enter an organization name.").max(200),
  legal_identifier: z.string().trim().min(1, "Enter the legal or business identifier.").max(100),
  industry: z.string().trim().min(1, "Enter your industry.").max(150),
  address: z.string().trim().min(1, "Enter your business address.").max(1000),
  contact_email: z.email("Enter a valid contact email address."),
  phone_number: z.string().trim().min(1, "Enter a contact phone number.").max(50),
});

export function OnboardingPage() {
  const { session, signOut } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const organization = useQuery({
    queryKey: ["organization", "current"],
    queryFn: getCurrentOrganization,
    retry: false,
  });
  const [error, setError] = useState("");
  const createMutation = useMutation({
    mutationFn: createOrganization,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["organization", "current"] });
      navigate("/", { replace: true });
    },
    onError: (mutationError) => {
      setError(getApiErrorMessage(mutationError, "Could not create the organization."));
    },
  });

  useEffect(() => {
    if (organization.data) navigate("/", { replace: true });
  }, [navigate, organization.data]);

  if (!session) return <Navigate to="/login" replace />;
  if (organization.isPending) {
    return <div className="auth-loading" role="status">Checking your organization…</div>;
  }
  if (organization.isError && getApiErrorStatus(organization.error) !== 404) {
    return (
      <div className="auth-loading" role="alert">
        BidReady could not load your organization. Check the backend connection and try again.
      </div>
    );
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const formData = new FormData(event.currentTarget);
    const result = organizationSchema.safeParse({
      name: String(formData.get("name") ?? ""),
      legal_identifier: String(formData.get("legal_identifier") ?? ""),
      industry: String(formData.get("industry") ?? ""),
      address: String(formData.get("address") ?? ""),
      contact_email: String(formData.get("contact_email") ?? ""),
      phone_number: String(formData.get("phone_number") ?? ""),
    });
    if (!result.success) {
      setError(result.error.issues[0]?.message ?? "Enter a valid organization name.");
      return;
    }
    createMutation.mutate(result.data);
  }

  return (
    <main className="auth-page">
      <section className="auth-card onboarding-card">
        <Link className="brand auth-brand" to="/">
          <span className="brand-mark">B</span>
          <span>bidready</span>
        </Link>
        <p className="eyebrow">WORKSPACE SETUP</p>
        <h1>Create your organization</h1>
        <p className="auth-description">
          Add your company details to create a private workspace for your tenders and documents.
        </p>
        <form className="auth-form" onSubmit={submit}>
          <label>
            Company name
            <input
              name="name"
              autoComplete="organization"
              required
              maxLength={200}
              placeholder="Your company or team"
            />
          </label>
          <label>
            Legal or business identifier
            <input name="legal_identifier" required maxLength={100} />
          </label>
          <label>
            Industry
            <input name="industry" required maxLength={150} />
          </label>
          <label>
            Business address
            <input name="address" autoComplete="street-address" required maxLength={1000} />
          </label>
          <label>
            Contact email
            <input
              name="contact_email"
              type="email"
              autoComplete="email"
              required
              maxLength={320}
            />
          </label>
          <label>
            Phone number
            <input name="phone_number" type="tel" autoComplete="tel" required maxLength={50} />
          </label>
          {error && <div className="form-message error" role="alert">{error}</div>}
          <button
            className="primary-button auth-submit"
            type="submit"
            disabled={createMutation.isPending}
          >
            {createMutation.isPending ? "Creating…" : "Create workspace"}
          </button>
        </form>
        <button
          className="auth-signout"
          type="button"
          onClick={async () => {
            try {
              await signOut();
            } catch (signOutError) {
              setError(
                signOutError instanceof Error
                  ? signOutError.message
                  : "Could not sign out.",
              );
            }
          }}
        >
          Sign out
        </button>
      </section>
    </main>
  );
}
