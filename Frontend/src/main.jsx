import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import App from './App.jsx'
import { installAuthFetch } from './auth.js'

installAuthFetch()   // every backend request carries the login token

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)