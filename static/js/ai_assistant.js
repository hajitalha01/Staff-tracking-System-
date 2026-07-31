/* ============================================================
   SRSP AI Teacher Assistant (Powered by Gemini) — Frontend Logic
   Sends questions to the backend Gemini flow via POST.
   ============================================================ */

(function () {
  'use strict';

  var toggleBtn = document.getElementById('aiAssistantToggle');
  var popup = document.getElementById('aiAssistantPopup');
  var closeBtn = document.getElementById('aiAssistantClose');
  var badge = document.getElementById('aiAssistantBadge');
  var messagesArea = document.getElementById('aiAssistantMessages');
  var inputField = document.getElementById('aiAssistantInput');
  var sendBtn = document.getElementById('aiAssistantSend');
  var statusBar = document.getElementById('aiAssistantStatus');
  var suggestionChips = document.getElementById('aiSuggestionChips');

  var isOpen = false;
  var isProcessing = false;

  /* ----- Open Chat ----- */
  function openChat() {
    if (!popup) return;
    popup.style.display = 'flex';
    isOpen = true;
    if (toggleBtn) toggleBtn.style.display = 'none';
    if (badge) badge.style.display = 'none';
    scrollToBottom();
    if (inputField) inputField.focus();
  }

  /* ----- Close Chat ----- */
  function closeChat() {
    if (!popup) return;
    popup.style.display = 'none';
    isOpen = false;
    if (toggleBtn) toggleBtn.style.display = 'flex';
    if (badge) badge.style.display = 'flex';
    hideStatus();
  }

  /* ----- Scroll Messages to Bottom ----- */
  function scrollToBottom() {
    if (!messagesArea) return;
    messagesArea.scrollTop = messagesArea.scrollHeight;
  }

  /* ----- Get Current Time String ----- */
  function getTimeString() {
    var now = new Date();
    var hours = now.getHours().toString().padStart(2, '0');
    var minutes = now.getMinutes().toString().padStart(2, '0');
    return hours + ':' + minutes;
  }

  /* ----- Add Message to Chat ----- */
  function addMessage(text, sender) {
    if (!messagesArea) return;

    var messageDiv = document.createElement('div');
    messageDiv.className = 'ai-message ' + (sender === 'user' ? 'user' : 'ai');

    var avatarClass = sender === 'user' ? 'user-avatar' : 'ai-avatar';
    var iconClass = sender === 'user' ? 'ti ti-user' : 'ti ti-robot';
    var bubbleClass = sender === 'user' ? 'user-bubble' : 'ai-bubble';

    var avatarHtml =
      '<div class="ai-avatar ' + avatarClass + '">' +
      '<i class="' + iconClass + '"></i>' +
      '</div>';

    var bubbleContent = sender === 'ai'
      ? '<div class="ai-md">' + renderMarkdown(text) + '</div>'
      : '<p>' + escapeHtml(text) + '</p>';

    var bubbleHtml =
      '<div class="ai-bubble ' + bubbleClass + '">' +
      bubbleContent +
      '<span class="ai-timestamp">' + getTimeString() + '</span>' +
      '</div>';

    messageDiv.innerHTML = avatarHtml + bubbleHtml;
    messagesArea.appendChild(messageDiv);
    scrollToBottom();
  }

  /* ----- Add Typing Indicator ----- */
  function addTypingIndicator() {
    if (!messagesArea) return;

    var typingDiv = document.createElement('div');
    typingDiv.className = 'ai-message ai';
    typingDiv.id = 'aiTypingIndicator';
    typingDiv.innerHTML =
      '<div class="ai-avatar ai-avatar">' +
      '<i class="ti ti-robot"></i>' +
      '</div>' +
      '<div class="ai-typing-indicator">' +
      '<span></span><span></span><span></span>' +
      '</div>';

    messagesArea.appendChild(typingDiv);
    scrollToBottom();
  }

  /* ----- Remove Typing Indicator ----- */
  function removeTypingIndicator() {
    var indicator = document.getElementById('aiTypingIndicator');
    if (indicator) indicator.remove();
  }

  /* ----- Show / Hide "AI is thinking..." Status ----- */
  function showStatus() {
    if (statusBar) statusBar.style.display = 'flex';
  }

  function hideStatus() {
    if (statusBar) statusBar.style.display = 'none';
  }

  /* ----- Escape HTML to prevent XSS ----- */
  function escapeHtml(str) {
    var div = document.createElement('div');
    div.appendChild(document.createTextNode(str));
    return div.innerHTML;
  }

  /* ----- Safe Inline Markdown (runs on already-escaped text) ----- */
  function renderInline(text) {
    var t = text;

    /* Inline code spans first, so markdown inside code stays literal */
    t = t.replace(/`([^`]+)`/g, function (m, c) {
      return '<code>' + c + '</code>';
    });

    /* Links: only http(s)/mailto URLs; no quotes/spaces so the href cannot
       break out of the attribute. Rejected URLs stay as literal text. */
    t = t.replace(/\[([^\]]+)\]\(([^()\s]+)\)/g, function (m, label, url) {
      if (/^(https?|mailto):[^\s"'<>]*$/i.test(url)) {
        return '<a href="' + url + '" target="_blank" rel="noopener noreferrer">' + label + '</a>';
      }
      return m;
    });

    /* Bold before italic so **text** is not split by * */
    t = t.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    t = t.replace(/\*([^*]+)\*/g, '<em>$1</em>');

    /* Strikethrough */
    t = t.replace(/~~([^~]+)~~/g, '<del>$1</del>');

    return t;
  }

  /* ----- Safe Markdown to HTML -----
     Security model: the raw Gemini output is HTML-escaped FIRST, then
     formatted by wrapping the escaped text with a fixed set of controlled
     tags (<strong>, <em>, <hN>, <li>, <hr>, <a>, <code>, <del>). Arbitrary
     HTML/JavaScript from Gemini can never enter the page unescaped. */
  function renderMarkdown(text) {
    if (!text) return '';

    var lines = escapeHtml(String(text)).split('\n');
    var html = '';
    var listType = '';
    var paragraph = [];
    var i;

    function closeList() {
      if (listType) {
        html += '</' + listType + '>';
        listType = '';
      }
    }

    function flushParagraph() {
      if (paragraph.length) {
        html += '<p>' + paragraph.join(' ') + '</p>';
        paragraph = [];
      }
    }

    for (i = 0; i < lines.length; i++) {
      var line = lines[i].trim();

      /* Horizontal rule: ---, ***, ___ */
      if (/^(-{3,}|\*{3,}|_{3,})$/.test(line)) {
        closeList();
        flushParagraph();
        html += '<hr>';
        continue;
      }

      /* Headings: # .. ###### */
      var heading = line.match(/^(#{1,6})\s+(.*)$/);
      if (heading) {
        closeList();
        flushParagraph();
        var level = Math.min(heading[1].length, 6);
        html += '<h' + level + '>' + renderInline(heading[2]) + '</h' + level + '>';
        continue;
      }

      /* Unordered list: - or * followed by a space */
      var ul = line.match(/^[-*]\s+(.*)$/);
      if (ul) {
        flushParagraph();
        if (listType !== 'ul') {
          closeList();
          html += '<ul>';
          listType = 'ul';
        }
        html += '<li>' + renderInline(ul[1]) + '</li>';
        continue;
      }

      /* Ordered list: 1. or 1) followed by a space */
      var ol = line.match(/^\d+[.)]\s+(.*)$/);
      if (ol) {
        flushParagraph();
        if (listType !== 'ol') {
          closeList();
          html += '<ol>';
          listType = 'ol';
        }
        html += '<li>' + renderInline(ol[1]) + '</li>';
        continue;
      }

      /* Blank line ends the current block */
      if (line === '') {
        flushParagraph();
        closeList();
        continue;
      }

      /* Plain text: accumulate into a paragraph */
      closeList();
      paragraph.push(renderInline(line));
    }

    flushParagraph();
    closeList();
    return html;
  }

  /* ----- Get CSRF Token from Cookie ----- */
  function getCSRFToken() {
    var cookies = document.cookie.split(';');
    for (var i = 0; i < cookies.length; i++) {
      var cookie = cookies[i].trim();
      if (cookie.indexOf('csrftoken=') === 0) {
        return decodeURIComponent(cookie.substring('csrftoken='.length));
      }
    }
    return '';
  }

  /* ----- Send Question to Backend (Gemini flow) ----- */
  function sendToBackend(question) {
    var endpoint = popup ? popup.getAttribute('data-ai-endpoint') : '';
    if (!endpoint) {
      showError();
      return;
    }

    var body = JSON.stringify({ question: question });

    fetch(endpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': getCSRFToken()
      },
      credentials: 'same-origin',
      body: body
    })
      .then(function (response) {
        return response.json().then(function (data) {
          return { ok: response.ok, data: data };
        });
      })
      .then(function (result) {
        removeTypingIndicator();
        hideStatus();
        if (result.ok && result.data && result.data.success) {
          addMessage(result.data.answer, 'ai');
        } else {
          showError();
        }
        isProcessing = false;
        if (sendBtn) sendBtn.disabled = false;
        if (inputField) inputField.focus();
      })
      .catch(function () {
        removeTypingIndicator();
        hideStatus();
        showError();
      });
  }

  /* ----- Handle Send Message ----- */
  function handleSend() {
    if (!inputField || isProcessing) return;

    var text = inputField.value.trim();
    if (!text) return;

    /* Add user message */
    addMessage(text, 'user');
    inputField.value = '';
    autoResize();

    /* Hide suggested chips once the conversation starts */
    if (suggestionChips) suggestionChips.style.display = 'none';

    /* Show typing indicator + "AI is thinking..." status */
    isProcessing = true;
    if (sendBtn) sendBtn.disabled = true;
    addTypingIndicator();
    showStatus();

    /* Send to backend */
    sendToBackend(text);
  }

  /* ----- Error State ----- */
  function showError() {
    if (!messagesArea) return;

    removeTypingIndicator();
    hideStatus();

    var errorDiv = document.createElement('div');
    errorDiv.className = 'ai-message ai ai-error';
    errorDiv.innerHTML =
      '<div class="ai-avatar ai-avatar">' +
      '<i class="ti ti-alert-triangle"></i>' +
      '</div>' +
      '<div class="ai-bubble ai-error-bubble">' +
      '<p>Something went wrong. Please try again.</p>' +
      '</div>';

    messagesArea.appendChild(errorDiv);
    scrollToBottom();

    isProcessing = false;
    if (sendBtn) sendBtn.disabled = false;
    if (inputField) inputField.focus();
  }

  /* ----- Auto-grow the textarea (up to a max height) ----- */
  function autoResize() {
    if (!inputField) return;
    inputField.style.height = 'auto';
    inputField.style.height = Math.min(inputField.scrollHeight, 120) + 'px';
  }

  /* ----- Reset textarea height on new input ----- */
  if (inputField) {
    inputField.addEventListener('input', autoResize);
  }

  /* ----- Event Listeners ----- */
  if (toggleBtn) {
    toggleBtn.addEventListener('click', openChat);
  }

  if (closeBtn) {
    closeBtn.addEventListener('click', closeChat);
  }

  if (sendBtn) {
    sendBtn.addEventListener('click', handleSend);
  }

  if (inputField) {
    inputField.addEventListener('keydown', function (e) {
      /* Enter = send, Shift+Enter = new line */
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    });
  }

  /* Suggested question chips */
  var chips = document.querySelectorAll('.ai-suggestion-chip');
  for (var c = 0; c < chips.length; c++) {
    chips[c].addEventListener('click', function () {
      var text = this.getAttribute('data-suggestion') || this.textContent;
      if (inputField) inputField.value = text;
      autoResize();
      handleSend();
    });
  }

  /* Close popup on Escape key */
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && isOpen) {
      closeChat();
    }
  });

  /* Close popup when clicking outside */
  document.addEventListener('click', function (e) {
    if (
      isOpen &&
      popup &&
      !popup.contains(e.target) &&
      (!toggleBtn || (e.target !== toggleBtn && !toggleBtn.contains(e.target)))
    ) {
      closeChat();
    }
  });
})();
