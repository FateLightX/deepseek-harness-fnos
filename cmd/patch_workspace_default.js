#!/usr/bin/env node
"use strict";

const fs = require("fs");
const path = require("path");

const file = path.resolve(process.argv[2] || path.join(process.env.DSH_HOME || "", "storages", "workspace.json"));
if (!process.argv[2] && !process.env.DSH_HOME) {
  console.error("usage: patch_workspace_default.js <workspace.json>");
  process.exit(2);
}
if (!fs.existsSync(file)) {
  console.log(`workspace default: no registry at ${file}`);
  process.exit(0);
}

let data;
try {
  data = JSON.parse(fs.readFileSync(file, "utf8"));
} catch (error) {
  console.error(`workspace default: invalid JSON: ${error.message}`);
  process.exit(1);
}

const global = data && data.global;
const workspaces = data && data.tables && data.tables.workspaces;
const ids = Array.isArray(global && global.workspaceIds) ? global.workspaceIds : [];
if (!global || !workspaces || !Array.isArray(global.workspaceIds)) {
  console.log("workspace default: unsupported registry shape, skipped");
  process.exit(0);
}

if (typeof global.defaultWorkspaceId === "string"
  && ids.includes(global.defaultWorkspaceId)
  && workspaces[global.defaultWorkspaceId]) {
  console.log(`workspace default: already set (${global.defaultWorkspaceId})`);
  process.exit(0);
}

const workspaceId = ids.find(id => typeof id === "string" && workspaces[id]);
if (!workspaceId) {
  console.log("workspace default: no registered workspace available, skipped");
  process.exit(0);
}

global.defaultWorkspaceId = workspaceId;
const mode = fs.statSync(file).mode & 0o777;
const tmp = `${file}.tmp-${process.pid}`;
fs.writeFileSync(tmp, `${JSON.stringify(data, null, 2)}\n`, { mode });
fs.renameSync(tmp, file);
console.log(`workspace default: set to ${workspaceId}`);
