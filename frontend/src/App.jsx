import { Routes, Route } from 'react-router-dom'
import Navbar from './components/Navbar'
import Footer from './components/Footer'
import Home from './pages/Home'
import Radar from './pages/Radar'
import Explorar, { ExploreRedirect } from './pages/Explorar'
import RepoDetail from './pages/RepoDetail'
import Search from './pages/Search'
import Signals from './pages/Signals'
import Status from './pages/Status'
import NotFound from './pages/NotFound'

export default function App() {
  return (
    <div className="min-h-screen flex flex-col bg-canvas text-luar">
      <Navbar />
      <main className="flex-1 w-full max-w-6xl mx-auto px-4 sm:px-8 py-8">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/radar" element={<Radar />} />
          <Route path="/explorar" element={<Explorar />} />
          {/* The full lists behind each section of the radar. */}
          <Route path="/signals" element={<Signals />} />
          <Route path="/repo/:id" element={<RepoDetail />} />
          <Route path="/search" element={<Search />} />
          <Route path="/status" element={<Status />} />
          {/* Old addresses, now tabs of Explorar. */}
          <Route path="/ranking/:language" element={<ExploreRedirect tab="ranking" />} />
          <Route path="/trending" element={<ExploreRedirect tab="trending" />} />
          <Route path="/reports" element={<ExploreRedirect tab="reports" />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
      <Footer />
    </div>
  )
}
