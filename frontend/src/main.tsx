import { StrictMode, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { HashRouter } from 'react-router-dom'
import '@fontsource-variable/manrope'
import '@fontsource/ibm-plex-mono/latin-400.css'
import '@fontsource/ibm-plex-mono/latin-500.css'
import { App } from './ui/shell'
import { liveStore } from './live/store'
import './ui/styles.css'

const queryClient = new QueryClient({ defaultOptions: { queries: {
  staleTime: 30_000, gcTime: 60_000, retry: false, refetchOnWindowFocus: false,
} } })

function Root() {
  useEffect(() => {
    liveStore.start()
    return () => liveStore.stop()
  }, [])
  return <QueryClientProvider client={queryClient}><HashRouter><App /></HashRouter></QueryClientProvider>
}

createRoot(document.getElementById('root')!).render(<StrictMode><Root /></StrictMode>)
