import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  CaptureUpdateAction,
  Excalidraw,
  convertToExcalidrawElements,
  MainMenu,
  exportToBlob,
  exportToSvg,
  languages,
  newElementWith,
  restore,
  restoreLibraryItems,
  serializeAsJSON,
} from "@excalidraw/excalidraw";
import "@excalidraw/excalidraw/index.css";
import "./native.css";

const post = (message) =>
  window.webkit.messageHandlers.host.postMessage(JSON.stringify(message));

const SAVE_DELAY = 800;
const SAVE_MAX_WAIT = 5000;

let api = null;
let lastSig = null; // null: adopt the next onChange as the saved state
let rev = 0;
let epoch = 0; // bumped on every reload from disk; stale saves are dropped
let dirtyPosted = false;
let saveTimer = 0;
let firstPending = 0;
let libraryJson = "";
let setView = () => {};
let stateJson = "";
let stateTimer = 0;

const $ = (selector) => document.querySelector(`.excalidraw ${selector}`);

function postState() {
  stateTimer = 0;
  if (!api) return;
  const s = api.getAppState();
  const state = {
    tool: s.activeTool.type,
    locked: s.activeTool.locked,
    zoom: s.zoom.value,
    undo: $('[data-testid="button-undo"]')?.disabled === false,
    redo: $('[data-testid="button-redo"]')?.disabled === false,
    grid: !!s.gridModeEnabled,
    snap: !!s.objectsSnapModeEnabled,
    library: !!s.openSidebar,
    sidebarWidth: s.openSidebar ? $(".sidebar")?.offsetWidth || 0 : 0,
    dialog: !!s.openDialog,
    mobile: !!document.querySelector(".excalidraw--mobile"),
    background: s.viewBackgroundColor,
    empty: api.getSceneElements().length === 0,
  };
  const json = JSON.stringify(state);
  if (json === stateJson) return;
  stateJson = json;
  post({ type: "state", state });
}

const queueState = () => {
  if (!stateTimer) stateTimer = setTimeout(postState, 40);
};

// Undo/redo buttons can change state after onChange.
new MutationObserver(queueState).observe(document.documentElement, {
  subtree: true,
  attributes: true,
  attributeFilter: ["disabled", "class"],
});

function applyTheme({ dark, contrast, colors, font }) {
  const style = document.documentElement.style;
  for (const [name, value] of Object.entries(colors)) style.setProperty(`--gtk-${name}`, value);
  style.setProperty("--gtk-font", font ? `"${font}", system-ui` : "system-ui");
  style.colorScheme = dark ? "dark" : "light";
  document.documentElement.classList.toggle("high-contrast", contrast);
  let filter = "none";
  if (dark) {
    // Dark mode inverts the canvas; pick the amount that maps white to the
    // GTK view background.
    const [r, g, b] = (colors.view_bg_color?.match(/[\d.]+/g) || [18, 18, 18]).map(Number);
    const level = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
    const amount = Math.min(0.97, Math.max(0.8, 1 - level));
    filter = `invert(${(amount * 100).toFixed(2)}%) hue-rotate(180deg)`;
  }
  style.setProperty("--canvas-filter", filter);
  return dark ? "dark" : "light";
}

// First system language Excalidraw knows: exact tag, then base language, then en.
function pickLanguage(tags) {
  for (const tag of tags) {
    const base = tag.split("-")[0];
    const match =
      languages.find((l) => l.code === tag) ||
      languages.find((l) => l.code.split("-")[0] === base);
    if (match) {
      document.documentElement.lang = match.code;
      return match.code;
    }
  }
  return "en";
}

const ui = (appState) =>
  api.updateScene({ appState, captureUpdate: CaptureUpdateAction.NEVER });

const loadImage = (url) =>
  new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("The image could not be decoded"));
    img.src = url;
  });

async function insertImage({ mime, data }) {
  const dataURL = `data:${mime};base64,${data}`;
  const img = await loadImage(dataURL);
  const w = img.naturalWidth || 300;
  const h = img.naturalHeight || 300;
  const s = api.getAppState();
  const zoom = s.zoom.value;
  const fit = Math.min(1, (s.width * 0.6) / zoom / w, (s.height * 0.6) / zoom / h);
  const fileId = crypto.randomUUID();
  const [element] = convertToExcalidrawElements([
    {
      type: "image",
      fileId,
      status: "saved",
      x: s.width / 2 / zoom - s.scrollX - (w * fit) / 2,
      y: s.height / 2 / zoom - s.scrollY - (h * fit) / 2,
      width: w * fit,
      height: h * fit,
    },
  ]);
  api.addFiles([{ id: fileId, mimeType: mime, dataURL, created: Date.now() }]);
  api.updateScene({
    elements: [...api.getSceneElementsIncludingDeleted(), element],
    appState: { selectedElementIds: { [element.id]: true } },
    captureUpdate: CaptureUpdateAction.IMMEDIATELY,
  });
  api.setActiveTool({ type: "selection" });
}

