import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import {defineConfig} from 'vite'
import {existsSync, readFileSync} from 'node:fs'

// Only these small, public fixtures are bundled. A standalone frontend can still
// build without a backend checkout, in which case the sample picker is omitted.
const samples = ['adam', 'focal_loss', 'attention'].flatMap(id => {
  const file = new URL(`../windows-native/backend/benchmarks/papers/${id}.pdf`, import.meta.url)
  return existsSync(file) ? [{id, bytes:readFileSync(file).toString('base64')}] : []
})

export default defineConfig({
  define: {__SAMPLE_PAPERS__: JSON.stringify(samples)},
  plugins: [react(), tailwindcss()],
  resolve: {dedupe: ['react', 'react-dom']},
  server: {host: 'localhost', port: 5173, strictPort: true},
})
