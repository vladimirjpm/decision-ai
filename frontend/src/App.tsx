import { BrowserRouter, Route, Routes } from "react-router-dom";
import LandingPage from "./pages/LandingPage";
import WorkspacePage from "./pages/WorkspacePage";
import DecisionDiffPage from "./pages/DecisionDiffPage";
import ReproducibilityPage from "./pages/ReproducibilityPage";
import GuidedCasePage from "./pages/GuidedCasePage";
import RegressionLabPage from "./pages/RegressionLabPage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/lab" element={<RegressionLabPage />} />
        <Route path="/reproducibility/:caseId" element={<ReproducibilityPage />} />
        <Route path="/case/:caseId/guided" element={<GuidedCasePage />} />
        <Route path="/case/:caseId" element={<WorkspacePage />} />
        <Route path="/case/:caseId/branch/:branchId" element={<WorkspacePage />} />
        <Route path="/case/:caseId/diff/:branchId" element={<DecisionDiffPage />} />
      </Routes>
    </BrowserRouter>
  );
}
