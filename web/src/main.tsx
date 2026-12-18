import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ErrorBoundary } from './ui'
import App from './App'
import { registerShell, restoreDemo } from './offline'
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
if (navigator.onLine) render()
else
  void restoreDemo(client)
    .then((restored) => {
      if (restored)
        window.addEventListener('online', () => void client.invalidateQueries(), { once: true })
    })
    .catch(() => client.clear())
    .finally(render)
