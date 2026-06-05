/* ===================================================
   DocuQuery AI — Frontend Logic
   =================================================== */

document.addEventListener("DOMContentLoaded", () => {
    // ===== DOM References =====
    const input = document.getElementById("user-input");
    const sendButton = document.getElementById("send-button");
    const themeToggle = document.getElementById("theme-toggle");
    const chatBox = document.getElementById("chat-box");
    const body = document.body;
    const fileInput = document.getElementById("file-input");
    const urlInput = document.getElementById("url-input");
    const urlAddBtn = document.getElementById("url-add-btn");
    const uploadStatus = document.getElementById("upload-status");
    const uploadStatusText = document.getElementById("upload-status-text");
    const sourceCountEl = document.getElementById("source-count");
    const sourceBadge = document.getElementById("source-badge");
    const clearChatBtn = document.getElementById("clear-chat-btn");
    const clearSourcesBtn = document.getElementById("clear-sources-btn");
    const moreBtn = document.getElementById("more-btn");
    const dropdownMenu = document.getElementById("dropdown-menu");
    const noSourcesOverlay = document.getElementById("no-sources-overlay");
    const inputWrapper = document.getElementById("input-wrapper");

    // ===== Session ID =====
    let sessionId = localStorage.getItem("docuquery_session_id");
    if (!sessionId) {
        sessionId = generateUUID();
        localStorage.setItem("docuquery_session_id", sessionId);
    }

    // ===== Source Count State =====
    let currentSourceCount = 0;

    // ===== Theme Toggle =====
    const savedTheme = localStorage.getItem("theme") || "light-theme";
    body.className = savedTheme;
    updateThemeIcon();

    themeToggle.addEventListener("click", () => {
        if (body.classList.contains("light-theme")) {
            body.classList.replace("light-theme", "dark-theme");
            localStorage.setItem("theme", "dark-theme");
        } else {
            body.classList.replace("dark-theme", "light-theme");
            localStorage.setItem("theme", "light-theme");
        }
        updateThemeIcon();
    });

    function updateThemeIcon() {
        const icon = themeToggle.querySelector("i");
        if (body.classList.contains("dark-theme")) {
            icon.classList.remove("fa-moon");
            icon.classList.add("fa-sun");
        } else {
            icon.classList.remove("fa-sun");
            icon.classList.add("fa-moon");
        }
    }

    // ===== Dropdown Menu =====
    moreBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        dropdownMenu.classList.toggle("show");
    });

    document.addEventListener("click", (e) => {
        if (!dropdownMenu.contains(e.target) && e.target !== moreBtn) {
            dropdownMenu.classList.remove("show");
        }
    });

    // ===== Input Handling =====
    input.addEventListener("input", () => {
        sendButton.disabled = !input.value.trim() || currentSourceCount === 0;
    });

    input.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !sendButton.disabled) {
            sendMessage();
        }
    });

    // URL input enable/disable Add button
    urlInput.addEventListener("input", () => {
        urlAddBtn.disabled = !urlInput.value.trim();
    });

    urlInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !urlAddBtn.disabled) {
            ingestUrl();
        }
    });

    // ===== Chat State: Enable/Disable Based on Sources =====
    function updateChatState() {
        if (currentSourceCount === 0) {
            noSourcesOverlay.classList.add("visible");
            inputWrapper.classList.add("disabled-input");
            input.disabled = true;
            sendButton.disabled = true;
        } else {
            noSourcesOverlay.classList.remove("visible");
            inputWrapper.classList.remove("disabled-input");
            input.disabled = false;
            sendButton.disabled = !input.value.trim();
        }
    }

    // ===== Send Chat Message =====
    window.sendMessage = async function () {
        const userMessage = input.value.trim();
        if (!userMessage) return;

        // Clear input and disable button
        input.value = "";
        sendButton.disabled = true;

        // Add user message to UI
        addMessage(userMessage, "user");

        // Show typing indicator
        const typingIndicator = showTypingIndicator();
        chatBox.scrollTop = chatBox.scrollHeight;

        try {
            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), 45000);

            const response = await fetch("/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ message: userMessage, session_id: sessionId }),
                signal: controller.signal
            });

            clearTimeout(timeoutId);

            if (!response.ok) throw new Error("Server error");

            const data = await response.json();

            // Remove typing indicator
            typingIndicator.remove();

            // Add bot response with sources
            if (data.answer && data.answer.trim()) {
                addMessage(data.answer, "bot", false, data.sources || []);
            } else {
                addMessage("I'm sorry, I couldn't generate a response. Please try again.", "bot", true);
            }

        } catch (err) {
            typingIndicator.remove();
            if (err.name === "AbortError") {
                addMessage("The request took too long. Please try again.", "bot", true);
            } else {
                addMessage("I'm sorry, I encountered an error. Please try again later.", "bot", true);
            }
            console.error("Error:", err);
        }

        chatBox.scrollTop = chatBox.scrollHeight;
    };

    // ===== Add Message to Chat =====
    function addMessage(content, sender, isError = false, sources = []) {
        const wrapper = document.createElement("div");
        wrapper.className = `message-wrapper ${sender}-wrapper`;

        const avatar = document.createElement("div");
        avatar.className = "avatar";
        avatar.innerHTML = sender === "bot"
            ? '<i class="fas fa-book-open"></i>'
            : '<i class="fas fa-user"></i>';

        const msgDiv = document.createElement("div");
        msgDiv.className = `message ${sender}`;
        if (isError) msgDiv.style.color = "#ef4444";

        if (sender === "bot") {
            msgDiv.innerHTML = content;
        } else {
            msgDiv.textContent = content;
        }

        // Add citation cards for bot messages with sources
        if (sender === "bot" && sources.length > 0) {
            const citationsEl = buildCitations(sources);
            msgDiv.appendChild(citationsEl);
        }

        wrapper.appendChild(avatar);
        wrapper.appendChild(msgDiv);
        chatBox.appendChild(wrapper);

        chatBox.scrollTop = chatBox.scrollHeight;
    }

    // ===== Build Citation Cards =====
    function buildCitations(sources) {
        const container = document.createElement("div");

        // Toggle button — starts expanded so users immediately see which lines were used
        const toggle = document.createElement("button");
        toggle.className = "citation-toggle expanded";
        toggle.innerHTML = `<i class="fas fa-chevron-up"></i> ${sources.length} source${sources.length > 1 ? "s" : ""}`;
        container.appendChild(toggle);

        // Citations list — visible by default
        const citationsList = document.createElement("div");
        citationsList.className = "citations-container";
        citationsList.style.display = "flex";

        sources.forEach((src) => {
            const card = document.createElement("div");
            card.className = "citation-card";

            const sourceType = (src.source_type || "url").toLowerCase();
            let iconClass = "icon-url";
            let badgeClass = "badge-url";
            let badgeLabel = "URL";
            let faIcon = "fa-globe";

            if (sourceType === "pdf") {
                iconClass = "icon-pdf";
                badgeClass = "badge-pdf";
                badgeLabel = "PDF";
                faIcon = "fa-file-pdf";
            } else if (sourceType === "docx") {
                iconClass = "icon-docx";
                badgeClass = "badge-docx";
                badgeLabel = "DOCX";
                faIcon = "fa-file-word";
            }

            const iconEl = document.createElement("div");
            iconEl.className = `citation-icon ${iconClass}`;
            iconEl.innerHTML = `<i class="fas ${faIcon}"></i>`;

            const info = document.createElement("div");
            info.className = "citation-info";

            // --- Title row ---
            const titleEl = document.createElement("div");
            titleEl.className = "citation-title";
            titleEl.textContent = src.title || src.source_file || "Unknown source";
            titleEl.title = titleEl.textContent;

            // --- Meta row: badge + exact location ---
            const meta = document.createElement("div");
            meta.className = "citation-meta";

            const badge = document.createElement("span");
            badge.className = `source-type-badge ${badgeClass}`;
            badge.textContent = badgeLabel;
            meta.appendChild(badge);

            // For documents: show the SPECIFIC page that was used (not all pages)
            if (src.page) {
                const pageEl = document.createElement("span");
                pageEl.className = "citation-page-tag";
                pageEl.innerHTML = `<i class="fas fa-bookmark"></i> Page ${src.page}`;
                meta.appendChild(pageEl);
            }

            // For URLs: provide link but make clear the excerpt below is what was used
            if (src.source_url) {
                const linkEl = document.createElement("a");
                linkEl.href = src.source_url;
                linkEl.target = "_blank";
                linkEl.rel = "noopener noreferrer";
                linkEl.className = "citation-source-link";
                linkEl.innerHTML = `<i class="fas fa-external-link-alt"></i> Source`;
                meta.appendChild(linkEl);
            }

            info.appendChild(titleEl);
            info.appendChild(meta);

            // --- Excerpt: always visible — shows the EXACT lines/passage used in the answer ---
            if (src.snippet) {
                const excerptLabel = document.createElement("div");
                excerptLabel.className = "citation-excerpt-label";
                excerptLabel.textContent = sourceType === "url" ? "Lines used:" : "Passage used:";
                info.appendChild(excerptLabel);

                const snippet = document.createElement("div");
                snippet.className = "citation-snippet citation-snippet-visible";
                snippet.textContent = src.snippet;
                info.appendChild(snippet);
            }

            card.appendChild(iconEl);
            card.appendChild(info);
            citationsList.appendChild(card);
        });

        container.appendChild(citationsList);

        // Toggle behavior — flip chevron direction
        toggle.addEventListener("click", () => {
            const isExpanded = citationsList.style.display !== "none";
            citationsList.style.display = isExpanded ? "none" : "flex";
            toggle.innerHTML = isExpanded
                ? `<i class="fas fa-chevron-down"></i> ${sources.length} source${sources.length > 1 ? "s" : ""}`
                : `<i class="fas fa-chevron-up"></i> ${sources.length} source${sources.length > 1 ? "s" : ""}`;
            toggle.classList.toggle("expanded", !isExpanded);
        });

        return container;
    }

    // ===== Typing Indicator =====
    function showTypingIndicator() {
        const wrapper = document.createElement("div");
        wrapper.className = "message-wrapper bot-wrapper typing-wrapper";

        const avatar = document.createElement("div");
        avatar.className = "avatar";
        avatar.innerHTML = '<i class="fas fa-book-open"></i>';

        const msgDiv = document.createElement("div");
        msgDiv.className = "message bot";
        msgDiv.innerHTML = `
            <div class="typing">
                <span class="dot"></span>
                <span class="dot"></span>
                <span class="dot"></span>
            </div>
        `;

        wrapper.appendChild(avatar);
        wrapper.appendChild(msgDiv);
        chatBox.appendChild(wrapper);
        return wrapper;
    }

    // ===== File Upload =====
    fileInput.addEventListener("change", async () => {
        const file = fileInput.files[0];
        if (!file) return;

        // Validate file type
        const allowedTypes = [".pdf", ".docx"];
        const ext = file.name.substring(file.name.lastIndexOf(".")).toLowerCase();
        if (!allowedTypes.includes(ext)) {
            showToast("Invalid File", "Please upload a PDF or DOCX file.", "error");
            fileInput.value = "";
            return;
        }

        // Show upload status
        showUploadStatus(`Uploading ${file.name}...`);

        const formData = new FormData();
        formData.append("file", file);

        try {
            const response = await fetch("/upload", {
                method: "POST",
                body: formData
            });

            if (!response.ok) {
                const errData = await response.json().catch(() => ({}));
                throw new Error(errData.error || "Upload failed");
            }

            const data = await response.json();
            hideUploadStatus();

            const srcTitle = data.source ? data.source.title : file.name;
            const chunks = data.chunks_created || 0;
            showToast("Upload Successful", `"${srcTitle}" indexed (${chunks} chunks)`, "success");

            // Refresh sources
            await loadSources();

        } catch (err) {
            hideUploadStatus();
            showToast("Upload Failed", err.message, "error");
            console.error("Upload error:", err);
        }

        // Reset file input
        fileInput.value = "";
    });

    // ===== URL Ingestion =====
    urlAddBtn.addEventListener("click", ingestUrl);

    async function ingestUrl() {
        const url = urlInput.value.trim();
        if (!url) return;

        // Basic URL validation
        try {
            new URL(url);
        } catch {
            showToast("Invalid URL", "Please enter a valid URL (e.g., https://example.com)", "error");
            return;
        }

        // Show status
        showUploadStatus("Indexing URL...");
        urlInput.value = "";
        urlAddBtn.disabled = true;

        try {
            const response = await fetch("/ingest-url", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ url: url })
            });

            if (!response.ok) {
                const errData = await response.json().catch(() => ({}));
                throw new Error(errData.error || "URL ingestion failed");
            }

            const data = await response.json();
            hideUploadStatus();

            const srcTitle = data.source ? data.source.title : url;
            const chunks = data.chunks_created || 0;
            showToast("URL Added", `"${srcTitle}" indexed (${chunks} chunks)`, "success");

            // Refresh sources
            await loadSources();

        } catch (err) {
            hideUploadStatus();
            showToast("Ingestion Failed", err.message, "error");
            console.error("URL ingestion error:", err);
        }
    }

    // ===== Load Sources =====
    async function loadSources() {
        try {
            const response = await fetch("/sources");
            if (!response.ok) throw new Error("Failed to load sources");

            const data = await response.json();
            const sources = data.sources || [];
            currentSourceCount = sources.length;

            // Update badge
            sourceCountEl.textContent = currentSourceCount;
            if (currentSourceCount > 0) {
                sourceBadge.classList.add("has-sources");
            } else {
                sourceBadge.classList.remove("has-sources");
            }

            // Update chat state
            updateChatState();

            // Render active sources list
            const container = document.getElementById("sources-list-container");
            container.innerHTML = "";
            if (sources.length > 0) {
                container.style.display = "flex";
                sources.forEach((src) => {
                    const badge = document.createElement("div");
                    badge.className = "source-item-badge";
                    
                    const type = (src.source_type || "url").toLowerCase();
                    let faIcon = "fa-globe";
                    let typeClass = "icon-url";
                    if (type === "pdf") {
                        faIcon = "fa-file-pdf";
                        typeClass = "icon-pdf";
                    } else if (type === "docx") {
                        faIcon = "fa-file-word";
                        typeClass = "icon-docx";
                    }
                    
                    const titleText = src.title || src.source_file || src.source_url || "Unknown";
                    
                    badge.innerHTML = `
                        <div class="source-item-icon ${typeClass}"><i class="fas ${faIcon}"></i></div>
                        <span class="source-item-title" title="${escapeHtml(titleText)}">${escapeHtml(titleText)}</span>
                        <span class="source-item-chunks">${src.chunks_created || 0} Chunks</span>
                        <button class="remove-source-btn" title="Remove Source">
                            <i class="fas fa-xmark"></i>
                        </button>
                    `;
                    
                    // Wire up remove source button
                    const removeBtn = badge.querySelector(".remove-source-btn");
                    removeBtn.addEventListener("click", async (e) => {
                        e.stopPropagation();
                        
                        const identifier = type === "url" ? src.source_url : src.source_file;
                        if (!await showConfirm("Remove Source", `Are you sure you want to remove "${titleText}"?`)) {
                            return;
                        }
                        
                        try {
                            const response = await fetch("/delete-source", {
                                method: "POST",
                                headers: { "Content-Type": "application/json" },
                                body: JSON.stringify({
                                    source_type: type,
                                    source_identifier: identifier
                                })
                            });
                            
                            if (!response.ok) {
                                const errData = await response.json().catch(() => ({}));
                                throw new Error(errData.error || "Failed to remove source");
                            }
                            
                            showToast("Source Removed", `"${titleText}" has been removed.`, "info");
                            await loadSources();
                            
                        } catch (err) {
                            showToast("Error", err.message, "error");
                            console.error("Remove source error:", err);
                        }
                    });

                    container.appendChild(badge);
                });
            } else {
                container.style.display = "none";
            }

        } catch (err) {
            console.error("Load sources error:", err);
            // On error, still allow chat (graceful degradation)
            currentSourceCount = 0;
            sourceCountEl.textContent = "0";
            sourceBadge.classList.remove("has-sources");
            updateChatState();
            
            const container = document.getElementById("sources-list-container");
            if (container) {
                container.innerHTML = "";
                container.style.display = "none";
            }
        }
    }

    // ===== Clear Chat =====
    clearChatBtn.addEventListener("click", async () => {
        try {
            const response = await fetch("/clear-history", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ session_id: sessionId })
            });

            if (!response.ok) throw new Error("Failed to clear history");

            // Remove all messages except welcome
            const messages = chatBox.querySelectorAll(".message-wrapper:not(.welcome-message)");
            messages.forEach((msg) => msg.remove());

            showToast("Chat Cleared", "Conversation history has been reset.", "info");

        } catch (err) {
            showToast("Error", "Failed to clear chat history.", "error");
            console.error("Clear chat error:", err);
        }
    });

    // ===== Clear Sources =====
    clearSourcesBtn.addEventListener("click", async () => {
        dropdownMenu.classList.remove("show");

        if (!await showConfirm("Clear All Sources", "Are you sure you want to clear all sources? This will delete all uploaded documents and indexed URLs.")) {
            return;
        }

        try {
            const response = await fetch("/clear-sources", {
                method: "POST"
            });

            if (!response.ok) throw new Error("Failed to clear sources");

            // Clear chat too
            const messages = chatBox.querySelectorAll(".message-wrapper:not(.welcome-message)");
            messages.forEach((msg) => msg.remove());

            // Also clear server-side history
            await fetch("/clear-history", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ session_id: sessionId })
            }).catch(() => {});

            // Refresh sources
            await loadSources();

            showToast("Sources Cleared", "All documents and URLs have been removed.", "info");

        } catch (err) {
            showToast("Error", "Failed to clear sources.", "error");
            console.error("Clear sources error:", err);
        }
    });

    // ===== Upload Status Helpers =====
    function showUploadStatus(text) {
        uploadStatusText.textContent = text;
        uploadStatus.classList.add("active");
    }

    function hideUploadStatus() {
        uploadStatus.classList.remove("active");
        uploadStatusText.textContent = "";
    }

    // ===== Toast Notification System =====
    function showToast(title, message, type = "info") {
        const container = document.getElementById("toast-container");

        const toast = document.createElement("div");
        toast.className = `toast toast-${type}`;

        let iconHtml = "";
        if (type === "success") {
            iconHtml = '<i class="fas fa-check"></i>';
        } else if (type === "error") {
            iconHtml = '<i class="fas fa-xmark"></i>';
        } else {
            iconHtml = '<i class="fas fa-info"></i>';
        }

        toast.innerHTML = `
            <div class="toast-icon">${iconHtml}</div>
            <div class="toast-body">
                <div class="toast-title">${escapeHtml(title)}</div>
                <div class="toast-message">${escapeHtml(message)}</div>
            </div>
            <button class="toast-close" aria-label="Close"><i class="fas fa-xmark"></i></button>
        `;

        container.appendChild(toast);

        // Close button
        const closeBtn = toast.querySelector(".toast-close");
        closeBtn.addEventListener("click", () => dismissToast(toast));

        // Auto dismiss after 5 seconds
        setTimeout(() => dismissToast(toast), 5000);
    }

    function dismissToast(toast) {
        if (toast.classList.contains("toast-out")) return;
        toast.classList.add("toast-out");
        toast.addEventListener("animationend", () => {
            toast.remove();
        });
    }

    // ===== Utility Functions =====
    function generateUUID() {
        return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function (c) {
            const r = (Math.random() * 16) | 0;
            const v = c === "x" ? r : (r & 0x3) | 0x8;
            return v.toString(16);
        });
    }

    function escapeHtml(str) {
        const div = document.createElement("div");
        div.textContent = str;
        return div.innerHTML;
    }

    // ===== Custom Confirmation Modal Helper =====
    function showConfirm(title, message) {
        return new Promise((resolve) => {
            const modal = document.getElementById("confirm-modal");
            const titleEl = document.getElementById("modal-title");
            const messageEl = document.getElementById("modal-message");
            const cancelBtn = document.getElementById("modal-cancel-btn");
            const confirmBtn = document.getElementById("modal-confirm-btn");

            titleEl.textContent = title;
            messageEl.textContent = message;
            modal.classList.add("show");

            const handleCancel = () => {
                modal.classList.remove("show");
                cleanup();
                resolve(false);
            };

            const handleConfirm = () => {
                modal.classList.remove("show");
                cleanup();
                resolve(true);
            };

            const cleanup = () => {
                cancelBtn.removeEventListener("click", handleCancel);
                confirmBtn.removeEventListener("click", handleConfirm);
            };

            cancelBtn.addEventListener("click", handleCancel);
            confirmBtn.addEventListener("click", handleConfirm);
        });
    }

    // ===== Initialize =====
    loadSources();
});