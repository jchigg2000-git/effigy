import express, { type NextFunction, type Request, type Response } from "express";
import { CLUB_NAME } from "./constants";
import { openDatabase } from "./db";
import { createRouter, HttpError } from "./routes";

const PORT = Number(process.env.PORT ?? 4310);
const DB_FILE = process.env.MOWLINE_DB ?? "mowline.sqlite";

const db = openDatabase(DB_FILE);
const app = express();

app.use(express.json({ limit: "100kb" }));
// Probe exports from a full season of readings can run to a few MB.
app.use(express.text({ type: "text/plain", limit: "4mb" }));
app.use("/api", createRouter(db));
app.use((_req: Request, res: Response) => res.status(404).json({ error: "not found" }));

// eslint-disable-next-line @typescript-eslint/no-unused-vars
app.use((err: unknown, req: Request, res: Response, _next: NextFunction) => {
  if (err instanceof HttpError) return res.status(err.status).json({ error: err.message, details: err.details });
  if (err instanceof SyntaxError) return res.status(400).json({ error: "request body is not valid JSON" });
  console.error(`[server] unhandled error on ${req.method} ${req.path}:`, err);
  return res.status(500).json({ error: "internal error" });
});

const server = app.listen(PORT, () => {
  console.info(`[server] mowline for ${CLUB_NAME} listening on :${PORT}, database ${DB_FILE}`);
});

for (const signal of ["SIGTERM", "SIGINT"] as const) {
  process.on(signal, () => {
    console.info(`[server] ${signal} received, closing`);
    server.close(() => {
      db.close();
      process.exit(0);
    });
  });
}
