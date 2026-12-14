const conversation = document.querySelector("#conversation");
const messagesElement = document.querySelector("#messages");
const welcome = document.querySelector("#welcome");
const threadList = document.querySelector("#thread-list");
const threadSearch = document.querySelector("#thread-search");
const threadLabel = document.querySelector("#active-thread-label");
const chatForm = document.querySelector("#chat-form");
const messageInput = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-button");
const stopButton = document.querySelector("#stop-button");
const clearThreadButton = document.querySelector("#clear-thread");
const voiceButton = document.querySelector("#voice-button");
const inputHint = document.querySelector("#input-hint");
const newChatButton = document.querySelector("#new-chat");
const manageMemoriesButton = document.querySelector("#manage-memories");
const memoryDialog = document.querySelector("#memory-dialog");
const memorySearch = document.querySelector("#memory-search");
const memoryForm = document.querySelector("#memory-add-form");
const memoryInput = document.querySelector("#memory-input");
const memoryList = document.querySelector("#memory-list");
const memoryStatus = document.querySelector("#memory-status");

let activeThread = "";
let threadTitles = new Map();
let busy = false;
let activeRequestId = "";
let activeRequestThread = "";
let threadSearchTimer;
let memorySearchTimer;
let mediaRecorder = null;
let audioStream = null;
let audioChunks = [];
let recording = false;
let startingRecording = false;
let transcribing = false;
let recordingFailed = false;
let voiceStatusHint = "";
const ACTIVITY_BOTTOM_THRESHOLD = 24;
const voiceSupported = Boolean(
  navigator.mediaDevices?.getUserMedia && window.MediaRecorder,
);

async function request(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...options.headers },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || `Request failed (${response.status})`);
  }
  return data;
}

