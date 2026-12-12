#!/usr/bin/env node
"use strict";

const fs = require("fs");
const path = require("path");

const root = path.resolve(process.argv[2] || path.join(__dirname, "..", "app", "server"));
const roots = [...new Set([root, path.join(root, "server"), path.join(root, "target", "server")])];
const results = [];
const failures = [];

function findModule(relative) {
  for (const base of roots) {
    const candidate = path.join(base, relative);
    if (fs.existsSync(candidate)) return candidate;
  }
  return null;
}

function read(file) {
  return fs.readFileSync(file, "utf8");
}

function write(file, content) {
  fs.writeFileSync(file, content);
}

function report(label, status) {
  results.push(`${label}: ${status}`);
}

function patchAuth(file) {
  const marker = "dsh-fnos: trust fence is the authentication boundary";
  let content = read(file);
  if (content.includes(marker)) {
    report("authentication", "already patched");
    return;
  }

  const registration = /ctx\.connection\.authentication\.register\(\{\s*authenticate\(request\)\s*\{/;
  const match = registration.exec(content);
  if (match) {
    const at = match.index + match[0].length;
    const injection = `\n\t\treturn ctx.connection.browserPeer; /* ${marker} (0.3+) */`;
    content = content.slice(0, at) + injection + content.slice(at);
    write(file, content);
    report("authentication", "patched provider bypass");
    return;
  }

  const legacy = [
    [
      "isAuthenticated(request) {\n\t\tconst authority = requestAuthority(request.headers);",
      "isAuthenticated(request) {\n\t\treturn true; /* dsh-fnos: browser token auth off, host/origin trust fence is the gate */\n\t\tconst authority = requestAuthority(request.headers);",
    ],
    [
      "isAuthenticated(request, secure = false) {\n\t\treturn this.authenticate(request, secure)?.version === COOKIE_PAYLOAD_VERSION;",
      "isAuthenticated(request, secure = false) {\n\t\treturn true; /* dsh-fnos: browser token auth off, host/origin trust fence is the gate */\n\t\treturn this.authenticate(request, secure)?.version === COOKIE_PAYLOAD_VERSION;",
    ],
  ];
  for (const [from, to] of legacy) {
    if (content.includes(from) && !content.includes(to)) {
      write(file, content.replace(from, to));
      report("authentication", "patched legacy isAuthenticated bypass");
      return;
    }
  }

  failures.push(`authentication anchor not found: ${file}`);
  report("authentication", "FAILED (upstream code changed)");
}

function patchLegacyFence(file) {
  let content = read(file);
  let changed = false;
  const replacements = [
    [
      "PRIVILEGED_METHODS.has(method) && !isTrustedApiRequest(request, []))",
      "PRIVILEGED_METHODS.has(method) && !isTrustedApiRequest(request, trustedHosts))",
    ],
    [
      'if (interceptor.options.authority === "loopback" && !isTrustedApiRequest(request, []))',
      'if (interceptor.options.authority === "loopback" && !isTrustedApiRequest(request, this.trustedHosts))',
    ],
    [
      'const trustedHosts = options.authority === "loopback" ? [] : this.trustedHosts;',
      "const trustedHosts = this.trustedHosts;",
    ],
  ];
  for (const [from, to] of replacements) {
    if (content.includes(from) && !content.includes(to)) {
      content = content.split(from).join(to);
      changed = true;
    }
  }
  if (changed) write(file, content);
  report("legacy privileged fence", changed ? "patched" : "native or not needed");
}

function patchAttachment(file) {
  const marker = "dsh-fnos: do not sync ancestor outside dsh home";
  let content = read(file);
  if (content.includes(marker)) {
    report("attachment durability", "already patched");
    return;
  }
  const from = "await ensureDurableDirectory(home, parse(home).root);";
  const to = `await ensureDurableDirectory(home, home); /* ${marker} (issue #9) */`;
  if (!content.includes(from)) {
    failures.push(`attachment anchor not found: ${file}`);
    report("attachment durability", "FAILED (upstream code changed)");
    return;
  }
  write(file, content.replace(from, to));
  report("attachment durability", "patched");
}

function patchWildcardBind(file) {
  const marker = "dsh-fnos: allow 0.0.0.0 bind";
  let content = read(file);
  if (content.includes(marker)) {
    report("wildcard bind", "already patched");
    return;
  }
  const from = "if (isWildcardAddress(parsed)) throw new Error(";
  const to = `if (false && isWildcardAddress(parsed)) throw new Error( /* ${marker} */`;
  if (!content.includes(from)) {
    failures.push(`wildcard bind anchor not found: ${file}`);
    report("wildcard bind", "FAILED (upstream code changed)");
    return;
  }
  write(file, content.replace(from, to));
  report("wildcard bind", "patched");
}

const auth = findModule("node_modules/@deepseek-ai/dsh-host-authentication-token/lib/index.js");
if (auth) {
  patchAuth(auth);
} else {
  const legacyAuth = findModule("node_modules/@deepseek-ai/dsh-client-connection/lib/index.js");
  if (legacyAuth) patchAuth(legacyAuth);
  else {
    failures.push("dsh-host-authentication-token and dsh-client-connection are both missing");
    report("authentication", "FAILED (package layout changed)");
  }
}

const connection = findModule("node_modules/@deepseek-ai/dsh-client-connection/lib/index.js");
if (connection) patchLegacyFence(connection);

const attachment = findModule("node_modules/@deepseek-ai/dsh-attachment-local/lib/index.js");
if (attachment) patchAttachment(attachment);
else {
  failures.push("dsh-attachment-local is missing");
  report("attachment durability", "FAILED (package missing)");
}

const webserver = findModule("node_modules/@deepseek-ai/dsh-host-webserver/lib/index.js");
if (webserver) patchWildcardBind(webserver);
else {
  failures.push("dsh-host-webserver is missing");
  report("wildcard bind", "FAILED (package missing)");
}

for (const line of results) console.log(line);
if (failures.length) {
  for (const failure of failures) console.error(failure);
  process.exit(1);
}
