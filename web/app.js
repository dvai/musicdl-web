const localCovers = [
  "./assets/cover-aurora.svg",
  "./assets/cover-neon.svg",
  "./assets/cover-pulse.svg",
  "./assets/cover-echo.svg"
];

const resultsBody = document.querySelector("#resultsBody");
const searchInput = document.querySelector("#searchInput");
const searchButton = document.querySelector("#searchButton");
const downloadButton = document.querySelector("#downloadButton");
const appStatus = document.querySelector("#appStatus");
const downloadStatus = document.querySelector("#downloadStatus");
const downloadMeter = document.querySelector("#downloadMeter");
const jobList = document.querySelector("#jobList");
const clearJobsButton = document.querySelector("#clearJobsButton");
const sidebarDownloadDir = document.querySelector("#sidebarDownloadDir");
const chooseDirButton = document.querySelector("#chooseDirButton");
const downloadSettingsButton = document.querySelector("#downloadSettingsButton");
const selectAllBox = document.querySelector("#selectAllBox");
const searchLimitSelect = document.querySelector("#searchLimitSelect");
const pageSizeSelect = document.querySelector("#pageSizeSelect");
const resultsSummary = document.querySelector("#resultsSummary");
const prevPageButton = document.querySelector("#prevPageButton");
const nextPageButton = document.querySelector("#nextPageButton");
const pageIndicator = document.querySelector("#pageIndicator");
const bulkBar = document.querySelector("#bulkBar");
const bulkCount = document.querySelector("#bulkCount");
const bulkDir = document.querySelector("#bulkDir");
const clearSelectionButton = document.querySelector("#clearSelectionButton");
const bulkDownloadButton = document.querySelector("#bulkDownloadButton");
const dirDialog = document.querySelector("#dirDialog");
const downloadDirInput = document.querySelector("#downloadDirInput");
const browserDirButton = document.querySelector("#browserDirButton");
const browserDirStatus = document.querySelector("#browserDirStatus");
const closeDirDialogButton = document.querySelector("#closeDirDialogButton");
const useDefaultDirButton = document.querySelector("#useDefaultDirButton");
const confirmDirButton = document.querySelector("#confirmDirButton");
const formatDialog = document.querySelector("#formatDialog");
const closeFormatDialogButton = document.querySelector("#closeFormatDialogButton");
const chooseFlacButton = document.querySelector("#chooseFlacButton");
const chooseMp3Button = document.querySelector("#chooseMp3Button");
const chips = [...document.querySelectorAll(".source-chip")];
const segmentedButtons = [...document.querySelectorAll(".segmented button")];
const navItems = [...document.querySelectorAll(".nav-item[data-view]")];
const searchViewNodes = [...document.querySelectorAll(".search-view")];
const playlistView = document.querySelector("#playlistView");
const neteaseUidInput = document.querySelector("#neteaseUidInput");
const neteaseCookieInput = document.querySelector("#neteaseCookieInput");
const qqUinInput = document.querySelector("#qqUinInput");
const qqCookieInput = document.querySelector("#qqCookieInput");
const saveNeteaseAccountButton = document.querySelector("#saveNeteaseAccountButton");
const saveQqAccountButton = document.querySelector("#saveQqAccountButton");
const loadNeteasePlaylistsButton = document.querySelector("#loadNeteasePlaylistsButton");
const loadQqPlaylistsButton = document.querySelector("#loadQqPlaylistsButton");
const neteasePlaylistList = document.querySelector("#neteasePlaylistList");
const qqPlaylistList = document.querySelector("#qqPlaylistList");
const neteaseAccountBadge = document.querySelector("#neteaseAccountBadge");
const qqAccountBadge = document.querySelector("#qqAccountBadge");

let apiOnline = false;
let tracks = [];
let selectedTrack = null;
let selectedQuality = "全部";
let selectedIds = new Set();
let currentPage = 1;
let pageSize = 20;
let lastSearchMeta = { total: 0, limitPerSource: 50, counts: {} };
let downloadDir = localStorage.getItem("musicdl.downloadDir") || "musicdl_outputs";
let defaultDownloadDir = "musicdl_outputs";
let pendingDirResolver = null;
let pendingFormatResolver = null;
let jobs = [];
let browserDirHandle = null;
let browserDirName = localStorage.getItem("musicdl.browserDirName") || "";
let accountState = {};

