# Actual local application screenshots

These images were captured from the running React app and FastAPI gateway using headless Chrome, without intercepting API responses, injecting model output, or using generated interface artwork. The environment was explicitly mock-only: authentication, RAG and live providers were disabled. Images do not establish AWS deployment, Cognito sign-in, live-model responses or successful RAG/agent execution.

## Chat on desktop

![Local Mock Echo conversation and request metrics](chat-desktop.png)

1440-pixel desktop viewport. The answer is a deterministic echo. Usage is whitespace units and displayed latency is a local mock request, not a model benchmark.

## Document setup view

![Document upload and question interface before AWS/provider setup](documents-setup.png)

The real upload/question interface with no live model configured. This is a setup-state screenshot, not a successful S3/OpenSearch or grounded-answer demonstration.

## Agent setup view

![LangGraph agent interface before live provider setup](agent-setup.png)

The real bounded-agent interface. No run occurred; the model selector correctly requires a live provider. For an actual multi-step run, follow [the agent guide](../agent-demo.md).

## Mobile layout

![Mock chat at a 390-pixel mobile viewport](chat-mobile.png)

Responsive layout from the same local mock conversation. No real-device performance claim is made.

## Replacing screenshots with verified live evidence

Run the configured features yourself, use only fictional data, and inspect every image for credentials, email/account identifiers, private documents and tokens before committing. Keep captions accurate about the environment, provider and validation status. Do not replace setup captions with live-success claims unless the image and underlying execution support them.

## Reproduce the captures

Start the mock-only gateway and Vite frontend using the [local walkthrough](../interview-demo.md). With Node 22 and Chrome installed, install Playwright outside the repository and run the optional capture utility:

```bash
npm install --prefix /tmp/gateway-capture playwright@1.66.1
PLAYWRIGHT_MODULE=/tmp/gateway-capture/node_modules/playwright \
SCREENSHOT_BROWSER='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' \
node scripts/capture_screenshots.cjs
```

Run from the repository root. Set `SCREENSHOT_BROWSER` to your actual Chrome/Chromium executable, or install Playwright's Chromium and omit it. `SCREENSHOT_URL` defaults to `http://127.0.0.1:5173/`. The utility requires a mock-only model inventory, uses a fresh headless browser, and captures viewport images for chat/mobile plus setup viewports for documents/agents. It does not intercept responses or fabricate successful integrations.
