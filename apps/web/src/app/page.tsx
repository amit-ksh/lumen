import MonitoringApp from "../components/monitoring-app";
import { LandingFooter, LandingSections } from "../components/landing-sections";

export default function Home() {
  return (
    <MonitoringApp landing={<LandingSections />} footer={<LandingFooter />} />
  );
}