const directoryDb = {
  name: "musicdl-web-ui",
  store: "handles",
  key: "download-directory"
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function shortenPath(path) {
  const text = String(path || "musicdl_outputs");
  if (text.length <= 34) return text;
  return `${text.slice(0, 16)}...${text.slice(-15)}`;
}

function displayTargetDir() {
  return browserDirHandle ? `浏览器目录：${browserDirName || browserDirHandle.name}` : downloadDir;
}

function formatLabelFor(outputFormat) {
  if (outputFormat === "mp3") return "MP3";
  if (outputFormat === "flac") return "FLAC";
  return "原格式";
}

function platformName(platform) {
  return platform === "netease" ? "网易云" : "QQ 音乐";
}

function platformSourceName(platform) {
  return platform === "netease" ? "NeteaseMusicClient" : "QQMusicClient";
}

function resetQualityFilter() {
  selectedQuality = "全部";
  segmentedButtons.forEach((button) => button.classList.toggle("active", button.textContent.trim() === "全部"));
}

function switchView(view) {
  const targetView = view === "playlists" ? "playlists" : "search";
  searchViewNodes.forEach((node) => {
    node.hidden = targetView !== "search";
  });
  playlistView.hidden = targetView !== "playlists";
  navItems.forEach((item) => item.classList.toggle("active", item.dataset.view === targetView));

  if (view === "downloads") {
    switchView("search");
    document.querySelector(".download-panel")?.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  if (view === "settings") chooseDirButton.click();
}

function selectedSources() {
  return chips
    .filter((chip) => chip.querySelector("input").checked)
    .map((chip) => chip.querySelector("input").value);
}

function setStatus(message, type = "info") {
  appStatus.classList.toggle("error", type === "error");
  appStatus.innerHTML = message;
}

function normalizeTrack(track, index = 0) {
  return {
    ...track,
    cover: track.cover || localCovers[index % localCovers.length],
    quality: (track.quality || "audio").toUpperCase(),
    title: track.title || "未命名歌曲",
    artist: track.artist || "未知歌手",
    album: track.album || "未知专辑",
    duration: track.duration || "--:--",
    size: track.size || "--"
  };
}

function trackById(id) {
  return tracks.find((track) => track.id === id);
}

function visibleTracks() {
  const keyword = searchInput.value.trim().toLowerCase();
  const sources = selectedSources();
  return tracks.filter((track) => {
    const sourceMatch = sources.length === 0 || sources.includes(track.source);
    const qualityMatch = selectedQuality === "全部" || track.quality === selectedQuality || (selectedQuality === "无损" && ["FLAC", "HI-RES", "WAV", "APE"].includes(track.quality)) || (selectedQuality === "高码率" && ["AAC", "MP3", "M4A"].includes(track.quality));
    const keywordMatch = apiOnline || !keyword || `${track.title} ${track.artist} ${track.album}`.toLowerCase().includes(keyword);
    return sourceMatch && qualityMatch && keywordMatch;
  });
}

function pageCountFor(items) {
  return Math.max(1, Math.ceil(items.length / pageSize));
}

function pagedTracks(items) {
  const pageCount = pageCountFor(items);
  currentPage = Math.min(Math.max(1, currentPage), pageCount);
  const start = (currentPage - 1) * pageSize;
  return items.slice(start, start + pageSize);
}

function visibleDownloadableTracks() {
  return pagedTracks(visibleTracks()).filter((track) => track.downloadable);
}

function renderResults() {
  const filtered = visibleTracks();
  const pageItems = pagedTracks(filtered);
  resultsBody.innerHTML = "";

  if (filtered.length === 0) {
    const row = document.createElement("tr");
    row.innerHTML = '<td colspan="6" class="empty-results">输入关键词后开始搜索。</td>';
    resultsBody.appendChild(row);
    syncPaginationUI(filtered);
    syncSelectionUI();
    return;
  }

  pageItems.forEach((track) => {
    const checked = selectedIds.has(track.id);
    const row = document.createElement("tr");
    row.className = track.id === selectedTrack?.id ? "selected" : "";
    row.innerHTML = `
      <td class="select-col">
        <label class="check-control" title="选择 ${escapeHtml(track.title)}">
          <input class="row-check" type="checkbox" data-id="${escapeHtml(track.id)}" aria-label="选择 ${escapeHtml(track.title)}" ${checked ? "checked" : ""} ${track.downloadable ? "" : "disabled"}>
          <span></span>
        </label>
      </td>
      <td>
        <div class="song-cell">
          <img src="${escapeHtml(track.cover)}" alt="">
          <strong>${escapeHtml(track.title)}</strong>
        </div>
      </td>
      <td>${escapeHtml(track.artist)}</td>
      <td><span class="quality-pill">${escapeHtml(track.quality)}</span></td>
      <td>${escapeHtml(track.source)}</td>
      <td>
        <button class="row-action" type="button" title="下载这一首" aria-label="下载 ${escapeHtml(track.title)}" ${track.downloadable ? "" : "disabled"}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m0 0 4-4m-4 4-4-4M4 19h16"/></svg>
        </button>
      </td>
    `;
    row.addEventListener("click", (event) => {
      if (event.target.closest("button, input, label")) return;
      selectedTrack = track;
      updateInspector(track);
      renderResults();
    });
    row.querySelector(".row-check").addEventListener("change", (event) => {
      setTrackSelected(track.id, event.target.checked);
    });
    row.querySelector(".row-action").addEventListener("click", (event) => {
      event.stopPropagation();
      downloadTracks([track]);
    });
    resultsBody.appendChild(row);
  });
  syncPaginationUI(filtered);
  syncSelectionUI();
}

function syncPaginationUI(filtered = visibleTracks()) {
  const pageCount = pageCountFor(filtered);
  const start = filtered.length === 0 ? 0 : (currentPage - 1) * pageSize + 1;
  const end = Math.min(filtered.length, currentPage * pageSize);
  const sourceText = Object.entries(lastSearchMeta.counts || {})
    .map(([source, count]) => `${source.replace("MusicClient", "")}: ${count}`)
    .join(" / ");
  resultsSummary.textContent = filtered.length
    ? `显示 ${start}-${end} / ${filtered.length} 首；每源最多加载 ${lastSearchMeta.limitPerSource || searchLimitSelect.value} 首${sourceText ? `（${sourceText}）` : ""}`
    : "暂无搜索结果";
  pageIndicator.textContent = `${currentPage} / ${pageCount}`;
  prevPageButton.disabled = currentPage <= 1;
  nextPageButton.disabled = currentPage >= pageCount;
}

function updateInspector(track) {
  if (!track) {
    document.querySelector("#inspectTitle").textContent = "未选择歌曲";
    document.querySelector("#inspectCover").src = "./assets/cover-aurora.svg";
    document.querySelector("#inspectArtist").textContent = "--";
    document.querySelector("#inspectAlbum").textContent = "--";
    document.querySelector("#inspectDuration").textContent = "--";
    document.querySelector("#inspectSize").textContent = "--";
    downloadButton.disabled = true;
    return;
  }
  document.querySelector("#inspectTitle").textContent = track.title;
  document.querySelector("#inspectCover").src = track.cover;
  document.querySelector("#inspectArtist").textContent = track.artist;
  document.querySelector("#inspectAlbum").textContent = track.album;
  document.querySelector("#inspectDuration").textContent = track.duration;
  document.querySelector("#inspectSize").textContent = track.size;
  downloadButton.disabled = !track.downloadable;
}

function setTrackSelected(id, checked) {
  if (checked) selectedIds.add(id);
  else selectedIds.delete(id);
  syncSelectionUI();
}

function clearSelection() {
  selectedIds.clear();
  renderResults();
}

function selectAllVisible(checked) {
  visibleDownloadableTracks().forEach((track) => {
    if (checked) selectedIds.add(track.id);
    else selectedIds.delete(track.id);
  });
  renderResults();
}

function selectedTracks() {
  return [...selectedIds].map(trackById).filter((track) => track?.downloadable);
}

function syncSelectionUI() {
  const selected = selectedTracks();
  const visibleDownloadable = visibleDownloadableTracks();
  const selectedVisible = visibleDownloadable.filter((track) => selectedIds.has(track.id));

  bulkBar.hidden = selected.length === 0;
  bulkCount.textContent = `已选择 ${selected.length} 首`;
  bulkDir.textContent = `保存到 ${shortenPath(displayTargetDir())}`;
  bulkDir.title = displayTargetDir();
  bulkDownloadButton.disabled = selected.length === 0 || !apiOnline;
  sidebarDownloadDir.textContent = shortenPath(displayTargetDir());
  sidebarDownloadDir.title = displayTargetDir();

  selectAllBox.disabled = visibleDownloadable.length === 0;
  selectAllBox.checked = visibleDownloadable.length > 0 && selectedVisible.length === visibleDownloadable.length;
  selectAllBox.indeterminate = selectedVisible.length > 0 && selectedVisible.length < visibleDownloadable.length;
}

function upsertJob(job) {
  const index = jobs.findIndex((item) => item.id === job.id);
  if (index >= 0) jobs[index] = { ...jobs[index], ...job };
  else jobs.unshift(job);
  jobs = jobs.slice(0, 8);
  renderJobs();
}

function renderJobs() {
  if (jobs.length === 0) {
    jobList.innerHTML = '<p class="empty-jobs">暂无下载任务</p>';
    return;
  }
  jobList.innerHTML = jobs.map((job) => {
    const statusLabel = {
      queued: "排队中",
      running: "下载中",
      done: "已完成",
      error: "失败"
    }[job.status] || job.status || "未知";
    const formatLabel = formatLabelFor(job.outputFormat);
    return `
      <article class="job-item ${escapeHtml(job.status || "")}">
        <div>
          <strong>${escapeHtml(job.title || `${job.total || 0} 首歌曲`)}</strong>
          <small title="${escapeHtml(job.finalDir || job.downloadDir || displayTargetDir())}">${escapeHtml(shortenPath(job.finalDir || job.downloadDir || displayTargetDir()))} · ${escapeHtml(formatLabel)}</small>
        </div>
        <span>${escapeHtml(statusLabel)}</span>
      </article>
    `;
  }).join("");
}

function openDirectoryDb() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(directoryDb.name, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(directoryDb.store);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function saveBrowserDirHandle(handle) {
  const db = await openDirectoryDb();
  await new Promise((resolve, reject) => {
    const tx = db.transaction(directoryDb.store, "readwrite");
    tx.objectStore(directoryDb.store).put(handle, directoryDb.key);
    tx.oncomplete = resolve;
    tx.onerror = () => reject(tx.error);
  });
  db.close();
}

async function loadBrowserDirHandle() {
  if (!("indexedDB" in window)) return null;
  try {
    const db = await openDirectoryDb();
    const handle = await new Promise((resolve, reject) => {
      const tx = db.transaction(directoryDb.store, "readonly");
      const request = tx.objectStore(directoryDb.store).get(directoryDb.key);
      request.onsuccess = () => resolve(request.result || null);
      request.onerror = () => reject(request.error);
    });
    db.close();
    return handle;
  } catch {
    return null;
  }
}

async function ensureBrowserDirPermission() {
  if (!browserDirHandle) return false;
  const options = { mode: "readwrite" };
  if ((await browserDirHandle.queryPermission(options)) === "granted") return true;
  return (await browserDirHandle.requestPermission(options)) === "granted";
}

function updateBrowserDirStatus() {
  if (!("showDirectoryPicker" in window)) {
    browserDirButton.disabled = true;
    browserDirStatus.textContent = "当前浏览器不支持目录选择，将使用后端保存路径。";
    return;
  }
  if (browserDirHandle) {
    browserDirStatus.textContent = `已授权浏览器目录：${browserDirName || browserDirHandle.name}`;
    return;
  }
  browserDirStatus.textContent = "可调用系统目录选择器；授权后会记住这个目录。";
}

function applyAccountConfig(accounts = {}) {
  accountState = accounts || {};
  const netease = accountState.netease || {};
  const qq = accountState.qq || {};

  if (netease.uid && !neteaseUidInput.value) neteaseUidInput.value = netease.uid;
  if (qq.uin && !qqUinInput.value) qqUinInput.value = qq.uin;

  neteaseAccountBadge.textContent = netease.uid || netease.hasCookies ? "已关联" : "未关联";
  qqAccountBadge.textContent = qq.uin || qq.hasCookies ? "已关联" : "未关联";
  neteaseAccountBadge.classList.toggle("muted", !(netease.uid || netease.hasCookies));
  qqAccountBadge.classList.toggle("muted", !(qq.uin || qq.hasCookies));
}

function accountPayload(platform) {
  if (platform === "netease") {
    return {
      platform,
      uid: neteaseUidInput.value.trim(),
      cookies: neteaseCookieInput.value.trim()
    };
  }
  return {
    platform,
    uin: qqUinInput.value.trim(),
    cookies: qqCookieInput.value.trim()
  };
}

function playlistListElement(platform) {
  return platform === "netease" ? neteasePlaylistList : qqPlaylistList;
}

function setPlaylistLoading(platform, message) {
  playlistListElement(platform).innerHTML = `<p class="empty-results">${escapeHtml(message)}</p>`;
}

async function saveAccount(platform) {
  if (!apiOnline) {
    setStatus("<strong>后端未连接</strong> 请先启动本地 musicdl Web 服务", "error");
    return false;
  }
  const payload = accountPayload(platform);
  if (!payload.cookies) delete payload.cookies;
  if (!payload.uid && !payload.uin && !payload.cookies) {
    setStatus(`<strong>无法关联${platformName(platform)}</strong> 请填写账号 ID、主页链接或 Cookie`, "error");
    return false;
  }

  const button = platform === "netease" ? saveNeteaseAccountButton : saveQqAccountButton;
  button.disabled = true;
  try {
    const response = await fetch("/api/accounts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || "关联失败");
    applyAccountConfig(data.config?.accounts || {});
    if (platform === "netease") neteaseCookieInput.value = "";
    else qqCookieInput.value = "";
    setStatus(`<strong>${platformName(platform)}已关联</strong> 现在可以获取歌单`);
    return true;
  } catch (error) {
    setStatus(`<strong>关联失败</strong> ${escapeHtml(error.message)}`, "error");
    return false;
  } finally {
    button.disabled = false;
  }
}

async function loadPlaylists(platform) {
  if (!apiOnline) {
    setStatus("<strong>后端未连接</strong> 请先启动本地 musicdl Web 服务", "error");
    return;
  }
  const payload = accountPayload(platform);
  const account = accountState[platform] || {};
  if (!payload.uid && !payload.uin && !payload.cookies && !account.uid && !account.uin && !account.hasCookies) {
    const saved = await saveAccount(platform);
    if (!saved) return;
  }

  const button = platform === "netease" ? loadNeteasePlaylistsButton : loadQqPlaylistsButton;
  button.disabled = true;
  setPlaylistLoading(platform, `正在获取${platformName(platform)}歌单...`);
  try {
    const response = await fetch("/api/playlists", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || "获取歌单失败");
    renderPlaylists(platform, data.items || []);
    setStatus(`<strong>歌单已加载</strong> ${platformName(platform)}共 ${data.items?.length || 0} 个歌单`);
  } catch (error) {
    setPlaylistLoading(platform, `${platformName(platform)}歌单获取失败：${error.message}`);
    setStatus(`<strong>歌单获取失败</strong> ${escapeHtml(error.message)}`, "error");
  } finally {
    button.disabled = false;
  }
}

function renderPlaylists(platform, playlists) {
  const list = playlistListElement(platform);
  if (!playlists.length) {
    list.innerHTML = `<p class="empty-results">没有获取到${platformName(platform)}歌单。</p>`;
    return;
  }
  list.innerHTML = "";
  playlists.forEach((playlist) => {
    const card = document.createElement("article");
    card.className = "playlist-card";
    card.innerHTML = `
      <button class="playlist-main" type="button">
        <img src="${escapeHtml(playlist.cover || localCovers[platform === "netease" ? 1 : 2])}" alt="">
        <span>
          <strong>${escapeHtml(playlist.title)}</strong>
          <small>${escapeHtml(platformName(platform))} · ${Number(playlist.count || 0)} 首</small>
        </span>
      </button>
    `;
    card.querySelector(".playlist-main").addEventListener("click", () => previewPlaylist(platform, playlist));
    list.appendChild(card);
  });
}

async function previewPlaylist(platform, playlist) {
  if (!apiOnline) {
    setStatus("<strong>后端未连接</strong> 请先启动本地 musicdl Web 服务", "error");
    return;
  }
  setStatus(`<strong>正在读取歌单</strong> ${escapeHtml(playlist.title)}`);
  try {
    const response = await fetch("/api/playlists/tracks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ platform, url: playlist.url })
    });
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || "读取歌单失败");

    tracks = (data.items || []).map(normalizeTrack);
    selectedTrack = tracks[0] || null;
    selectedIds = new Set();
    currentPage = 1;
    resetQualityFilter();
    lastSearchMeta = {
      total: tracks.length,
      limitPerSource: tracks.length,
      counts: { [platformSourceName(platform)]: tracks.length }
    };
    switchView("search");
    renderResults();
    updateInspector(selectedTrack);

    if (!tracks.length) {
      setStatus(`<strong>歌单为空</strong> ${escapeHtml(playlist.title)}`, "error");
      return;
    }
    setStatus(`<strong>歌单已显示</strong> 共 ${tracks.length} 首；可单首下载或勾选后批量下载`);
  } catch (error) {
    setStatus(`<strong>歌单读取失败</strong> ${escapeHtml(error.message)}`, "error");
  }
}

async function chooseBrowserDirectory() {
  if (!("showDirectoryPicker" in window)) {
    setStatus("<strong>浏览器不支持</strong> 请使用 Chrome 或 Edge 的本地地址打开", "error");
    updateBrowserDirStatus();
    return null;
  }
  const handle = await window.showDirectoryPicker({ mode: "readwrite" });
  browserDirHandle = handle;
  browserDirName = handle.name;
  localStorage.setItem("musicdl.browserDirName", browserDirName);
  await saveBrowserDirHandle(handle);
  localStorage.setItem("musicdl.downloadDirConfirmed", "true");
  updateBrowserDirStatus();
  syncSelectionUI();
  return handle;
}

function filenameFromDownload(download, index) {
  const rawPath = download?._save_path || download?.save_path || download?.path || download?.name || `${download?.song_name || `musicdl-${index + 1}`}.${download?.ext || "audio"}`;
  return String(rawPath).split(/[\\/]/).pop() || `musicdl-${index + 1}.audio`;
}

async function copyJobFilesToBrowserDirectory(job) {
  const files = Array.isArray(job.files) ? job.files : job.downloads;
  if (!browserDirHandle || job.status !== "done" || !Array.isArray(files)) return;
  if (!(await ensureBrowserDirPermission())) {
    setStatus("<strong>需要目录权限</strong> 浏览器目录授权已失效，请重新选择保存目录", "error");
    return;
  }
  downloadStatus.textContent = `正在写入浏览器目录：${files.length} 个文件`;
  for (const [index, download] of files.entries()) {
    const response = await fetch(`/api/jobs/${job.id}/files/${index}`);
    if (!response.ok) throw new Error(`文件写入失败：${filenameFromDownload(download, index)}`);
    const fileHandle = await browserDirHandle.getFileHandle(filenameFromDownload(download, index), { create: true });
    const fileWritable = await fileHandle.createWritable();
    if (response.body?.pipeTo) await response.body.pipeTo(fileWritable);
    else {
      await fileWritable.write(await response.blob());
      await fileWritable.close();
    }
  }
  const finalDir = `浏览器目录：${browserDirName || browserDirHandle.name}`;
  upsertJob({ ...job, finalDir });
  setStatus(`<strong>已保存到浏览器目录</strong> ${escapeHtml(browserDirName || browserDirHandle.name)}`);
}

function applyDownloadDir(path, remember = true) {
  downloadDir = path || defaultDownloadDir;
  if (remember) {
    localStorage.setItem("musicdl.downloadDir", downloadDir);
    localStorage.setItem("musicdl.downloadDirConfirmed", "true");
  }
  syncSelectionUI();
}

async function persistDownloadDir(path) {
  applyDownloadDir(path);
  if (!apiOnline) return;
  const response = await fetch("/api/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ downloadDir })
  });
  const data = await response.json();
  if (!response.ok || !data.ok) throw new Error(data.error || "保存目录失败");
  applyDownloadDir(data.config.downloadDir);
}

function openDirDialog({ required = false } = {}) {
  downloadDirInput.value = downloadDir || defaultDownloadDir;
  dirDialog.hidden = false;
  window.setTimeout(() => downloadDirInput.focus(), 0);
  return new Promise((resolve) => {
    pendingDirResolver = (value) => {
      dirDialog.hidden = true;
      pendingDirResolver = null;
      resolve(value);
    };
    dirDialog.dataset.required = required ? "true" : "false";
  });
}

function closeDirDialog(value = null) {
  if (!pendingDirResolver) return;
  if (dirDialog.dataset.required === "true" && !value) {
    pendingDirResolver(null);
    return;
  }
  pendingDirResolver(value);
}

async function ensureDownloadDir() {
  const confirmed = localStorage.getItem("musicdl.downloadDirConfirmed") === "true";
  if (confirmed && (browserDirHandle || downloadDir)) return downloadDir;
  const chosen = await openDirDialog({ required: true });
  if (!chosen) return null;
  await persistDownloadDir(chosen);
  return downloadDir;
}

function openFormatDialog() {
  formatDialog.hidden = false;
  window.setTimeout(() => chooseFlacButton.focus(), 0);
  return new Promise((resolve) => {
    pendingFormatResolver = (value) => {
      formatDialog.hidden = true;
      pendingFormatResolver = null;
      resolve(value);
    };
  });
}

function closeFormatDialog(value = null) {
  if (!pendingFormatResolver) return;
  pendingFormatResolver(value);
}

async function searchRealMusic() {
  const keyword = searchInput.value.trim();
  if (!keyword) {
    setStatus("<strong>请输入搜索关键词</strong>", "error");
    return;
  }

  setStatus("<strong>搜索中...</strong> 正在调用 musicdl 音源");
  searchButton.disabled = true;
  searchInput.disabled = true;
  currentPage = 1;
  clearSelection();
  try {
    const response = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ keyword, sources: selectedSources(), limitPerSource: searchLimitSelect.value })
    });
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || "搜索失败");

    tracks = data.items.map(normalizeTrack);
    lastSearchMeta = { total: tracks.length, limitPerSource: data.limitPerSource, counts: data.counts || {} };
    selectedTrack = tracks[0] || null;
    renderResults();
    if (selectedTrack) updateInspector(selectedTrack);
    setStatus(`<strong>搜索完成</strong> 找到 ${tracks.length} 首可下载歌曲`);
  } catch (error) {
    setStatus(`<strong>搜索失败</strong> ${escapeHtml(error.message)}`, "error");
  } finally {
    searchButton.disabled = false;
    searchInput.disabled = false;
  }
}

