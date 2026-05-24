#!/bin/bash
set -e
cd /home/cx/agentfuture/workflow
node --check status.js && node --check engine.js && node --check bridge.js && node --check dispatcher.js
npm test
systemctl restart workflow-engine
sleep 2
curl -s http://127.0.0.1:19801/api/workflow/status | sed -n '/<script>/,/<\/script>/p' | sed '1d;$d' > /tmp/dash_ci.js
node --check /tmp/dash_ci.js && echo "PASS: browser JS OK" || { echo "FAIL: browser JS syntax error"; exit 1; }
echo "ALL CI GATES PASSED"