function threadName(threadId) {
  if (threadId === "default") return "Default conversation";
  const prompt = threadTitles.get(threadId);
  if (typeof prompt !== "string" || !prompt.trim()) return "New conversation";

  const title = prompt
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/[`*_~#>]/g, "")
    .replace(/\s+/g, " ")
    .trim();
  if (!title) return "New conversation";
  return title.length > 54 ? `${title.slice(0, 51).trimEnd()}…` : title;
}

function setActiveThread(threadId) {
  activeThread = threadId;
  localStorage.setItem("atmos-thread-id", threadId);
  threadLabel.textContent = threadName(threadId);
  for (const item of threadList.querySelectorAll(".thread-item")) {
    item.classList.toggle("active", item.dataset.threadId === threadId);
  }
}

function addMessage(
  role,
  text,
  { error = false, thinking = false, html = null } = {},
) {
  const row = document.createElement("article");
  row.className = `message ${role}${error ? " error" : ""}${thinking ? " thinking" : ""}`;

  const avatar = document.createElement("div");
  avatar.className = "message-avatar";
  avatar.textContent = role === "user" ? "Y" : "A";

  const content = document.createElement("div");
  content.className = "message-content";
  if (thinking) {
    content.append(document.createTextNode("Atmos is thinking"));
    const dots = document.createElement("span");
    dots.className = "thinking-dots";
    for (let i = 0; i < 3; i += 1) {
      dots.append(document.createElement("i"));
    }
    content.append(dots);
  } else if (role === "assistant" && typeof html === "string") {
    content.classList.add("markdown-body");
    content.innerHTML = html;
  } else {
    content.textContent = text;
  }

  row.append(avatar, content);
  messagesElement.append(row);
  welcome.hidden = messagesElement.children.length > 0;
  conversation.scrollTop = conversation.scrollHeight;
  return row;
}

function formatTraceValue(value) {
  if (typeof value === "string") return value;
  return JSON.stringify(value, null, 2) ?? "";
}

function isActivityAtBottom(entries) {
  return entries.scrollHeight - entries.scrollTop - entries.clientHeight <= ACTIVITY_BOTTOM_THRESHOLD;
}

function scrollActivityToBottom(feed) {
  if (feed.followLatest) {
    feed.entries.scrollTop = feed.entries.scrollHeight;
  }
}

function createActivityFeed() {
  const element = document.createElement("div");
  element.className = "agent-activity";

  const progress = document.createElement("section");
  progress.className = "progress-feed";
  progress.setAttribute("aria-label", "Progress updates");
  progress.hidden = true;
  const progressHeader = document.createElement("div");
  progressHeader.className = "progress-header";
  const progressLabel = document.createElement("span");
  progressLabel.className = "progress-label";
  progressLabel.textContent = "Progress";
  const progressStatus = document.createElement("span");
  progressStatus.className = "progress-status";
  progressStatus.setAttribute("role", "status");
  progressStatus.textContent = "In progress";
  progressHeader.append(progressLabel, progressStatus);
  const progressEntries = document.createElement("div");
  progressEntries.className = "progress-updates";
  progressEntries.setAttribute("role", "log");
  progressEntries.setAttribute("aria-label", "Progress updates");
  progressEntries.setAttribute("aria-live", "polite");
  progressEntries.setAttribute("aria-relevant", "additions");
  progressEntries.setAttribute("aria-atomic", "false");
  progress.append(progressHeader, progressEntries);

  const feed = document.createElement("details");
  feed.className = "activity-feed";
  feed.hidden = true;
  const summary = document.createElement("summary");
  summary.textContent = "Agent activity";
  const entries = document.createElement("div");
  entries.className = "activity-entries";
  feed.append(summary, entries);
  const activity = {
    element,
    feed,
    summary,
    entries,
    progress,
    progressEntries,
    progressStatus,
    runs: new Map(),
    followLatest: true,
  };
  entries.addEventListener("scroll", () => {
    activity.followLatest = isActivityAtBottom(entries);
  });
  feed.addEventListener("toggle", () => {
    if (feed.open) scrollActivityToBottom(activity);
  });
  element.append(progress, feed);
  messagesElement.append(element);
  return activity;
}

function addActivityCard(feed, title, initial = "") {
  const card = document.createElement("article");
  card.className = "activity-card";
  const heading = document.createElement("div");
  heading.className = "activity-title";
  heading.textContent = title;
  const body = document.createElement("pre");
  body.className = "activity-output";
  body.textContent = initial;
  card.append(heading, body);
  feed.entries.append(card);
  feed.feed.hidden = false;
  const count = feed.entries.children.length;
  feed.summary.textContent = `Agent activity · ${count} ${count === 1 ? "event" : "events"}`;
  scrollActivityToBottom(feed);
  return { card, body };
}

function renderTraceEvent(feed, event) {
  const existing = event.run_id && feed.runs.get(event.run_id);
  if (event.type === "ai_start") {
    const entry = addActivityCard(feed, `AI message · ${event.name}`, "Generating…");
    entry.content = "";
    feed.runs.set(event.run_id, entry);
    return;
  }
  if (event.type === "ai_delta") {
    if (existing) {
      existing.content += event.content;
      existing.body.textContent = existing.content;
      scrollActivityToBottom(feed);
    }
    return;
  }
  if (event.type === "ai_message") {
    const entry = existing || addActivityCard(feed, `AI message · ${event.name}`);
    const content = event.content || formatTraceValue(event.raw_content);
    const calls = event.tool_calls?.length
      ? `\n\nTool calls:\n${formatTraceValue(event.tool_calls)}`
      : "";
    if (event.html && !calls) {
      entry.body.className = "activity-output activity-markdown markdown-body";
      entry.body.innerHTML = event.html;
    } else {
      entry.body.textContent = `${content}${calls}` || "(empty AI message)";
    }
    scrollActivityToBottom(feed);
    return;
  }
  if (event.type === "tool_start") {
    const entry = addActivityCard(feed, `Tool · ${event.name} · running`, `Input:\n${formatTraceValue(event.input)}`);
    feed.runs.set(event.run_id, entry);
    return;
  }
  if (event.type === "tool_end") {
    const entry = existing || addActivityCard(feed, `Tool · ${event.name}`);
    entry.card.querySelector(".activity-title").textContent = `Tool · ${event.name} · complete`;
    entry.body.textContent += `\n\nOutput:\n${formatTraceValue(event.output)}`;
    scrollActivityToBottom(feed);
    return;
  }
  if (event.type === "tool_error") {
    const entry = existing || addActivityCard(feed, `Tool · ${event.name}`);
    entry.card.classList.add("activity-error");
    entry.card.querySelector(".activity-title").textContent = `Tool · ${event.name} · failed`;
    entry.body.textContent += `\n\nError:\n${event.error}`;
    scrollActivityToBottom(feed);
    return;
  }
  if (event.type === "retry") {
    addActivityCard(
      feed,
      `Retry ${event.attempt}/${event.maximum}`,
      event.message,
    );
    return;
  }
  if (event.type === "progress") {
    const update = document.createElement("div");
    update.className = "progress-update";
    const marker = document.createElement("span");
    marker.className = "progress-marker";
    marker.setAttribute("aria-hidden", "true");
    const message = document.createElement("p");
    message.className = "progress-message";
    message.textContent = event.message;
    update.append(marker, message);
    feed.progressEntries.append(update);
    feed.progress.hidden = false;
    conversation.scrollTop = conversation.scrollHeight;
    return;
  }
  if (event.type === "custom") {
    addActivityCard(feed, `Agent event · ${event.name}`, formatTraceValue(event.data));
  }
}

function showMessages(messages) {
  messagesElement.replaceChildren();
  for (const message of messages) {
    if (message.role === "assistant" && message.events?.length) {
      const feed = createActivityFeed();
      for (const event of message.events) {
        renderTraceEvent(feed, event);
      }
    }
    addMessage(message.role, message.content, { html: message.html });
  }
  welcome.hidden = messages.length > 0;
}

async function streamChat(requestId, threadId, message, onEvent) {
  const response = await fetch("/api/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Accept": "text/event-stream",
    },
    body: JSON.stringify({ request_id: requestId, thread_id: threadId, message }),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.detail || `Request failed (${response.status})`);
  }
  if (!response.body) throw new Error("Streaming is unavailable in this browser.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let answer = null;
  let answerHtml = null;
  let cancelled = false;
  const consumeFrame = (frame) => {
    const data = frame
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trimStart())
      .join("\n");
    if (!data) return;
    const event = JSON.parse(data);
    if (event.type === "error") throw new Error(event.message);
    if (event.type === "cancelled") cancelled = true;
    if (event.type === "final") {
      answer = event.answer;
      answerHtml = event.html;
    }
    onEvent(event);
  };

  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    let boundary;
    while ((boundary = buffer.indexOf("\n\n")) >= 0) {
      consumeFrame(buffer.slice(0, boundary));
      buffer = buffer.slice(boundary + 2);
    }
    if (done) break;
  }
  if (buffer.trim()) consumeFrame(buffer);
  if (cancelled) return { cancelled: true };
  if (answer === null) throw new Error("The agent stream ended without a final answer.");
  return { answer, html: answerHtml };
}

async function loadThreads(query = threadSearch.value.trim()) {
  const search = query ? `?query=${encodeURIComponent(query)}` : "";
  const { threads, matches, thread_titles: titles = {} } = await request(`/api/threads${search}`);
  threadTitles = new Map(Object.entries(titles));
  const firstMatch = new Map();
  for (const match of matches) {
    if (!firstMatch.has(match.thread_id)) firstMatch.set(match.thread_id, match);
  }
  threadList.replaceChildren();
  if (threads.length === 0) {
    const empty = document.createElement("div");
    empty.className = "empty-threads";
    empty.textContent = query
      ? "No conversations match that search."
      : "Your conversations will appear here.";
    threadList.append(empty);
    return threads;
  }

  for (const threadId of threads) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "thread-item";
    button.dataset.threadId = threadId;
    button.title = threadName(threadId);
    const icon = document.createElement("span");
    icon.className = "thread-icon";
    icon.textContent = "◷";
    const text = document.createElement("span");
    text.className = "thread-details";
    const title = document.createElement("span");
    title.className = "thread-title";
    title.textContent = threadName(threadId);
    text.append(title);
    const match = firstMatch.get(threadId);
    if (match) {
      const snippet = document.createElement("span");
      snippet.className = "thread-match";
      snippet.textContent = `${match.role === "user" ? "You" : "Atmos"}: ${match.content}`;
      text.append(snippet);
    }
    button.append(icon, text);
    button.addEventListener("click", () => openThread(threadId));
    threadList.append(button);
  }
  setActiveThread(activeThread);
  return threads;
}

async function loadMemories(query = memorySearch.value.trim()) {
  memoryStatus.textContent = "Loading memories…";
  memoryList.replaceChildren();
  try {
    const search = query ? `?query=${encodeURIComponent(query)}` : "";
    const { memories } = await request(`/api/memories${search}`);
    memoryStatus.textContent = `${memories.length} ${memories.length === 1 ? "memory" : "memories"}`;
    if (!memories.length) {
      const empty = document.createElement("div");
      empty.className = "memory-empty";
      empty.textContent = query
        ? "No memories match that search."
        : "No saved memories yet.";
      memoryList.append(empty);
      return;
    }

    for (const memory of memories) {
      const item = document.createElement("article");
      item.className = "memory-item";
      const content = document.createElement("div");
      content.className = "memory-content";
      content.textContent = memory.content;
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "memory-delete";
      remove.textContent = "Delete";
      remove.addEventListener("click", async () => {
        if (!window.confirm("Delete this saved memory?")) return;
        try {
          await request(`/api/memories/${memory.id}`, { method: "DELETE" });
          await loadMemories();
        } catch (error) {
          memoryStatus.textContent = error.message;
        }
      });
      item.append(content, remove);
      memoryList.append(item);
    }
  } catch (error) {
    memoryStatus.textContent = error.message;
  }
}

async function openThread(threadId) {
  setActiveThread(threadId);
  try {
    const data = await request(
      `/api/threads/${encodeURIComponent(threadId)}/messages?limit=200`,
    );
    showMessages(data.messages);
  } catch (error) {
    addMessage("assistant", error.message, { error: true });
  }
}

function startNewConversation() {
  setActiveThread(crypto.randomUUID());
  showMessages([]);
  messageInput.focus();
}

function setChatBusy(isBusy, stopping = false) {
  busy = isBusy;
  sendButton.disabled = isBusy;
  messageInput.disabled = isBusy;
  stopButton.hidden = !isBusy;
  stopButton.disabled = stopping;
  stopButton.setAttribute(
    "aria-label",
    stopping ? "Stopping current response" : "Stop current response",
  );
  clearThreadButton.disabled = isBusy && activeThread === activeRequestThread;
  updateVoiceControls();
}

stopButton.addEventListener("click", async () => {
  if (!activeRequestId || stopButton.disabled) return;
  stopButton.disabled = true;
  stopButton.setAttribute("aria-label", "Stopping current response");
  try {
    const result = await request(
      `/api/chat/${encodeURIComponent(activeRequestId)}/cancel`,
      { method: "POST", body: "{}" },
    );
    if (result.status === "finished" || result.status === "not_active") {
      stopButton.setAttribute("aria-label", "Finishing current response");
    }
  } catch (error) {
    stopButton.disabled = false;
    stopButton.setAttribute("aria-label", "Stop current response");
    inputHint.textContent = `Could not stop the response: ${error.message}`;
  }
});

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (startingRecording || transcribing) return;
  if (recording) {
    stopVoiceRecording();
    return;
  }
  const message = messageInput.value.trim();
  if (!message || busy) return;

  const threadId = activeThread;
  const requestId = crypto.randomUUID();
  activeRequestId = requestId;
  activeRequestThread = threadId;
  setChatBusy(true);
  addMessage("user", message);
  const pending = addMessage("assistant", "", { thinking: true });
  const activity = createActivityFeed();
  messageInput.value = "";
  messageInput.style.height = "auto";

  try {
    const result = await streamChat(requestId, threadId, message, (traceEvent) => {
      if (activeThread !== threadId) return;
      if (traceEvent.type !== "final" && traceEvent.type !== "cancelled") {
        pending.remove();
        renderTraceEvent(activity, traceEvent);
      }
    });
    pending.remove();
    if (result.cancelled) {
      activity.progressStatus.textContent = "Stopped";
      if (activity.entries.children.length) {
        activity.summary.textContent = `Agent activity · ${activity.entries.children.length} events · stopped`;
        for (const title of activity.element.querySelectorAll(".activity-title")) {
          title.textContent = title.textContent.replace(" · running", " · stopped");
        }
      }
      if (!activity.entries.children.length && !activity.progressEntries.children.length) {
        activity.element.remove();
      }
      if (activeThread === threadId) addMessage("assistant", "Stopped.");
    } else {
      activity.progressStatus.textContent = "Complete";
      if (!activity.entries.children.length && !activity.progressEntries.children.length) {
        activity.element.remove();
      }
      if (activeThread === threadId) addMessage("assistant", result.answer, { html: result.html });
      await loadThreads();
    }
  } catch (error) {
    pending.remove();
    activity.progressStatus.textContent = "Interrupted";
    if (!activity.entries.children.length && !activity.progressEntries.children.length) {
      activity.element.remove();
    }
    if (activeThread === threadId) addMessage("assistant", error.message, { error: true });
  } finally {
    if (activeRequestId === requestId) {
      activeRequestId = "";
      activeRequestThread = "";
      setChatBusy(false);
      messageInput.focus();
    }
  }
});

messageInput.addEventListener("input", () => {
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 180)}px`;
});

messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    chatForm.requestSubmit();
  }
});

function updateVoiceControls() {
  const busyWithVoice = startingRecording || transcribing;
  voiceButton.disabled = !voiceSupported || busy || busyWithVoice;
  sendButton.disabled = busy || busyWithVoice || recording;
  voiceButton.classList.toggle("listening", recording || startingRecording);
  voiceButton.classList.toggle("transcribing", transcribing);
  voiceButton.setAttribute(
    "aria-label",
    recording ? "Stop recording and transcribe" : "Start voice recording",
  );
  voiceButton.title = recording
    ? "Stop recording and transcribe"
    : transcribing
      ? "Transcribing locally"
      : "Record a voice prompt";

  if (!voiceSupported) {
    inputHint.textContent = "Voice recording is unavailable in this browser. Enter to send · Shift + Enter for a new line";
  } else if (startingRecording) {
    inputHint.textContent = "Requesting microphone access…";
  } else if (recording) {
    inputHint.textContent = "Recording… Click the microphone again to transcribe.";
  } else if (transcribing) {
    inputHint.textContent = "Transcribing locally… first use may download the model.";
  } else {
    inputHint.textContent = voiceStatusHint || "Enter to send · Shift + Enter for a new line · Mic to dictate";
  }
}

function stopAudioTracks() {
  if (audioStream) {
    audioStream.getTracks().forEach((track) => track.stop());
    audioStream = null;
  }
}