async function downloadTracks(items) {
  const downloadable = items.filter((track) => track?.downloadable && track.id);
  if (!apiOnline) {
    setStatus("<strong>当前是静态预览</strong> 请用 python3 server.py 启动后端再下载", "error");
    return;
  }
  if (downloadable.length === 0) {
    setStatus("<strong>无法下载</strong> 请先选择可下载的歌曲", "error");
    return;
  }

  const outputFormat = await openFormatDialog();
  if (!outputFormat) {
    setStatus("<strong>已取消下载</strong> 未选择下载格式", "error");
    return;
  }

  const targetDir = await ensureDownloadDir();
  if (!targetDir) {
    setStatus("<strong>已取消下载</strong> 需要先确认保存位置", "error");
    return;
  }

  downloadButton.disabled = true;
  bulkDownloadButton.disabled = true;
  downloadStatus.textContent = `已加入队列：${downloadable.length} 首`;
  downloadMeter.value = 8;
  try {
    const response = await fetch("/api/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids: downloadable.map((track) => track.id), downloadDir: targetDir, outputFormat })
    });
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || "加入下载失败");
    upsertJob({
      ...data.job,
      title: downloadable.length === 1 ? downloadable[0].title : `${downloadable.length} 首歌曲`,
      total: downloadable.length,
      downloadDir: targetDir,
      outputFormat
    });
    pollJob(data.job.id, downloadable.length);
  } catch (error) {
    downloadButton.disabled = !selectedTrack?.downloadable;
    bulkDownloadButton.disabled = selectedTracks().length === 0;
    downloadMeter.value = 0;
    downloadStatus.textContent = error.message;
    setStatus(`<strong>下载失败</strong> ${escapeHtml(error.message)}`, "error");
  }
}

