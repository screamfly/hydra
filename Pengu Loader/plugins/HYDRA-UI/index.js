/**
 * @name Hydra-UI
 * @author Rose Team
 * @description Interface unlocker for Pengu Loader
 * @link https://github.com/Alban1911/Rose-UI
 */
// Loading screen: the prebuilt core.dll draws Rose's emblem and name there
// (div[id^=index_loading_div]:before/:after). Hydra's icon and name replace
// them, without touching the signed binary. The icon is inline so it shows
// before Hydra's local server answers.
(function hydraLoadingScreen() {
  const STYLE_ID = "hydra-loading-screen-css";
  const ICON = "data:image/jpeg;base64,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";
  const css =
    "div[id^=index_loading_div]:before{background-image:url(" + ICON + ") !important;" +
    "box-shadow:0 0 0 2px #7a0f1d,0 0 32px rgba(215,38,61,.35) !important}" +
    "div[id^=index_loading_div]:after{content:\"Hydra\" !important;color:#efe6dc !important;" +
    "letter-spacing:.2em !important}";
  function inject() {
    if (document.getElementById(STYLE_ID)) return true;
    const parent = document.head || document.documentElement;
    if (!parent) return false;
    const style = document.createElement("style");
    style.id = STYLE_ID;
    style.textContent = css;
    parent.appendChild(style);
    return true;
  }
  if (!inject()) document.addEventListener("DOMContentLoaded", inject, { once: true });
})();

