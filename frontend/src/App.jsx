import React, { useEffect, useState } from 'react';
import { tryRestoreSession, logout, isDemoMode } from './api';
import { canAccessScreen } from './permissions';
import AppLayout from './components/AppLayout';
import LoginPage from './pages/LoginPage';
import ChatWorkspace from './pages/ChatWorkspace';
import DocumentLibrary from './pages/DocumentLibrary';
import DataSourcesPage from './pages/DataSourcesPage';
import WidgetStudioPage from './pages/WidgetStudioPage';
import EvaluationsPage from './pages/EvaluationsPage';
import GovernancePage from './pages/GovernancePage';
import ForcePasswordChange from './components/ForcePasswordChange';

export default function App() {
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(true);
  const [activeScreen, setActiveScreen] = useState('chat');
  const [demo, setDemo] = useState(false);

  useEffect(() => {
    tryRestoreSession()
      .then((res) => {
        if (res && res.user) {
          setUser(res.user);
          setDemo(isDemoMode());
        }
      })
      .finally(() => setBooting(false));
  }, []);

  const handleAuthenticated = (authedUser, isDemo) => {
    setUser(authedUser);
    setDemo(Boolean(isDemo));
    setActiveScreen('chat');
  };

  const handleLogout = async () => {
    await logout();
    setUser(null);
    setDemo(false);
    setActiveScreen('chat');
  };

  const handleNavigate = (screenId) => {
    if (canAccessScreen(user, screenId)) {
      setActiveScreen(screenId);
    }
  };

  if (booting) {
    return (
      <div className="flex h-screen w-screen items-center justify-center bg-[#F8FAFC] font-mono text-[13px] text-[#64748B]">
        Initializing NexusIQ Control Plane...
      </div>
    );
  }

  if (!user) {
    return <LoginPage onAuthenticated={handleAuthenticated} />;
  }

  if (user.must_change_password && !demo) {
    return (
      <ForcePasswordChange
        user={user}
        onComplete={(updatedUser) => setUser(updatedUser)}
        onLogout={handleLogout}
      />
    );
  }

  return (
    <AppLayout
      user={user}
      activeScreen={activeScreen}
      onNavigate={handleNavigate}
      onLogout={handleLogout}
      demoMode={demo}
    >
      {activeScreen === 'chat' && (
        <ChatWorkspace user={user} onNavigate={handleNavigate} />
      )}
      {activeScreen === 'documents' && <DocumentLibrary />}
      {activeScreen === 'sources' && <DataSourcesPage />}
      {activeScreen === 'widget' && <WidgetStudioPage user={user} />}
      {activeScreen === 'evaluations' && <EvaluationsPage />}
      {activeScreen === 'governance' && <GovernancePage user={user} />}
    </AppLayout>
  );
}
