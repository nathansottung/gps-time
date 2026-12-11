import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import { StationProvider, createApi } from './api/station'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <StationProvider api={createApi()}>
      <App />
    </StationProvider>
  </React.StrictMode>,
)

if (import.meta.env.PROD && window.isSecureContext && 'serviceWorker' in navigator) {
  // The app still works if this browser disables service workers.
  void navigator.serviceWorker.register(new URL('./service-worker.js', document.baseURI)).catch(() => {})
}