(function enableLockedSkinPreview() {
  const LOG_PREFIX = "[Hydra-UI][skin-preview]";
  const INLINE_ID = "lpp-ui-unlock-skins-css-inline";
  const BORDER_CLASS = "lpp-skin-border";
  const HIDDEN_CLASS = "lpp-skin-hidden";
  const CHROMA_CONTAINER_CLASS = "lpp-chroma-container";
  const VISIBLE_OFFSETS = new Set([0, 1, 2, 3, 4]);

  const DISCORD_INVITE_URL = "https://discord.gg/cNUWtFrAQe";
  const HYDRA_DISCORD_GUILD_ID = "1490473857075642621";
  const HYDRA_GITHUB_REPO_API_URL =
    "https://api.github.com/repos/screamfly/hydra";
  const HYDRA_GITHUB_BADGE_FALLBACK_URL =
    "https://img.shields.io/badge/GitHub-Stars-D7263D?style=flat&logo=github&logoColor=white";
  let hydraGithubStarsPromise = null;

  // The welcome modal is rendered by Pengu's signed core module. Keep its
  // links working without modifying the signed binary when external badge
  // providers change or the embedded server ID becomes stale.
  function getHydraGithubStars() {
    if (hydraGithubStarsPromise) return hydraGithubStarsPromise;

    hydraGithubStarsPromise = fetch(HYDRA_GITHUB_REPO_API_URL, {
      cache: "no-store",
    })
      .then((response) => {
        if (!response.ok) throw new Error("GitHub API request failed");
        return response.json();
      })
      .then((repository) => {
        const stars = Number(repository && repository.stargazers_count);
        return Number.isSafeInteger(stars) && stars >= 0 ? stars : null;
      })
      .catch(() => null);

    return hydraGithubStarsPromise;
  }

  function getHydraGithubBadgeUrl(stars) {
    const message = encodeURIComponent(stars + " stars");
    return (
      "https://img.shields.io/badge/GitHub-" +
      message +
      "-32A832?style=flat&logo=github&logoColor=white"
    );
  }

  function fixPenguWelcomeBadges(shadowRoot) {
    const badges = shadowRoot.querySelectorAll(
      'img[src*="img.shields.io/discord/"], img[src*="img.shields.io/github/stars/"]'
    );

    badges.forEach((badge) => {
      const source = badge.getAttribute("src") || "";

      if (source.includes("/discord/")) {
        const fixedSource = source.replace(
          /\/discord\/\d+/,
          "/discord/" + HYDRA_DISCORD_GUILD_ID
        );
        if (fixedSource !== source) {
          badge.setAttribute("src", fixedSource);
        }
        return;
      }

      if (source.includes("/github/stars/")) {
        badge.setAttribute("src", HYDRA_GITHUB_BADGE_FALLBACK_URL);
        getHydraGithubStars().then((stars) => {
          if (stars === null || !badge.isConnected) return;
          badge.setAttribute("src", getHydraGithubBadgeUrl(stars));
        });
      }
    });
  }

  function setupPenguWelcomeBadgeFix() {
    let attachedHost = null;
    let shadowObserver = null;

    const attach = () => {
      const host = document.getElementById("pengu-root");
      const shadowRoot = host && host.shadowRoot;
      if (!shadowRoot) return false;

      if (attachedHost === host) {
        fixPenguWelcomeBadges(shadowRoot);
        return true;
      }

      if (shadowObserver) shadowObserver.disconnect();
      attachedHost = host;
      fixPenguWelcomeBadges(shadowRoot);
      shadowObserver = new MutationObserver(() => {
        fixPenguWelcomeBadges(shadowRoot);
      });
      shadowObserver.observe(shadowRoot, {
        attributes: true,
        attributeFilter: ["src"],
        childList: true,
        subtree: true,
      });
      return true;
    };

    if (attach()) return;

    const documentObserver = new MutationObserver(() => {
      if (attach()) documentObserver.disconnect();
    });
    documentObserver.observe(document.documentElement, {
      childList: true,
      subtree: true,
    });
    setTimeout(() => documentObserver.disconnect(), 30000);
  }

  function waitForBridge() {
    return new Promise((resolve, reject) => {
      const timeout = 10000;
      const interval = 50;
      let elapsed = 0;
      const check = () => {
        if (window.__hydraBridge) return resolve(window.__hydraBridge);
        elapsed += interval;
        if (elapsed >= timeout) return reject(new Error("Bridge not available"));
        setTimeout(check, interval);
      };
      check();
    });
  }

  let lastBaseSkinSkipRequest = 0;
  const BASE_SKIN_SKIP_REQUEST_TIME_WINDOW_MS = 5000;

  function handleSkipBaseSkin(payload) {
    lastBaseSkinSkipRequest = Date.now();
    log.info("received base skin skip request from hydra");
  }

  // TODO Preferably move bridge communication logic and websocket interception to a separate Pengu plugin like HYDRA-CORE,
  // which provides a simple interface for adding custom observers for bridge and socket instead of duplicating this kind
  // of code over all the plugins; this will do for now though
  function interceptChampSelectWebsocket() {
    window.rcp.postInit("rcp-fe-lol-champ-select", (api) => {
      try {
        const ws = api.champSelectBinding.socket._websocket;
        const parentOnMessage = ws.onmessage;

        ws.onmessage = function (event) {
          try {
            const payload = JSON.parse(event.data);
            if (payload[1] == "OnJsonApiEvent") {
              const eventData = payload[2];
              if (eventData["uri"] == "/lol-champ-select/v1/skin-selector-info") {
                // // **Bridge-less implementation** (don't use: bridge implementation is more reliable)
                //
                // const data = eventData["data"];
                // 
                // data is null in event type DELETE
                // check if base skin
                // if (data?.["selectedSkinId"] % 1000 == 0) {
                //   log.info("skipping base skin");
                //   // skip delegation
                //   return;
                // }

                // Not a DELETE event
                if (eventData["data"]?.["selectedSkinId"] != 0) {
                  if (Date.now() - lastBaseSkinSkipRequest < BASE_SKIN_SKIP_REQUEST_TIME_WINDOW_MS) {
                    log.info("skipping base skin");
                    // skip delegation
                    return;
                  } else {
                    log.info("not skipping base skin: no request received from hydra (in time)");
                  }
                }
              }
            }

            return parentOnMessage.call(this, event);
          } catch(e) {
            log.error("Error during WebSocket response parse: ", e);
          }
        };
        log.info("Websocket Interception successful");
      } catch (e) {
        log.error("Failed WebSocket interception: ", e);
      }
    });
  }

  const INLINE_RULES = `
    lol-uikit-navigation-item.menu_item_Golden\\ Hydra {
      position: relative;
    }

    /* Prevent active state styling for Golden Hydra */
    lol-uikit-navigation-item.menu_item_Golden\\ Hydra .section.active::before,
    lol-uikit-navigation-item.menu_item_Golden\\ Hydra .section.active::after,
    lol-uikit-navigation-item.menu_item_Golden\\ Hydra .section.active,
    lol-uikit-navigation-item.menu_item_Golden\\ Hydra .section.active .section-glow,
    lol-uikit-navigation-item.menu_item_Golden\\ Hydra .section.active .section-glow-container {
      display: none !important;
      background: none !important;
      background-image: none !important;
    }

    /* Prevent hover state from showing navigation pointer */
    lol-uikit-navigation-item.menu_item_Golden\\ Hydra .section:hover::after {
      opacity: 0 !important;
      background: none !important;
      background-image: none !important;
    }

    .skin-selection-carousel .skin-selection-item {
      position: relative;
      z-index: 1;
    }

    .skin-selection-carousel .skin-selection-item .skin-selection-item-information {
      position: relative;
      z-index: 2;
    }

    .skin-selection-carousel .skin-selection-item.disabled,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"] {
      filter: grayscale(0) saturate(1.1) contrast(1.05) !important;
      -webkit-filter: grayscale(0) saturate(1.1) contrast(1.05) !important;
      pointer-events: auto !important;
      cursor: pointer !important;
    }

    .skin-selection-carousel .skin-selection-item.disabled .skin-selection-thumbnail,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"] .skin-selection-thumbnail {
      filter: grayscale(0) saturate(1.15) contrast(1.05) !important;
      -webkit-filter: grayscale(0) saturate(1.15) contrast(1.05) !important;
      transition: filter 0.25s ease;
    }

    /* Hover glow effect for owned skins (matching official client) */
    .skin-selection-carousel .skin-selection-item:not(.disabled):not([aria-disabled="true"]):not(.skin-selection-item-selected):hover .skin-selection-thumbnail {
      filter: brightness(1.2) saturate(1.1) !important;
      -webkit-filter: brightness(1.2) saturate(1.1) !important;
      transition: filter 0.25s ease;
    }

    /* Hover glow effect for unowned skins (identical to owned - override base filters on hover) */
    .skin-selection-carousel .skin-selection-item.disabled:not(.skin-selection-item-selected):hover .skin-selection-thumbnail,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"]:not(.skin-selection-item-selected):hover .skin-selection-thumbnail {
      filter: brightness(1.2) saturate(1.1) !important;
      -webkit-filter: brightness(1.2) saturate(1.1) !important;
      transition: filter 0.25s ease;
    }

    .skin-selection-carousel .skin-selection-item.disabled::before,
    .skin-selection-carousel .skin-selection-item.disabled::after,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"]::before,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"]::after,
    .skin-selection-carousel .skin-selection-item.disabled .skin-selection-thumbnail::before,
    .skin-selection-carousel .skin-selection-item.disabled .skin-selection-thumbnail::after,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"] .skin-selection-thumbnail::before,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"] .skin-selection-thumbnail::after {
      display: none !important;
    }

    .skin-selection-carousel .skin-selection-item.disabled .locked-state,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"] .locked-state {
      display: none !important;
    }

    .skin-selection-carousel .skin-selection-item.${HIDDEN_CLASS} {
      pointer-events: none !important;
    }

    /* Until a champion is locked in, the client keeps the skin carousel in the
       page, over the champion grid, invisible and inert: its wrapper is
       ".champion-select .hidden" (opacity 0, pointer-events none). The rules
       that make unowned skins clickable (above) and Hydra's buttons on the tiles
       force pointer-events back on, so the hidden tiles took the clicks meant
       for the grid: nothing in a hidden carousel takes one. */
    .champion-select .hidden .skin-select,
    .champion-select .hidden .skin-select *,
    .champion-select .hidden .skin-select .skin-selection-carousel .skin-selection-item,
    .champion-select .hidden .skin-select .skin-selection-carousel .skin-selection-item * {
      pointer-events: none !important;
    }

    .champion-select .uikit-background-switcher.locked:after {
      background: none !important;
    }

    .unlock-skin-hit-area {
      display: none !important;
      pointer-events: none !important;
    }

    .unlock-skin-hit-area .locked-state {
      display: none !important;
    }

    .skin-selection-carousel-container .skin-selection-carousel .skin-selection-item .skin-selection-thumbnail {
      height: 100% !important;
      margin: 0 !important;
      transition: filter 0.25s ease !important;
      transform: none !important;
    }

    .skin-selection-carousel-container .skin-selection-carousel .skin-selection-item.skin-selection-item-selected {
      background: #33201f !important;
    }

    .skin-selection-carousel-container .skin-selection-carousel .skin-selection-item.skin-selection-item-selected .skin-selection-thumbnail {
      height: 100% !important;
      margin: 0 !important;
    }

    .skin-selection-carousel .skin-selection-item .lpp-skin-border {
      position: absolute;
      inset: -2px;
      border: 2px solid transparent;
      border-image-source: linear-gradient(0deg, #4f4f54 0%, #33201f 50%, #29272b 100%);
      border-image-slice: 1;
      border-radius: inherit;
      box-sizing: border-box;
      pointer-events: none;
      z-index: 0;
    }

    .skin-selection-carousel .skin-selection-item.skin-carousel-offset-2 .lpp-skin-border {
      border: 2px solid transparent;
      border-image-source: linear-gradient(0deg, #d7263d 0%, #e83a51 44%, #a8182e 59%, #7a0f1d 100%);
      border-image-slice: 1;
      box-shadow: inset 0 0 0 1px rgba(18, 10, 12, 0.6);
    }

    /* Golden border on hover for all skins (matching official client) */
    .skin-selection-carousel .skin-selection-item:not(.skin-selection-item-selected):hover .lpp-skin-border {
      border: 2px solid transparent;
      border-image-source: linear-gradient(0deg, #d7263d 0%, #e83a51 44%, #a8182e 59%, #7a0f1d 100%);
      border-image-slice: 1;
      box-shadow: inset 0 0 0 1px rgba(18, 10, 12, 0.6);
    }

    .skin-selection-carousel .skin-selection-item .${CHROMA_CONTAINER_CLASS} {
      position: absolute;
      inset: 0;
      display: flex;
      align-items: flex-end;
      justify-content: center;
      pointer-events: none;
      z-index: 4;
      overflow: hidden;
    }

    .skin-selection-carousel .skin-selection-item .${CHROMA_CONTAINER_CLASS} .chroma-button {
      display: none !important;
      pointer-events: none !important;
    }
    /* Hydra owns chroma selection; keep the native client flyout closed. */
    .shared-skin-chroma-modal {
      display: none !important;
      pointer-events: none !important;
    }
    .chroma-button.chroma-selection {
      display: none !important;
    }

    /* Remove grey filters and locks */
    .thumbnail-wrapper {
      filter: grayscale(0) saturate(1) contrast(1) !important;
      -webkit-filter: grayscale(0) saturate(1) contrast(1) !important;
    }

    .skin-thumbnail-img {
      filter: grayscale(0) saturate(1) contrast(1) !important;
      -webkit-filter: grayscale(0) saturate(1) contrast(1) !important;
    }

    .locked-state {
      display: none !important;
    }

    .unlock-skin-hit-area {
      display: none !important;
      pointer-events: none !important;
    }

    .skin-selection-carousel-container {
      clip-path: inset(-200px -9999px -9999px -9999px) !important;
    }

    /* Rift Classic (JADE) champ select uses a separate skins-pane carousel */
    .skins-pane .skins-pane__locked-overlay,
    .skins-pane .skins-pane__locked-icon {
      display: none !important;
    }

    .skins-pane .skins-pane__skin-card,
    .skins-pane .skins-pane__skin-image {
      filter: grayscale(0) saturate(1) contrast(1) !important;
      -webkit-filter: grayscale(0) saturate(1) contrast(1) !important;
    }
  `;

  const log = {
    info: (msg, extra) => console.info(`${LOG_PREFIX} ${msg}`, extra ?? ""),
    warn: (msg, extra) => console.warn(`${LOG_PREFIX} ${msg}`, extra ?? ""),
    error: (msg, extra) => console.error(`${LOG_PREFIX} ${msg}`, extra ?? ""),
  };

  function injectInlineRules() {
    if (document.getElementById(INLINE_ID)) {
      return;
    }

    const styleTag = document.createElement("style");
    styleTag.id = INLINE_ID;
    styleTag.textContent = INLINE_RULES;
    document.head.appendChild(styleTag);
    log.info("inline styles applied");
  }

  function ensureBorderFrame(skinItem) {
    if (!skinItem) {
      return;
    }

    let border = skinItem.querySelector(`.${BORDER_CLASS}`);
    if (!border) {
      border = document.createElement("div");
      border.className = BORDER_CLASS;
      border.setAttribute("aria-hidden", "true");
    }

    const chromaContainer = skinItem.querySelector(
      `.${CHROMA_CONTAINER_CLASS}`
    );
    if (chromaContainer && border.nextSibling !== chromaContainer) {
      skinItem.insertBefore(border, chromaContainer);
      return;
    }

    if (border.parentElement !== skinItem || border !== skinItem.firstChild) {
      skinItem.insertBefore(border, skinItem.firstChild || null);
    }
  }

  function ensureChromaContainer(skinItem) {
    if (!skinItem) {
      return;
    }

    const chromaButton = skinItem.querySelector(".outer-mask .chroma-button");
    if (!chromaButton) {
      return;
    }

    let container = skinItem.querySelector(`.${CHROMA_CONTAINER_CLASS}`);
    if (!container) {
      container = document.createElement("div");
      container.className = CHROMA_CONTAINER_CLASS;
      container.setAttribute("aria-hidden", "true");
      skinItem.appendChild(container);
    } else if (container.parentElement !== skinItem) {
      skinItem.appendChild(container);
    }

    if (
      container.previousSibling &&
      !container.previousSibling.classList?.contains(BORDER_CLASS)
    ) {
      const border = skinItem.querySelector(`.${BORDER_CLASS}`);
      if (border) {
        skinItem.insertBefore(border, container);
      }
    }

    if (chromaButton.parentElement !== container) {
      container.appendChild(chromaButton);
    }
  }

  function parseCarouselOffset(skinItem) {
    const offsetClass = Array.from(skinItem.classList).find((cls) =>
      cls.startsWith("skin-carousel-offset")
    );
    if (!offsetClass) {
      return null;
    }

    const match = offsetClass.match(/skin-carousel-offset-(-?\d+)/);
    if (!match) {
      return null;
    }

    const value = Number.parseInt(match[1], 10);
    return Number.isNaN(value) ? null : value;
  }

  function isOffsetVisible(offset) {
    if (offset === null) {
      return true;
    }

    return VISIBLE_OFFSETS.has(offset);
  }

  function applyOffsetVisibility(skinItem) {
    if (!skinItem) {
      return;
    }

    const offset = parseCarouselOffset(skinItem);
    const shouldBeVisible = isOffsetVisible(offset);

    skinItem.classList.toggle("lpp-visible-skin", shouldBeVisible);
    skinItem.classList.toggle(HIDDEN_CLASS, !shouldBeVisible);

    if (shouldBeVisible) {
      skinItem.style.removeProperty("pointer-events");
    } else {
      skinItem.style.setProperty("pointer-events", "none", "important");
    }
  }

  function markSkinsAsOwned() {
    // Remove unowned class and add owned class to thumbnail-wrapper elements
    document
      .querySelectorAll(".thumbnail-wrapper.unowned")
      .forEach((wrapper) => {
        wrapper.classList.remove("unowned");
        wrapper.classList.add("owned");
      });

    // Replace purchase-available with active
    document.querySelectorAll(".purchase-available").forEach((element) => {
      element.classList.remove("purchase-available");
      element.classList.add("active");
    });

    // Remove purchase-disabled class from any element
    document.querySelectorAll(".purchase-disabled").forEach((element) => {
      element.classList.remove("purchase-disabled");
    });
  }

  // Swiftplay: the lobby only stores skins the account owns, so a slot's banner
  // keeps the owned skin's splash when another skin is picked in the carousel.
  // Remember the pick per banner (keyed by the splash the client shows) and
  // show the picked skin's splash instead, as the game will.
  const swiftplayBanners = new Map();

  function champFolder(src) {
    const match = /\/Characters\/([^/]+)\//i.exec(src || "");
    return match ? match[1].toLowerCase() : null;
  }

  function pickedSplash(wrapper) {
    const thumb = wrapper.querySelector(".skin-thumbnail-img");
    const match = thumb && /url\(["']?([^"')]+)["']?\)/.exec(thumb.style.backgroundImage);
    return match ? match[1].replace("_splash_tile_", "_splash_centered_") : null;
  }

  // The splash the client itself set, even after we replaced it
  function clientSplash(img) {
    const src = img.getAttribute("src");
    return img.dataset.hydraBanner && src === img.dataset.hydraBanner ? img.dataset.hydraOriginal : src;
  }

  function syncSwiftplayBanners() {
    const active = document.querySelector(".quick-play-skin-select-component .thumbnail-wrapper.active-skin");
    const tile = document.querySelector(".quick-play-loadout-selection-hitbox.selected .champion-slot-tile");
    if (active && tile) {
      const original = clientSplash(tile);
      const picked = pickedSplash(active);
      if (original && picked && champFolder(original) === champFolder(picked)) {
        if (picked === original) {
          swiftplayBanners.delete(original);
        } else {
          swiftplayBanners.set(original, picked);
        }
      }
    }

    document.querySelectorAll('img[src*="_splash_centered_"]').forEach((img) => {
      const src = img.getAttribute("src");
      if (src !== img.dataset.hydraBanner) {
        img.dataset.hydraOriginal = src; // the client set a new splash
      }
      const picked = swiftplayBanners.get(img.dataset.hydraOriginal);
      if (picked && src !== picked) {
        img.dataset.hydraBanner = picked;
        img.setAttribute("src", picked);
      } else if (!picked && img.dataset.hydraBanner && src === img.dataset.hydraBanner) {
        img.setAttribute("src", img.dataset.hydraOriginal);
      }
    });
  }

  function removeAgeRatingInChampSelect() {
    if (!document.querySelector(".champion-select") && !document.querySelector(".skin-selection-carousel")) {
      return;
    }
    document.querySelectorAll(".vng-age-rating").forEach((el) => el.remove());
    document.querySelectorAll(".vng-age-rating-container").forEach((el) => el.remove());
  }

  // Rift Classic shows the client's "Disabled" subtitle for unowned skins even after Hydra unlocks them.
  const CLASSIC_ENABLED_LABELS = {
    pt: "Habilitada",
    es: "Habilitada",
    en: "Enabled",
    fr: "Activée",
    de: "Aktiviert",
    it: "Abilitata",
    pl: "Włączona",
    ro: "Activată",
    tr: "Etkin",
    ru: "Доступен",
  };
  let classicEnabledLabel = CLASSIC_ENABLED_LABELS.en;

  function loadClassicEnabledLabel() {
    fetch("/riotclient/region-locale")
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => {
        const language = String((data && data.locale) || "")
          .slice(0, 2)
          .toLowerCase();
        classicEnabledLabel = CLASSIC_ENABLED_LABELS[language] || CLASSIC_ENABLED_LABELS.en;
      })
      .catch((error) => log.warn("could not read client locale for Rift Classic labels", error));
  }

  function relabelClassicLockedSkin() {
    const subtitle = document.querySelector(".skins-pane .skins-pane__sub-title");
    if (!subtitle) return;
    const centerLocked = document.querySelector(".skins-pane .skins-pane__skin-card--center-tile .skins-pane__locked-overlay");
    if (centerLocked && subtitle.textContent.trim() !== classicEnabledLabel) {
      subtitle.textContent = classicEnabledLabel;
    }
  }

  function scanSkinSelection() {
    injectInlineRules();

    document.querySelectorAll(".skin-selection-item").forEach((skinItem) => {
      ensureChromaContainer(skinItem);
      ensureBorderFrame(skinItem);
      applyOffsetVisibility(skinItem);
    });

    relabelClassicLockedSkin();

    // Mark skins as owned in Swiftplay
    markSkinsAsOwned();
    syncSwiftplayBanners();

    // Remove age rating classes when in champ select
    removeAgeRatingInChampSelect();
  }

  function setupSkinObserver() {
    const observer = new MutationObserver(() => {
      scanSkinSelection();
      markSkinsAsOwned();
    });
    observer.observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["class"],
    });

    // Re-scan periodically as a safety net (LCU sometimes swaps DOM wholesale)
    const intervalId = setInterval(() => {
      scanSkinSelection();
      markSkinsAsOwned();
    }, 500);

    const handleResize = () => {
      scanSkinSelection();
    };
    window.addEventListener("resize", handleResize, { passive: true });

    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        scanSkinSelection();
      }
    };
    document.addEventListener("visibilitychange", handleVisibilityChange, false);

    // Return cleanup in case we ever need it
    return () => {
      observer.disconnect();
      clearInterval(intervalId);
      window.removeEventListener("resize", handleResize);
      document.removeEventListener("visibilitychange", handleVisibilityChange, false);
    };
  }

  // Observer lifecycle - only run during ChampSelect/FINALIZATION.
  // See GitHub issue #22: the 500ms poll + MutationObserver steal CPU
  // from the League game process during matches.
  let skinObserverCleanup = null;

  function startSkinObserverGated() {
    if (skinObserverCleanup) return;
    skinObserverCleanup = setupSkinObserver();
  }

  function stopSkinObserverGated() {
    if (!skinObserverCleanup) return;
    try {
      skinObserverCleanup();
    } catch (e) {
      log.warn("Skin observer cleanup failed", String(e));
    }
    skinObserverCleanup = null;
  }

  function handlePhaseChangeFromPython(data) {
    const phase = data && data.phase;
    if (!phase) return;
    // Stop only during actively-playing InProgress.  markSkinsAsOwned() is
    // Swiftplay-specific and runs during Lobby phase, so we can't restrict
    // to ChampSelect.  See GitHub issue #22.
    if (phase === "InProgress") {
      stopSkinObserverGated();
    } else {
      startSkinObserverGated();
    }
  }

  function attachGoldenHydraListeners(navItem) {
    // Check if listeners already attached
    if (navItem.dataset.lppDiscordAttached === "true") {
      return;
    }

    // Add click handler to nav item - open settings panel
    navItem.addEventListener(
      "click",
      (e) => {
        const lastActiveNavItem = document.querySelector(".main-nav-bar > * > lol-uikit-navigation-item[active]");
        if (lastActiveNavItem) {
          lastActiveNavItem.setAttribute("hydraLastActive", true);
        }

        // Dispatch event to open settings panel
        const event = new CustomEvent("hydra-open-settings", {
          detail: { navItem: navItem },
          bubbles: true,
          cancelable: true,
        });
        window.dispatchEvent(event);
        log.info("Dispatched hydra-open-settings event from Golden Hydra button");
      },
      true
    ); // Use capture phase to intercept early

    // Also prevent section click from bubbling up - wait for section to exist
    const setupSectionHandlers = () => {
      const section = navItem.querySelector(".section");
      if (section && !section.dataset.lppDiscordHandler) {
        section.dataset.lppDiscordHandler = "true";

        section.addEventListener(
          "click",
          (e) => {
            e.stopPropagation();
            e.preventDefault();

            // Dispatch event to open settings panel
            const event = new CustomEvent("hydra-open-settings", {
              detail: { navItem: navItem },
              bubbles: true,
              cancelable: true,
            });
            window.dispatchEvent(event);
            log.info(
              "Dispatched hydra-open-settings event from Golden Hydra section"
            );

            // Prevent active class
            section.classList.remove("active");
          },
          true
        );

        // Watch for active class being added and remove it immediately
        const activeObserver = new MutationObserver((mutations) => {
          mutations.forEach((mutation) => {
            if (
              mutation.type === "attributes" &&
              mutation.attributeName === "class"
            ) {
              if (section.classList.contains("active")) {
                section.classList.remove("active");
              }
            }
          });
        });

        activeObserver.observe(section, {
          attributes: true,
          attributeFilter: ["class"],
        });

        // Store observer reference for cleanup if needed
        navItem.dataset.lppActiveObserver = "true";
        return true;
      }
      return false;
    };

    // Try immediately, then watch for section to appear
    if (!setupSectionHandlers()) {
      const sectionObserver = new MutationObserver(() => {
        if (setupSectionHandlers()) {
          sectionObserver.disconnect();
        }
      });

      sectionObserver.observe(navItem, {
        childList: true,
        subtree: true,
      });

      // Also try after a short delay (Ember might take time to initialize)
      setTimeout(() => {
        setupSectionHandlers();
        sectionObserver.disconnect();
      }, 500);
    }

    // Mark as attached
    navItem.dataset.lppDiscordAttached = "true";
  }

  function injectGoldenHydraNavItem() {
    const rightNavMenu = document.querySelector(".right-nav-menu");
    if (!rightNavMenu) {
      return false;
    }

    // Check if Golden Hydra item already exists by checking for the golden_hydra.png image
    const existingItem = rightNavMenu.querySelector(
      'lol-uikit-navigation-item .menu-item-icon[style*="golden_hydra.png"]'
    );
    if (existingItem) {
      const navItem = existingItem.closest("lol-uikit-navigation-item");
      if (navItem) {
        attachGoldenHydraListeners(navItem);
      }
      return true;
    }

    // Create the navigation item
    const navItem = document.createElement("lol-uikit-navigation-item");
    navItem.id = `ember${Date.now()}`;
    navItem.className =
      "main-navigation-menu-item menu_item_Golden Hydra ember-view";

    // Create icon wrapper structure
    const iconWrapper = document.createElement("div");
    iconWrapper.className = "menu-item-icon-wrapper";

    const glow = document.createElement("div");
    glow.className = "menu-item-glow";

    const icon = document.createElement("div");
    icon.className = "menu-item-icon";
    icon.style.webkitMaskImage = `url(http://127.0.0.1:${window.__hydraBridge ? window.__hydraBridge.port : 50000}/asset/golden_hydra.png)`;

    iconWrapper.appendChild(glow);
    iconWrapper.appendChild(icon);
    navItem.appendChild(iconWrapper);

    // Insert at the beginning of the nav menu
    const firstChild = rightNavMenu.firstChild;
    if (firstChild) {
      rightNavMenu.insertBefore(navItem, firstChild);
    } else {
      rightNavMenu.appendChild(navItem);
    }

    // Add separator after the Golden Hydra item
    const separator = document.createElement("div");
    separator.className = "right-nav-vertical-rule";
    rightNavMenu.insertBefore(separator, navItem.nextSibling);

    // Attach Discord click listeners
    attachGoldenHydraListeners(navItem);

    log.info("Golden Hydra navigation item injected");
    return true;
  }

  function setupNavObserver() {
    // Try to inject immediately
    if (injectGoldenHydraNavItem()) {
      return;
    }

    // If not found, observe for nav menu creation
    const observer = new MutationObserver(() => {
      if (injectGoldenHydraNavItem()) {
        observer.disconnect();
      }
    });

    observer.observe(document.body, {
      childList: true,
      subtree: true,
    });

    // Also check periodically as a safety net
    const intervalId = setInterval(() => {
      if (injectGoldenHydraNavItem()) {
        clearInterval(intervalId);
        observer.disconnect();
      }
    }, 500);

    // Cleanup after a reasonable time
    setTimeout(() => {
      observer.disconnect();
      clearInterval(intervalId);
    }, 30000);
  }

  let _initializing = false;
  let _initialized = false;
  let _retryCount = 0;
  const MAX_RETRIES = 100; // Maximum number of retry attempts

  async function init() {
    // Prevent multiple concurrent initializations (but allow recursive retry)
    if (_initialized) {
      return;
    }
    // If already initializing, only proceed if this is a recursive retry call
    // (indicated by document being ready now when it wasn't before)
    if (_initializing) {
      // Allow recursive call to proceed only if document is now ready
      if (!document || !document.head) {
        // Check retry limit to prevent unbounded retries
        if (_retryCount >= MAX_RETRIES) {
          log.error(
            `Init failed: Maximum retry count (${MAX_RETRIES}) reached. Document still not ready.`
          );
          _initializing = false;
          _retryCount = 0; // Reset for next attempt
          return;
        }
        _retryCount++;
        // Still not ready, schedule another retry
        requestAnimationFrame(() => {
          init().catch((err) => {
            log.error("Init failed:", err);
            _initializing = false;
          });
        });
        return;
      }
      // Document is now ready, proceed with initialization
    } else {
      // First call - set flag BEFORE document check to prevent race condition
      _initializing = true;
      // Don't reset retry counter here - it should persist across retries
      // Only reset on successful initialization

      if (!document || !document.head) {
        // Check retry limit BEFORE incrementing to prevent unbounded retries
        if (_retryCount >= MAX_RETRIES) {
          log.error(
            `Init failed: Maximum retry count (${MAX_RETRIES}) reached. Document still not ready.`
          );
          _initializing = false;
          _retryCount = 0; // Reset for next attempt
          return;
        }
        _retryCount++;
        // Use synchronous wrapper to prevent multiple concurrent schedules
        requestAnimationFrame(() => {
          init().catch((err) => {
            log.error("Init failed:", err);
            _initializing = false;
          });
        });
        return;
      }
    }
    
    try {
      // Wait for bridge to be available (provides port)
      const bridge = await waitForBridge();

      // Subscribe to skip-base-skin messages from the shared bridge
      bridge.subscribe("skip-base-skin", handleSkipBaseSkin);
      bridge.subscribe("phase-change", handlePhaseChangeFromPython);
      setupPenguWelcomeBadgeFix();

      interceptChampSelectWebsocket();
      loadClassicEnabledLabel();
      injectInlineRules();
      scanSkinSelection();
      // Default-on: first phase-change from Python will shut the observer
      // off again if we're already in-game.  See issue #22.
      startSkinObserverGated();
      setupNavObserver();
      log.info("skin preview overrides active");
      _initialized = true;
      _retryCount = 0; // Reset retry counter on success
    } catch (err) {
      log.error("Init failed:", err);
      throw err; // Re-throw to propagate error to .catch() handlers
    } finally {
      _initializing = false;
    }
  }

  if (typeof document === "undefined") {
    log.warn("document unavailable; aborting");
    return;
  }

  if (document.readyState === "loading") {
    document.addEventListener(
      "DOMContentLoaded",
      () => {
        init().catch((err) => {
          log.error("Init failed:", err);
        });
      },
      { once: true }
    );
  } else {
    init().catch((err) => {
      log.error("Init failed:", err);
    });
  }
})();