function stopVoiceRecording() {
  if (mediaRecorder && mediaRecorder.state !== "inactive") {
    voiceStatusHint = "Preparing recording…";
    inputHint.textContent = voiceStatusHint;
    mediaRecorder.stop();
  }
}

async function transcribeVoiceRecording(blob) {
  transcribing = true;
  updateVoiceControls();
  try {
    const contentType = blob.type || "audio/webm";
    const response = await fetch("/api/transcribe", {
      method: "POST",
      headers: { "Content-Type": contentType },
      body: blob,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || `Transcription failed (${response.status}).`);
    }

    const recognized = typeof data.text === "string" ? data.text.trim() : "";
    const base = messageInput.value.trimEnd();
    const separator = base && recognized ? " " : "";
    const available = Math.max(0, 20000 - base.length - separator.length);
    messageInput.value = `${base}${separator}${recognized.slice(0, available)}`;
    messageInput.dispatchEvent(new Event("input", { bubbles: true }));
    messageInput.focus();
    voiceStatusHint = recognized
      ? (recognized.length > available
        ? "Transcription ready (text limit reached). Edit it or press Enter to send."
        : "Transcription ready — edit it or press Enter to send.")
      : "No speech was detected. Try recording again.";
  } catch (error) {
    voiceStatusHint = error.message;
  } finally {
    transcribing = false;
    mediaRecorder = null;
    audioChunks = [];
    updateVoiceControls();
  }
}

