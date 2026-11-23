import MonitoringApp from "../components/monitoring-app";
import { LandingSections } from "../components/landing-sections";

export default function Home() {
  return <MonitoringApp landing={<LandingSections />} />;
}
