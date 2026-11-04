import Link from "next/link";
import { HugeiconsIcon } from "@hugeicons/react";
import { Shield01Icon, ArrowRight01Icon } from "@hugeicons/core-free-icons";

export default function Home() {
  return (
    <main className="bootstrap">
      <div className="brand-icon">
        <HugeiconsIcon icon={Shield01Icon} size={44} aria-hidden="true" />
      </div>
      <h1>MediGuard</h1>
      <p>Agentless network monitoring. Evidence for human investigation.</p>
      <div className="notice">
        Development environment · synthetic data only
      </div>
      <h2>The foundation is taking shape.</h2>
      <p>
        The web and API environment is prepared. Authentication, ingestion,
        detection and analyst workflows follow the reviewed implementation
        roadmap.
      </p>
      <Link className="primary-link" href="/prototype.html">
        Explore the dashboard design{" "}
        <HugeiconsIcon icon={ArrowRight01Icon} size={22} aria-hidden="true" />
      </Link>
      <p className="small">
        The prototype uses illustrative fixtures. It does not connect to a
        sensor or establish device security or clinical condition.
      </p>
    </main>
  );
}
