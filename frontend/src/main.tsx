import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import { AuthProvider, RouterProvider, ToastProvider, BlocksProvider } from './state'
import './styles.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ToastProvider>
      <AuthProvider>
        <BlocksProvider>
          <RouterProvider>
            <App />
          </RouterProvider>
        </BlocksProvider>
      </AuthProvider>
    </ToastProvider>
  </React.StrictMode>,
)
