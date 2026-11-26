import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { ArenaPage } from './pages/ArenaPage';
import { HostCreatePage } from './pages/HostCreatePage';
import { HostDashboardPage } from './pages/HostDashboardPage';
import { JoinRoomPage } from './pages/JoinRoomPage';
import { LandingPage } from './pages/LandingPage';
import { PlayerGamePage } from './pages/PlayerGamePage';
import { ResultsPage } from './pages/ResultsPage';

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/host" element={<HostCreatePage />} />
        <Route path="/host/:roomId" element={<HostDashboardPage />} />
        <Route path="/join/:roomId" element={<JoinRoomPage />} />
        <Route path="/player/:roomId" element={<PlayerGamePage />} />
        <Route path="/arena/:roomId" element={<ArenaPage />} />
        <Route path="/results/:roomId" element={<ResultsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
