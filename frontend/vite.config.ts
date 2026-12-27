import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // The backend only accepts this address, so report a clash instead of moving to another port.
    strictPort: true,
    open: false,
  },
  build: {
    outDir: 'dist',
  },
});