async function pollJob(jobId, total) {
  let ticks = 0;
  const timer = window.setInterval(async () => {
    ticks += 1;
    downloadMeter.value = Math.min(92, 12 + ticks * 7);
    try {
      const response = await fetch(`/api/jobs/${jobId}`);
      const data = await response.json();
      const job = data.job;
      if (!job) throw new Error("任务不存在");
      upsertJob(job);
      downloadStatus.textContent = job.message || job.status;

      if (job.status === "done") {
        window.clearInterval(timer);
        downloadMeter.value = 100;
        downloadButton.disabled = !selectedTrack?.downloadable;
        syncSelectionUI();
        setStatus(`<strong>下载完成</strong> ${escapeHtml(job.message || `完成下载 ${total} 首歌曲`)}`);
        copyJobFilesToBrowserDirectory(job).catch((error) => {
          setStatus(`<strong>浏览器目录写入失败</strong> ${escapeHtml(error.message)}`, "error");
        });
      }
      if (job.status === "error") {
        window.clearInterval(timer);
        downloadMeter.value = 0;
        downloadButton.disabled = !selectedTrack?.downloadable;
        syncSelectionUI();
        setStatus(`<strong>下载失败</strong> ${escapeHtml(job.message)}`, "error");
      }
    } catch (error) {
      window.clearInterval(timer);
      downloadMeter.value = 0;
      downloadButton.disabled = !selectedTrack?.downloadable;
      syncSelectionUI();
      downloadStatus.textContent = error.message;
      setStatus(`<strong>任务状态异常</strong> ${escapeHtml(error.message)}`, "error");
    }
  }, 1600);
}

