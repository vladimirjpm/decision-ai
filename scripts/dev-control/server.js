// Tiny, dependency-free local control panel for DecisionAI's dev stack.
// Launched by ..\dev-control.ps1. Every button here just shells out to the
// same dev-*.ps1 scripts you'd run by hand — there is exactly one place the
// startup/shutdown logic lives, this is only a UI on top of it.
"use strict";

const http = require("http");
const { execFile } = require("child_process");
const path = require("path");
const fs = require("fs");

const HOST = "127.0.0.1"; // loopback only — no auth, never expose beyond localhost
const PORT = 5175;
const SCRIPTS_DIR = path.resolve(__dirname, "..");

function runPs1(name, callback) {
  execFile(
    "powershell.exe",
    ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path.join(SCRIPTS_DIR, name)],
    { cwd: SCRIPTS_DIR, timeout: 60_000, maxBuffer: 1024 * 1024 },
    (err, stdout, stderr) => callback(err, stdout, stderr)
  );
}

const INDEX_HTML = fs.readFileSync(path.join(__dirname, "index.html"), "utf8");

const server = http.createServer((req, res) => {
  if (req.method === "GET" && req.url === "/") {
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    res.end(INDEX_HTML);
    return;
  }

  if (req.method === "GET" && req.url === "/status") {
    runPs1("dev-status.ps1", (_err, stdout) => {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(stdout && stdout.trim() ? stdout : JSON.stringify({ docker: false, backend: false, frontend: false }));
    });
    return;
  }

  if (req.method === "POST" && req.url === "/start") {
    runPs1("dev-start.ps1", (err, stdout, stderr) => {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ ok: !err, log: `${stdout}\n${stderr}`.trim() }));
    });
    return;
  }

  if (req.method === "POST" && req.url === "/stop") {
    runPs1("dev-stop.ps1", (err, stdout, stderr) => {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ ok: !err, log: `${stdout}\n${stderr}`.trim() }));
    });
    return;
  }

  res.writeHead(404, { "Content-Type": "text/plain" });
  res.end("not found");
});

server.listen(PORT, HOST, () => {
  console.log(`DecisionAI dev control panel: http://${HOST}:${PORT}/`);
});
