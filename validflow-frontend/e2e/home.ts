import { tmpdir } from "node:os";
import { join } from "node:path";

/** Shared with engine.mjs. Everything the tests touch lives here. */
export const HOME = join(tmpdir(), "validflow-e2e");