async function detectApi() {
  try {
    const response = await fetch("/api/health", { cache: "no-store" });
    const data = await response.json();
    apiOnline = Boolean(response.ok && data.ok);
    if (apiOnline) {
      defaultDownloadDir = data.config?.downloadDir || defaultDownloadDir;
      applyAccountConfig(data.config?.accounts || {});
      applyDownloadDir(localStorage.getItem("musicdl.downloadDir") || defaultDownloadDir, false);
      browserDirHandle = await loadBrowserDirHandle();
      if (browserDirHandle) browserDirName = localStorage.getItem("musicdl.browserDirName") || browserDirHandle.name;
      updateBrowserDirStatus();
      setStatus("<strong>已连接</strong> 搜索和下载会调用本地 musicdl 后端");
      return;
    }
    throw new Error("API offline");
  } catch {
    apiOnline = false;
    applyAccountConfig({});
    setStatus("<strong>静态预览模式</strong> 请用 python3 server.py 启动，搜索和下载才会真正工作", "error");
  } finally {
    updateBrowserDirStatus();
    syncSelectionUI();
  }
}

chips.forEach((chip) => {
  chip.addEventListener("click", () => {
    requestAnimationFrame(() => {
      chip.classList.toggle("active", chip.querySelector("input").checked);
      renderResults();
    });
  });
});