async function startVoiceRecording() {
  if (!voiceSupported || busy || startingRecording || transcribing) return;
  voiceStatusHint = "";
  startingRecording = true;
  updateVoiceControls();

  try {
    audioStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    audioChunks = [];
    recordingFailed = false;
    const mimeType = [
      "audio/webm;codecs=opus",
      "audio/ogg;codecs=opus",
      "audio/mp4",
      "audio/webm",
    ].find((type) => window.MediaRecorder.isTypeSupported(type));
    mediaRecorder = new MediaRecorder(
      audioStream,
      mimeType ? { mimeType } : undefined,
    );
    mediaRecorder.ondataavailable = (event) => {
      if (event.data.size) audioChunks.push(event.data);
    };
    mediaRecorder.onerror = () => {
      recordingFailed = true;
      voiceStatusHint = "The browser could not record audio. Check your microphone and retry.";
      stopAudioTracks();
    };
    mediaRecorder.onstop = () => {
      const contentType = mediaRecorder?.mimeType || audioChunks[0]?.type || "audio/webm";
      const blob = new Blob(audioChunks, { type: contentType });
      recording = false;
      stopAudioTracks();
      updateVoiceControls();
      if (recordingFailed) {
        audioChunks = [];
        mediaRecorder = null;
        return;
      }
      if (!blob.size) {
        voiceStatusHint = "No audio was captured. Check your microphone and try again.";
        updateVoiceControls();
        return;
      }
      void transcribeVoiceRecording(blob);
    };
    mediaRecorder.start();
    recording = true;
    voiceStatusHint = "";
  } catch (error) {
    stopAudioTracks();
    recording = false;
    const message = error.name === "NotAllowedError"
      ? "Microphone access was denied. Allow access in your browser settings and retry."
      : `Could not start recording: ${error.message || error}`;
    voiceStatusHint = message;
  } finally {
    startingRecording = false;
    updateVoiceControls();
  }
}

