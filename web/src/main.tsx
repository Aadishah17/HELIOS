import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ErrorBoundary } from './ui'
import App from './App'
import { registerShell, restoreDemo, watchConnection } from './offline'
import './styles.css'
import './styles/responsive.css'

const client = new QueryClient({
  defaultOptions: {
    queries: { refetchOnWindowFocus: false, retry: false, staleTime: 60000, gcTime: 180000 },
  },
})
function render() {
  createRoot(document.getElementById('root')!).render(
    <ErrorBoundary>
      <QueryClientProvider client={client}>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </QueryClientProvider>
    </ErrorBoundary>,
  )
}
registerShell()
onlineManager.setEventListener(watchConnection)
if (onlineManager.isOnline()) render()
else
  void restoreDemo(client)
    .then((restored) => {
      // Mark restored data stale before mounting so it refreshes on reconnect,
      // even if the network came back while the cache was being read.
      if (restored) return client.invalidateQueries({ refetchType: 'none' })
    })
    .catch(() => client.clear())
    .finally(render)