segmentedButtons.forEach((button) => {
  button.addEventListener("click", () => {
    segmentedButtons.forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    selectedQuality = button.textContent.trim();
    currentPage = 1;
    renderResults();
  });
});

searchButton.addEventListener("click", () => {
  if (apiOnline) searchRealMusic();
  else renderResults();
});
searchInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") searchButton.click();
});
searchInput.addEventListener("input", () => {
  if (!apiOnline) {
    currentPage = 1;
    renderResults();
  }
});
searchLimitSelect.addEventListener("change", () => {
  if (apiOnline) searchRealMusic();
});
pageSizeSelect.addEventListener("change", () => {
  pageSize = Number(pageSizeSelect.value) || 20;
  currentPage = 1;
  renderResults();
});
prevPageButton.addEventListener("click", () => {
  currentPage = Math.max(1, currentPage - 1);
  renderResults();
});
nextPageButton.addEventListener("click", () => {
  currentPage += 1;
  renderResults();
});
navItems.forEach((item) => {
  item.addEventListener("click", () => switchView(item.dataset.view));
});
saveNeteaseAccountButton.addEventListener("click", () => saveAccount("netease"));
saveQqAccountButton.addEventListener("click", () => saveAccount("qq"));
loadNeteasePlaylistsButton.addEventListener("click", () => loadPlaylists("netease"));
loadQqPlaylistsButton.addEventListener("click", () => loadPlaylists("qq"));
selectAllBox.addEventListener("change", (event) => selectAllVisible(event.target.checked));
clearSelectionButton.addEventListener("click", clearSelection);
clearJobsButton.addEventListener("click", () => {
  jobs = [];
  renderJobs();
});
bulkDownloadButton.addEventListener("click", () => downloadTracks(selectedTracks()));
downloadButton.addEventListener("click", () => downloadTracks([selectedTrack]));
chooseDirButton.addEventListener("click", async () => {
  const chosen = await openDirDialog();
  if (chosen) {
    try {
      await persistDownloadDir(chosen);
      setStatus(`<strong>保存位置已更新</strong> ${escapeHtml(downloadDir)}`);
    } catch (error) {
      setStatus(`<strong>保存位置无效</strong> ${escapeHtml(error.message)}`, "error");
    }
  }
});
downloadSettingsButton.addEventListener("click", () => chooseDirButton.click());
browserDirButton.addEventListener("click", async () => {
  try {
    await chooseBrowserDirectory();
    setStatus(`<strong>浏览器目录已授权</strong> ${escapeHtml(browserDirName)}`);
    closeDirDialog(downloadDir);
  } catch (error) {
    if (error.name !== "AbortError") setStatus(`<strong>选择目录失败</strong> ${escapeHtml(error.message)}`, "error");
  }
});
closeDirDialogButton.addEventListener("click", () => closeDirDialog(null));
useDefaultDirButton.addEventListener("click", () => {
  downloadDirInput.value = defaultDownloadDir;
});
confirmDirButton.addEventListener("click", () => closeDirDialog(downloadDirInput.value.trim() || defaultDownloadDir));
downloadDirInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") closeDirDialog(downloadDirInput.value.trim() || defaultDownloadDir);
  if (event.key === "Escape") closeDirDialog(null);
});
chooseFlacButton.addEventListener("click", () => closeFormatDialog("flac"));
chooseMp3Button.addEventListener("click", () => closeFormatDialog("mp3"));
closeFormatDialogButton.addEventListener("click", () => closeFormatDialog(null));
formatDialog.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeFormatDialog(null);
});

renderResults();
renderJobs();
updateInspector(selectedTrack);
applyDownloadDir(downloadDir, false);
detectApi();
