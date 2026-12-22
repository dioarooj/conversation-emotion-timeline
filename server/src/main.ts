// Start the API: DB_PATH=study.db API_TOKEN=secret PORT=8787 npm run server
import { buildApp } from "./app";

const app = buildApp({ dbPath: process.env.DB_PATH ?? "study.db", token: process.env.API_TOKEN, logger: true });
app.listen({ port: Number(process.env.PORT ?? 8787), host: process.env.HOST ?? "127.0.0.1" }).catch((e) => {
  app.log.error(e);
  process.exit(1);
});
