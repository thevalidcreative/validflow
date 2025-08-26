import { Command } from "@tauri-apps/plugin-shell";
import { platform } from "@tauri-apps/plugin-os";

const currentPlatform = platform();
export async function startBackend() {
  try {
    const command = Command.sidecar("bin/start", ["args", "if", "any"]);
    await command.spawn();
    command.on("error", (err) => {
      console.error("Sidecar error:", err);
    });

    console.log("✅ Backend started");
  } catch (error) {
    console.error("❌ Failed to start backend:", error);
  }
}

export async function stopBackend() {
  try {
    let pid = "";
    if (currentPlatform === "windows") {
      // Find PID bound to port 4427
      const result = await Command.create("netstat", ["-ano"]).execute();

      // Parse the PID from netstat output (line with :4427 LISTENING)
      const match = result.stdout
        .split("\n")
        .find((line) => line.includes(":4427") && line.includes("LISTENING"));

      if (match) {
        pid = match.trim().split(/\s+/).pop() || "";
      }

      if (pid) {
        await Command.create("taskkill", ["/PID", pid, "/F"]).execute();
        console.log(`✅ Backend on port 4427 (PID ${pid}) killed`);
      } else {
        console.warn("⚠️ No process found on port 4427");
      }
    } else {
      // macOS/Linux
      const result = await Command.create("lsof", ["-i", ":4427"]).execute();

      // Parse PID from lsof output
      const lines = result.stdout.trim().split("\n");
      if (lines.length > 1) {
        pid = lines[1].split(/\s+/)[1]; // PID is 2nd column
      }

      if (pid) {
        await Command.create("kill", ["-9", pid]).execute();
        console.log(`✅ Backend on port 4427 (PID ${pid}) killed`);
      } else {
        console.warn("⚠️ No process found on port 4427");
      }
    }
  } catch (error) {
    console.error("❌ Failed to stop backend:", error);
  }
}