if (voiceSupported) {
  voiceButton.addEventListener("click", () => {
    if (recording) {
      stopVoiceRecording();
      return;
    }
    void startVoiceRecording();
  });
} else {
  voiceButton.title = "Voice recording is not supported by this browser";
}
updateVoiceControls();

newChatButton.addEventListener("click", startNewConversation);

threadSearch.addEventListener("input", () => {
  window.clearTimeout(threadSearchTimer);
  threadSearchTimer = window.setTimeout(
    () => loadThreads(threadSearch.value.trim()),
    180,
  );
});

manageMemoriesButton.addEventListener("click", () => {
  memoryDialog.showModal();
  loadMemories();
});

document.querySelector("#close-memories").addEventListener("click", () => {
  memoryDialog.close();
});

memoryDialog.addEventListener("click", (event) => {
  if (event.target === memoryDialog) memoryDialog.close();
});

memorySearch.addEventListener("input", () => {
  window.clearTimeout(memorySearchTimer);
  memorySearchTimer = window.setTimeout(
    () => loadMemories(memorySearch.value.trim()),
    180,
  );
});

memoryForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const content = memoryInput.value.trim();
  if (!content) return;
  memoryStatus.textContent = "Saving…";
  try {
    await request("/api/memories", {
      method: "POST",
      body: JSON.stringify({ content }),
    });
    memoryInput.value = "";
    memorySearch.value = "";
    await loadMemories();
  } catch (error) {
    memoryStatus.textContent = error.message;
  }
});

clearThreadButton.addEventListener("click", async () => {
  if (!threadList.querySelector(`[data-thread-id="${CSS.escape(activeThread)}"]`)) {
    startNewConversation();
    return;
  }
  if (!window.confirm("Clear this conversation's saved history?")) return;
  try {
    await request(`/api/threads/${encodeURIComponent(activeThread)}`, {
      method: "DELETE",
    });
    showMessages([]);
    await loadThreads();
    startNewConversation();
  } catch (error) {
    addMessage("assistant", error.message, { error: true });
  }
});

async function initialize() {
  try {
    const threads = await loadThreads();
    const remembered = localStorage.getItem("atmos-thread-id");
    const threadId = remembered || threads[0] || crypto.randomUUID();
    if (threads.includes(threadId) || !threads.length) {
      await openThread(threadId);
    } else {
      await openThread(threads[0]);
    }
  } catch (error) {
    welcome.hidden = true;
    addMessage(
      "assistant",
      `Could not connect to Atmos: ${error.message}. Check that the local server is running.`,
      { error: true },
    );
  }
}

initialize();
