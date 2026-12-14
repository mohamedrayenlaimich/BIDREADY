import { ArrowUpRight, Sparkles } from "lucide-react";

interface FeaturePageProps {
  title: string;
}

export function FeaturePage({ title }: FeaturePageProps) {
  return (
    <section className="page-wrap">
      <div className="page-heading">
        <div>
          <p className="eyebrow">WORKSPACE</p>
          <h1>{title}</h1>
          <p className="page-description">
            Your procurement workspace is ready to grow.
          </p>
        </div>
      </div>
      <div className="empty-panel">
        <span className="empty-icon"><Sparkles size={22} /></span>
        <h2>{title} tools are coming next</h2>
        <p>
          This foundation is in place. The next development phase will connect
          this area to secure organization data and real workflows.
        </p>
        <a className="text-link" href="/">
          Return to overview <ArrowUpRight size={15} />
        </a>
      </div>
    </section>
  );
}
