// Starts the real engine with a fresh temporary home folder, never the user's own.
import { spawn } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const home = join(tmpdir(), "validflow-e2e");
rmSync(home, { recursive: true, force: true });
mkdirSync(join(home, "Downloads"), { recursive: true });
// Already there before ValidFlow starts, so the watcher must leave them alone.
for (const name of ["old bill.pdf", "notes.txt"]) writeFileSync(join(home, "Downloads", name), name);

const engine = spawn("uv", ["run", "python", "start.py"], {
  cwd: join(import.meta.dirname, "../../validflow-backend"),
  stdio: "inherit",
  env: {
    ...process.env,
    HOME: home,
    USERPROFILE: home,
    VALIDFLOW_DATA_DIR: join(home, "data"),
    VALIDFLOW_TOKEN: "e2e-token",
    VALIDFLOW_PORT: "4455",
  },
});
engine.on("exit", (code) => process.exit(code ?? 1));
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => engine.kill());
