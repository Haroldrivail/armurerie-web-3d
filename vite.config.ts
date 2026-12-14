import { spawn, type ChildProcess } from 'node:child_process';
import { existsSync } from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const API_PORT = 4000;

function isPortListening(port: number): Promise<boolean> {
  return new Promise((resolve) => {
    const socket = net.createConnection({ host: '127.0.0.1', port });
    socket.once('connect', () => {
      socket.destroy();
      resolve(true);
    });
    socket.once('error', () => {
      socket.destroy();
      resolve(false);
    });
  });
}

/**
 * Démarre automatiquement l'API backend (:4000) lors d'un `npm run dev` si elle n'est pas déjà active,
 * et assure un proxy sans erreur 503 parasite dans la console du navigateur.
 */
function apiGracefulProxy(): Plugin {
  let apiChild: ChildProcess | null = null;
  let bootPromise: Promise<void> | null = null;

  const ensureBackendRunning = async () => {
    if (process.env.VITEST || process.env.NO_AUTO_API === 'true') return;
    if (await isPortListening(API_PORT)) return;
    if (bootPromise) return bootPromise;

    bootPromise = (async () => {
      const serverDir = path.resolve(__dirname, 'server');
      const tsxCli = path.resolve(serverDir, 'node_modules/tsx/dist/cli.mjs');
      const entry = path.resolve(serverDir, 'src/index.ts');
      if (!existsSync(tsxCli) || !existsSync(entry)) return;

      apiChild = spawn(process.execPath, [tsxCli, entry], {
        cwd: serverDir,
        stdio: 'inherit',
        env: { ...process.env, LOG_LEVEL: process.env.LOG_LEVEL || 'warn' },
      });
      apiChild.on('exit', () => {
        apiChild = null;
        bootPromise = null;
      });

      // Attendre jusqu'à ~2,5 s que le port 4000 accepte les connexions
      for (let i = 0; i < 20; i++) {
        if (await isPortListening(API_PORT)) break;
        await new Promise((r) => setTimeout(r, 125));
      }
    })();

    return bootPromise;
  };

  return {
    name: 'api-graceful-proxy',
    configureServer(server) {
      void ensureBackendRunning();

      server.httpServer?.once('close', () => {
        if (apiChild && !apiChild.killed) {
          apiChild.kill('SIGTERM');
          apiChild = null;
        }
      });

      server.middlewares.use('/api', (req, res) => {
        const chunks: Buffer[] = [];
        req.on('data', (chunk: Buffer) => chunks.push(chunk));
        req.on('end', async () => {
          const body = Buffer.concat(chunks);
          await ensureBackendRunning();

          const targetPath = `/api${req.url ?? ''}`;
          const isHealthCheck = (req.url ?? '').startsWith('/v1/health');

          const forwardOnce = () =>
            new Promise<boolean>((resolve) => {
              const proxyReq = http.request(
                {
                  hostname: '127.0.0.1',
                  port: API_PORT,
                  path: targetPath,
                  method: req.method,
                  headers: {
                    ...req.headers,
                    host: `127.0.0.1:${API_PORT}`,
                    'content-length': Buffer.byteLength(body),
                  },
                },
                (proxyRes) => {
                  res.writeHead(proxyRes.statusCode ?? 502, proxyRes.headers);
                  proxyRes.pipe(res);
                  resolve(true);
                },
              );

              proxyReq.on('error', () => resolve(false));
              if (body.length > 0) proxyReq.write(body);
              proxyReq.end();
            });

          if (await forwardOnce()) return;

          // Seconde tentative rapide si le backend finit son démarrage
          await new Promise((r) => setTimeout(r, 250));
          if (await forwardOnce()) return;

          if (!res.headersSent) {
            if (isHealthCheck) {
              // 200 avec flag offline=true : aucune erreur 503 rouge dans Chrome DevTools
              res.writeHead(200, { 'Content-Type': 'application/json' });
              res.end(JSON.stringify({ status: 'offline', offline: true }));
            } else {
              res.writeHead(503, { 'Content-Type': 'application/json' });
              res.end(
                JSON.stringify({
                  code: 'ERR_BACKEND_OFFLINE',
                  offline: true,
                  message: 'Serveur API (:4000) indisponible. Lancez npm run dev:full.',
                }),
              );
            }
          }
        });
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), apiGracefulProxy()],
  server: {
    port: 5173,
  },
});
