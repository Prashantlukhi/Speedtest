// background.js — Speed Monitor Chrome Extension
// Polls local API every 60s and updates the badge

const API = "http://localhost:5000/api/current";

async function updateBadge() {
  try {
    const resp = await fetch(API, { signal: AbortSignal.timeout(4000) });
    const data = await resp.json();
    const l = data.latest;

    if (!l) {
      chrome.action.setBadgeText({ text: "…" });
      chrome.action.setBadgeBackgroundColor({ color: "#8891aa" });
      return;
    }

    if (!l.has_internet) {
      chrome.action.setBadgeText({ text: "OFF" });
      chrome.action.setBadgeBackgroundColor({ color: "#ff5b5b" });
    } else if (l.is_low_speed) {
      const spd = l.download_mbps ? l.download_mbps.toFixed(0) : "?";
      chrome.action.setBadgeText({ text: spd + "M" });
      chrome.action.setBadgeBackgroundColor({ color: "#f5c842" });
    } else if (l.download_mbps) {
      const spd = l.download_mbps.toFixed(0);
      chrome.action.setBadgeText({ text: spd + "M" });
      chrome.action.setBadgeBackgroundColor({ color: "#22d17a" });
    } else {
      // Ping-only reading — just show connected
      chrome.action.setBadgeText({ text: "OK" });
      chrome.action.setBadgeBackgroundColor({ color: "#22d17a" });
    }
  } catch (e) {
    // Monitor not running
    chrome.action.setBadgeText({ text: "—" });
    chrome.action.setBadgeBackgroundColor({ color: "#ff5b5b" });
  }
}

// Run immediately and then every 60 seconds
chrome.alarms.create("poll", { periodInMinutes: 1 });
chrome.alarms.onAlarm.addListener(alarm => {
  if (alarm.name === "poll") updateBadge();
});

// On install / startup
chrome.runtime.onInstalled.addListener(updateBadge);
chrome.runtime.onStartup.addListener(updateBadge);
updateBadge();
