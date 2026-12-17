/**
 * Universal website loader, served at /widget.js. Same file for every company; only data-chatbot-id changes:
 *
 *   <script src="https://YOUR-APP/widget.js" data-chatbot-id="abc-education-admissions-7f3a9c" defer></script>
 *
 * The loader draws the launcher button (inside Shadow DOM so the host site's CSS can't break it) and opens
 * the chat UI in an iframe (/embed/<id>). The Gemini key and all business logic stay on the backend.
 */

// Plain ES5 so it runs on old customer websites. Note: no backticks or "${" inside this string.
const LOADER = String.raw`(function () {
  "use strict";
  var APP_URL = __APP_URL__;
  var API_URL = __API_URL__;

  var script = document.currentScript;
  if (!script) {
    var found = document.querySelectorAll("script[data-chatbot-id]");
    script = found[found.length - 1];
  }
  var botId = script && script.getAttribute("data-chatbot-id");
  if (!botId) { console.warn("[MYCHATBOT] data-chatbot-id is missing on the script tag."); return; }
  window.__mychatbot = window.__mychatbot || {};
  if (window.__mychatbot[botId]) return;
  window.__mychatbot[botId] = true;

  var appOrigin = new URL(APP_URL).origin;
  var visitorKey = "mychatbot_visitor_" + botId;
  var visitorId = null;
  try { visitorId = window.localStorage.getItem(visitorKey); } catch (e) {}

  function api(method, path, body) {
    return fetch(API_URL + path, {
      method: method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Request failed (" + res.status + ")");
        return data;
      });
    });
  }

  api("GET", "/api/widget/config/" + encodeURIComponent(botId))
    .then(function (config) {
      if (document.body) mount(config);
      else document.addEventListener("DOMContentLoaded", function () { mount(config); });
    })
    .catch(function (err) { console.warn("[MYCHATBOT] Chat widget not shown: " + err.message); });

  function mount(config) {
    var side = config.position === "bottom-left" ? "left" : "right";
    var label = config.launcher_text || "Chat";
    var host = document.createElement("div");
    host.setAttribute("data-mychatbot", botId);
    var root = host.attachShadow ? host.attachShadow({ mode: "open" }) : host;

    var style = document.createElement("style");
    style.textContent =
      ".mcb-launcher{position:fixed;bottom:20px;" + side + ":20px;z-index:2147483000;padding:12px 18px;border:0;" +
      "border-radius:999px;cursor:pointer;font:600 15px/1.2 system-ui,-apple-system,'Segoe UI',sans-serif;" +
      "box-shadow:0 6px 24px rgba(0,0,0,.18);transition:transform .15s ease}" +
      ".mcb-launcher:hover{transform:translateY(-2px)}" +
      ".mcb-launcher:focus-visible{outline:3px solid rgba(0,0,0,.35);outline-offset:2px}" +
      ".mcb-frame{position:fixed;bottom:84px;" + side + ":20px;z-index:2147483000;width:380px;height:600px;" +
      "max-width:calc(100vw - 40px);max-height:calc(100vh - 110px);border-radius:16px;overflow:hidden;" +
      "box-shadow:0 12px 48px rgba(0,0,0,.22);display:none}" +
      ".mcb-frame.mcb-open{display:block}" +
      ".mcb-frame iframe{width:100%;height:100%;border:0;display:block}" +
      "@media (max-width:480px){.mcb-frame{top:0;left:0;right:0;bottom:0;width:100%;height:100%;max-width:none;" +
      "max-height:none;border-radius:0}.mcb-open~.mcb-launcher{display:none}}";

    var frame = document.createElement("div");
    frame.className = "mcb-frame";
    var button = document.createElement("button");
    button.type = "button";
    button.className = "mcb-launcher";
    button.style.background = config.brand_color;
    button.style.color = config.text_color;
    button.setAttribute("aria-label", "Open chat: " + config.name);
    button.setAttribute("aria-expanded", "false");
    button.textContent = "\uD83D\uDCAC " + label;
    root.appendChild(style);
    root.appendChild(frame);
    root.appendChild(button);
    document.body.appendChild(host);

    var iframe = null;
    var open = false;

    function setOpen(value) {
      open = value;
      frame.className = "mcb-frame" + (open ? " mcb-open" : "");
      button.setAttribute("aria-expanded", open ? "true" : "false");
      button.textContent = open ? "\u2715 Close" : "\uD83D\uDCAC " + label;
      if (open && !iframe) {  // load the chat UI only when the visitor first opens it
        iframe = document.createElement("iframe");
        iframe.title = config.name + " chat";
        iframe.src = APP_URL + "/embed/" + encodeURIComponent(botId);
        frame.appendChild(iframe);
      }
    }
    button.addEventListener("click", function () { setOpen(!open); });

    function post(message) {
      if (iframe && iframe.contentWindow) iframe.contentWindow.postMessage(message, appOrigin);
    }

    function startSession() {
      api("POST", "/api/widget/session", {
        chatbot_id: botId,
        visitor_id: visitorId,
        page_url: String(window.location.href).slice(0, 1000)
      }).then(function (s) {
        visitorId = s.visitor_id;
        try { window.localStorage.setItem(visitorKey, visitorId); } catch (e) {}
        post({ type: "mychatbot:init", token: s.token, visitorId: s.visitor_id, config: s.config });
      }).catch(function (err) {
        post({ type: "mychatbot:error", message: err.message });
      });
    }

    window.addEventListener("message", function (event) {
      if (!iframe || event.source !== iframe.contentWindow || event.origin !== appOrigin) return;
      var data = event.data || {};
      if (data.type === "mychatbot:ready" || data.type === "mychatbot:refresh") startSession();
      else if (data.type === "mychatbot:close") setOpen(false);
    });
  }
})();
`;

export function GET(request: Request) {
  const appUrl = (process.env.NEXT_PUBLIC_APP_URL || new URL(request.url).origin).replace(/\/$/, "");
  const apiUrl = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
  const body = LOADER.replace("__APP_URL__", JSON.stringify(appUrl)).replace("__API_URL__", JSON.stringify(apiUrl));
  return new Response(body, {
    headers: {
      "Content-Type": "application/javascript; charset=utf-8",
      "Cache-Control": "public, max-age=300",
      "Access-Control-Allow-Origin": "*",
    },
  });
}