const commands = {
  undo: () => $('[data-testid="button-undo"]')?.click(),
  redo: () => $('[data-testid="button-redo"]')?.click(),
  zoomIn: () => $(".zoom-in-button")?.click(),
  zoomOut: () => $(".zoom-out-button")?.click(),
  zoomReset: () => $(".reset-zoom-button")?.click(),
  zoomFit: () => api.scrollToContent(undefined, { fitToContent: true, animate: true }),
  lock: () => $('[data-testid="toolbar-lock"]')?.click(),
  grid: () => ui({ gridModeEnabled: !api.getAppState().gridModeEnabled }),
  snap: () => ui({ objectsSnapModeEnabled: !api.getAppState().objectsSnapModeEnabled }),
  library: () => api.toggleSidebar({ name: "default", tab: "library" }),
  mermaid: () => ui({ openDialog: { name: "ttd", tab: "mermaid" } }),
  background: (color) =>
    api.updateScene({
      appState: { viewBackgroundColor: color },
      captureUpdate: CaptureUpdateAction.IMMEDIATELY,
    }),
  clear: () =>
    api.updateScene({
      elements: api
        .getSceneElementsIncludingDeleted()
        .map((el) => (el.isDeleted ? el : newElementWith(el, { isDeleted: true }))),
      captureUpdate: CaptureUpdateAction.IMMEDIATELY,
    }),
};

function signature(elements, appState, files) {
  let h = 2166136261;
  const mix = (n) => {
    h = Math.imul(h ^ n, 16777619);
  };
  for (const el of elements) {
    if (el.isDeleted) continue;
    mix(el.version);
    mix(el.versionNonce);
  }
  let count = 0;
  for (const _ in files) count++;
  return `${h}|${count}|${appState.viewBackgroundColor}|${appState.gridModeEnabled}|${appState.gridSize}|${appState.gridStep}`;
}

const serialize = () =>
  serializeAsJSON(
    api.getSceneElementsIncludingDeleted(),
    api.getAppState(),
    api.getFiles(),
    "local",
  );

function saveNow() {
  clearTimeout(saveTimer);
  saveTimer = 0;
  dirtyPosted = false;
  if (api) post({ type: "save", rev, epoch, content: serialize() });
}

function onChange(elements, appState, files) {
  queueState();
  const sig = signature(elements, appState, files);
  if (lastSig === null) {
    lastSig = sig;
    return;
  }
  if (sig === lastSig) return;
  lastSig = sig;
  rev++;
  if (!dirtyPosted) {
    // Tell GTK once per save, not on every frame.
    dirtyPosted = true;
    post({ type: "dirty", rev });
  }
  const now = Date.now();
  if (!saveTimer) firstPending = now;
  clearTimeout(saveTimer);
  const wait = Math.max(0, Math.min(SAVE_DELAY, firstPending + SAVE_MAX_WAIT - now));
  saveTimer = setTimeout(saveNow, wait);
}

function onLibraryChange(items) {
  const json = JSON.stringify(items);
  if (json === libraryJson) return;
  libraryJson = json;
  post({ type: "library", items });
}

function selectedOnly(elements, appState) {
  const ids = appState.selectedElementIds;
  return elements.filter(
    (el) =>
      ids[el.id] || (el.containerId && ids[el.containerId]) || (el.frameId && ids[el.frameId]),
  );
}

async function runExport({ id, format, background, dark, scale, selection }) {
  try {
    const appState = {
      ...api.getAppState(),
      exportBackground: background,
      exportWithDarkMode: dark,
      exportEmbedScene: false,
    };
    let elements = api.getSceneElements();
    if (selection) elements = selectedOnly(elements, appState);
    if (!elements.length) throw new Error("There is nothing to export");
    const common = { elements, appState, files: api.getFiles(), exportPadding: 16 };
    let data;
    if (format === "svg") {
      const svg = await exportToSvg(common);
      data = await toBase64(new Blob([svg.outerHTML], { type: "image/svg+xml" }));
    } else {
      const blob = await exportToBlob({
        ...common,
        mimeType: "image/png",
        getDimensions: (w, h) => ({ width: w * scale, height: h * scale, scale }),
      });
      data = await toBase64(blob);
    }
    post({ type: "exported", id, data });
  } catch (error) {
    post({ type: "exported", id, error: String(error?.message || error) });
  }
}

