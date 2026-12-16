import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { useState } from 'react'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import Charts from './pages/Charts'
import Screener from './pages/Screener'
import Signals from './pages/Signals'
import Portfolio from './pages/Portfolio'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="charts/:ticker" element={<Charts />} />
          <Route path="charts" element={<Navigate to="/charts/AAPL" replace />} />
          <Route path="screener" element={<Screener />} />
          <Route path="signals" element={<Signals />} />
          <Route path="portfolio" element={<Portfolio />} />
          <Route path="watchlist" element={<Dashboard />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App