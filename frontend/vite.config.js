import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';

// Reads frontend/.env (API_PROXY, WS_PROXY, PORT); real environment variables take precedence.
export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, process.cwd(), ''), ...process.env };
  return {
    plugins: [react()],
    server: {
      port: Number(env.PORT) || 5173,
      proxy: {
        '/api': env.API_PROXY || 'http://127.0.0.1:8000',
        '/ws': { target: env.WS_PROXY || 'ws://127.0.0.1:8000', ws: true },
      },
    },
  };
});