const toBase64 = (blob) =>
  new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(",") + 1));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });

const parse = (content) => restore(JSON.parse(content), null, null);

window.host = {
  load({ content, theme, library, lang }) {
    const scene = parse(content);
    const mode = applyTheme(theme);
    libraryJson = JSON.stringify(library);
    lastSig = null;
    setView({
      theme: mode,
      lang: pickLanguage(lang),
      initialData: {
        ...scene,
        libraryItems: restoreLibraryItems(library, "published"),
      },
    });
  },
  reload({ content, epoch: nextEpoch }) {
    epoch = nextEpoch;
    const scene = parse(content);
    const { viewBackgroundColor, gridModeEnabled, gridSize, gridStep } = scene.appState;
    clearTimeout(saveTimer);
    saveTimer = 0;
    dirtyPosted = false;
    lastSig = null;
    api.addFiles(Object.values(scene.files));
    api.updateScene({
      elements: scene.elements,
      appState: { viewBackgroundColor, gridModeEnabled, gridSize, gridStep },
      captureUpdate: CaptureUpdateAction.NEVER,
    });
    api.history.clear();
    setTimeout(() => {
      if (lastSig === null)
        lastSig = signature(
          api.getSceneElementsIncludingDeleted(), api.getAppState(), api.getFiles());
    }, 100);
  },
  setTheme(theme) {
    const mode = applyTheme(theme);
    setView((v) => v && { ...v, theme: mode });
  },
  tool: (type) => api?.setActiveTool({ type, locked: api.getAppState().activeTool.locked }),
  command: (name, ...args) => void (api && commands[name](...args)),
  insertImage: (image) =>
    void insertImage(image).catch((error) =>
      post({ type: "notice", message: String(error?.message || error) }),
    ),
  setLibrary(items) {
    const json = JSON.stringify(items);
    if (json === libraryJson || !api) return;
    libraryJson = json;
    api.updateLibrary({ libraryItems: items, merge: false, defaultStatus: "published" });
  },
  serialize: () => {
    dirtyPosted = false;
    return JSON.stringify(api ? { rev, content: serialize() } : null);
  },
  saveNow,
  export: (options) => void runExport(options),
};

function App() {
  const [view, set] = useState(null);
  useEffect(() => {
    setView = set;
    post({ type: "ready" });
  }, []);
  if (!view) return null;
  return (
    <Excalidraw
      excalidrawAPI={(a) => {
        if (api === a) return;
        api = a;
        // Fit the drawing once the first layout is done.
        setTimeout(() => {
          if (a.getSceneElements().length)
            a.scrollToContent(undefined, { fitToContent: true, animate: false });
          queueState();
        }, 150);
      }}
      initialData={view.initialData}
      theme={view.theme}
      langCode={view.lang}
      handleKeyboardGlobally
      autoFocus
      onChange={onChange}
      onLibraryChange={onLibraryChange}
      onLinkOpen={(element, event) => {
        event.preventDefault();
        if (element.link) post({ type: "link", url: element.link });
      }}
      validateEmbeddable={false}
      aiEnabled={false}
      UIOptions={{
        canvasActions: {
          loadScene: false,
          saveToActiveFile: false,
          export: false,
          saveAsImage: false,
          toggleTheme: false,
        },
      }}
    >
      <MainMenu>
        <MainMenu.DefaultItems.SearchMenu />
      </MainMenu>
    </Excalidraw>
  );
}

// "9" opens the GTK file chooser instead of the web one.
window.addEventListener(
  "keydown",
  (e) => {
    const t = e.target;
    const typing = t instanceof HTMLElement && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
    if (e.key !== "9" || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || typing) return;
    if (!api || api.getAppState().openDialog) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    post({ type: "pickImage" });
  },
  true,
);
window.addEventListener("error", (e) => post({ type: "error", message: String(e.message) }));
window.addEventListener("unhandledrejection", (e) =>
  post({ type: "error", message: String(e.reason?.stack || e.reason) }),
);
createRoot(document.getElementById("root")).render(<App />);
