import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  // Werkora: Czas pracy pod /czas/ na wspólnej domenie (logowanie i przełącznik modułów z platformy).
  base: process.env.VITE_WERKORA === '1' ? '/czas/' : '/',
  plugins: [react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
