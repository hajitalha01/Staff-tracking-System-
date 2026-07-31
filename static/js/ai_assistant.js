/* ============================================================
   AI Teacher Assistant — Frontend Logic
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

    var bubbleHtml =
      '<div class="ai-bubble ' + bubbleClass + '">' +
      '<p>' + escapeHtml(text) + '</p>' +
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

  /* ----- Escape HTML to prevent XSS ----- */
  function escapeHtml(str) {
    var div = document.createElement('div');
    div.appendChild(document.createTextNode(str));
    return div.innerHTML;
  }

  /* ----- Handle Send Message ----- */
  function handleSend() {
    if (!inputField || isProcessing) return;

    var text = inputField.value.trim();
    if (!text) return;

    /* Add user message */
    addMessage(text, 'user');
    inputField.value = '';

    /* Show typing indicator */
    isProcessing = true;
    if (sendBtn) sendBtn.disabled = true;
    addTypingIndicator();

    /* Simulate AI response after a short delay */
    setTimeout(function () {
      removeTypingIndicator();
      addMessage(
        'AI Assistant is ready. Backend integration coming soon.',
        'ai'
      );
      isProcessing = false;
      if (sendBtn) sendBtn.disabled = false;
      if (inputField) inputField.focus();
    }, 800);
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
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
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
      e.target !== toggleBtn &&
      !toggleBtn.contains(e.target)
    ) {
      closeChat();
    }
  });
})();