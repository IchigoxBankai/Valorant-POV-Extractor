import React, { useState } from "react";
import { Layout } from "./components/Layout";
import { DashboardView } from "./components/DashboardView";
import { NewAnalysisView } from "./components/NewAnalysisView";
import { ClipLibraryView } from "./components/ClipLibraryView";
import { ProjectsView } from "./components/ProjectsView";
import { SettingsView } from "./components/SettingsView";
import { FeedbackProvider } from "./components/FeedbackUI";
import type { MatchInfo, NavSection } from "./types";

export default function App() {
  const [activeNav, setActiveNav] = useState<NavSection>("dashboard");
  const [activeMatchId, setActiveMatchId] = useState<string | null>(null);
  const [activeMatchLabel, setActiveMatchLabel] = useState<string | null>(null);

  const openMatchAnalysis = (matchId: string) => {
    setActiveMatchId(matchId);
    setActiveNav("analysis");
  };

  const openMatchClips = (matchId: string) => {
    setActiveMatchId(matchId);
    setActiveNav("clips");
  };

  const startFreshAnalysis = () => {
    setActiveMatchId(null);
    setActiveMatchLabel(null);
    setActiveNav("analysis");
  };

  const handleMatchChanged = (match: MatchInfo | null) => {
    if (!match) {
      setActiveMatchId(null);
      setActiveMatchLabel(null);
    } else {
      setActiveMatchId(match.id);
      setActiveMatchLabel(match.project_name || match.filename);
    }
  };

  return (
    <FeedbackProvider>
      <Layout
        activeNav={activeNav}
        onNavigate={setActiveNav}
        activeMatchLabel={activeMatchLabel}
      >
        {activeNav === "dashboard" && (
          <DashboardView
            onNewAnalysis={startFreshAnalysis}
            onOpenMatchAnalysis={openMatchAnalysis}
            onOpenMatchClips={openMatchClips}
          />
        )}

        {activeNav === "analysis" && (
          <NewAnalysisView
            activeMatchId={activeMatchId}
            onMatchChanged={handleMatchChanged}
            onGoToClips={openMatchClips}
          />
        )}

        {activeNav === "clips" && <ClipLibraryView initialMatchId={activeMatchId} />}

        {activeNav === "projects" && (
          <ProjectsView
            onOpenMatchAnalysis={openMatchAnalysis}
            onOpenMatchClips={openMatchClips}
          />
        )}

        {activeNav === "settings" && <SettingsView />}
      </Layout>
    </FeedbackProvider>
  );
}
