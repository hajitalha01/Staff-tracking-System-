(function() {
  var JSON_URL = '/panel/notifications/counts/json/';
  var lastNotifId = 0;
  var lastEmergId = 0;
  var initialLoad = true;
  var pendingQueue = [];
  var popupVisible = false;

  function playBellSound() {
    try {
      var ctx = new (window.AudioContext || window.webkitAudioContext)();
      var now = ctx.currentTime;
      var gain = ctx.createGain();
      gain.connect(ctx.destination);
      gain.gain.setValueAtTime(0.3, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.3);
      var osc1 = ctx.createOscillator();
      osc1.type = 'sine';
      osc1.frequency.setValueAtTime(880, now);
      osc1.connect(gain);
      osc1.start(now);
      osc1.stop(now + 0.3);
      var gain2 = ctx.createGain();
      gain2.connect(ctx.destination);
      gain2.gain.setValueAtTime(0.15, now);
      gain2.gain.exponentialRampToValueAtTime(0.001, now + 0.25);
      var osc2 = ctx.createOscillator();
      osc2.type = 'sine';
      osc2.frequency.setValueAtTime(1320, now);
      osc2.connect(gain2);
      osc2.start(now);
      osc2.stop(now + 0.25);
    } catch (_) {}
  }

  function timeAgo(isoStr) {
    try {
      var now = new Date();
      var then = new Date(isoStr);
      var diff = Math.floor((now - then) / 1000);
      if (diff < 5) return 'Just now';
      if (diff < 60) return Math.floor(diff) + ' seconds ago';
      if (diff < 3600) return Math.floor(diff / 60) + ' minute' + (Math.floor(diff / 60) > 1 ? 's' : '') + ' ago';
      if (diff < 86400) return Math.floor(diff / 3600) + ' hour' + (Math.floor(diff / 3600) > 1 ? 's' : '') + ' ago';
      return Math.floor(diff / 86400) + ' day' + (Math.floor(diff / 86400) > 1 ? 's' : '') + ' ago';
    } catch (_) { return ''; }
  }

  function showEmergencyPopup(alert) {
    if (popupVisible) return;
    popupVisible = true;

    var photoHtml = alert.teacher_photo
      ? '<img src="' + alert.teacher_photo + '" alt="Photo" style="width:48px;height:48px;border-radius:50%;object-fit:cover;border:2px solid #EF4444;">'
      : '<div style="width:48px;height:48px;border-radius:50%;background:#FEE2E2;display:flex;align-items:center;justify-content:center;font-size:1.25rem;font-weight:600;color:#EF4444;border:2px solid #EF4444;">' + (alert.teacher_name ? alert.teacher_name.charAt(0).toUpperCase() : '?') + '</div>';

    var backdrop = document.createElement('div');
    backdrop.id = 'emergencyBackdrop';
    backdrop.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:99999;display:flex;align-items:center;justify-content:center;opacity:0;transition:opacity 0.3s ease;';

    var popup = document.createElement('div');
    popup.id = 'emergencyPopup';
    popup.style.cssText = 'background:#fff;border-radius:16px;box-shadow:0 20px 60px rgba(0,0,0,0.3);width:90%;max-width:480px;max-height:90vh;overflow-y:auto;transform:scale(0.85);transition:transform 0.3s ease;';

    popup.innerHTML =
      '<div style="padding:20px 24px 16px;border-bottom:1px solid #E5E7EB;display:flex;align-items:center;justify-content:space-between;">' +
        '<div style="display:flex;align-items:center;gap:10px;">' +
          '<div style="width:36px;height:36px;border-radius:50%;background:#FEE2E2;display:flex;align-items:center;justify-content:center;font-size:1.1rem;">🚨</div>' +
          '<h3 style="margin:0;font-size:1.05rem;font-weight:600;color:#111827;">Emergency Alert</h3>' +
        '</div>' +
        '<button id="emergencyCloseBtn" style="width:30px;height:30px;border-radius:50%;border:none;background:#F3F4F6;cursor:pointer;display:flex;align-items:center;justify-content:center;font-size:1rem;color:#6B7280;transition:background 0.15s;" onmouseover="this.style.background=\'#E5E7EB\'" onmouseout="this.style.background=\'#F3F4F6\'">✕</button>' +
      '</div>' +
      '<div style="padding:20px 24px;">' +
        '<div style="display:flex;align-items:center;gap:14px;margin-bottom:16px;">' +
          photoHtml +
          '<div>' +
            '<p style="margin:0 0 2px;font-size:0.95rem;font-weight:600;color:#111827;">' + escapeHtml(alert.teacher_name) + '</p>' +
            '<p style="margin:0;font-size:0.8rem;color:#6B7280;">' + escapeHtml(alert.center_name) + '</p>' +
          '</div>' +
        '</div>' +
        '<div style="margin-bottom:14px;">' +
          '<p style="margin:0 0 4px;font-size:0.8rem;font-weight:500;color:#374151;">Location</p>' +
          '<p style="margin:0;font-size:0.85rem;color:#6B7280;line-height:1.4;">' + escapeHtml(alert.center_address) + '</p>' +
        '</div>' +
        '<div style="margin-bottom:14px;background:#F9FAFB;border-radius:10px;padding:12px 14px;border-left:3px solid #EF4444;">' +
          '<p style="margin:0 0 4px;font-size:0.8rem;font-weight:500;color:#374151;">Message</p>' +
          '<p style="margin:0;font-size:0.85rem;color:#6B7280;line-height:1.4;">' + escapeHtml(alert.message) + '</p>' +
        '</div>' +
        '<p style="margin:0;font-size:0.78rem;color:#9CA3AF;"><span id="emergencyTime">' + timeAgo(alert.created_at) + '</span></p>' +
      '</div>' +
      '<div style="padding:14px 24px 20px;border-top:1px solid #E5E7EB;display:flex;gap:10px;justify-content:flex-end;">' +
        '<button id="emergencyViewBtn" style="padding:9px 20px;border-radius:8px;border:none;background:#EF4444;color:#fff;font-size:0.85rem;font-weight:500;cursor:pointer;transition:background 0.15s;" onmouseover="this.style.background=\'#DC2626\'" onmouseout="this.style.background=\'#EF4444\'">✔ View Emergency Details</button>' +
        '<button id="emergencyDismissBtn" style="padding:9px 20px;border-radius:8px;border:1px solid #D1D5DB;background:#fff;color:#374151;font-size:0.85rem;font-weight:500;cursor:pointer;transition:background 0.15s;" onmouseover="this.style.background=\'#F9FAFB\'" onmouseout="this.style.background=\'#fff\'">✖ Close</button>' +
      '</div>';

    backdrop.appendChild(popup);
    document.body.appendChild(backdrop);

    requestAnimationFrame(function() {
      backdrop.style.opacity = '1';
      popup.style.transform = 'scale(1)';
    });

    function removePopup() {
      backdrop.style.opacity = '0';
      popup.style.transform = 'scale(0.85)';
      setTimeout(function() {
        if (backdrop.parentNode) backdrop.parentNode.removeChild(backdrop);
        popupVisible = false;
        showNextFromQueue();
      }, 300);
    }

    document.getElementById('emergencyCloseBtn').addEventListener('click', removePopup);
    document.getElementById('emergencyDismissBtn').addEventListener('click', removePopup);
    document.getElementById('emergencyViewBtn').addEventListener('click', function() {
      window.location.href = '/panel/alerts/';
    });

    backdrop.addEventListener('click', function(e) {
      if (e.target === backdrop) removePopup();
    });

    setInterval(function() {
      var el = document.getElementById('emergencyTime');
      if (el) el.textContent = timeAgo(alert.created_at);
    }, 10000);
  }

  function showNextFromQueue() {
    if (pendingQueue.length === 0) return;
    var next = pendingQueue.shift();
    showEmergencyPopup(next);
  }

  function escapeHtml(text) {
    if (!text) return '';
    var div = document.createElement('div');
    div.appendChild(document.createTextNode(text));
    return div.innerHTML;
  }

  function fetchCounts() {
    var xhr = new XMLHttpRequest();
    xhr.open('GET', JSON_URL);
    xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
    xhr.onload = function() {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          var data = JSON.parse(xhr.responseText);
        } catch (_) { return; }
        updateBadges(data);

        if (initialLoad) {
          lastNotifId = data.max_notification_id;
          lastEmergId = data.max_emergency_id;
          initialLoad = false;
        } else {
          if (data.max_notification_id > lastNotifId) {
            lastNotifId = data.max_notification_id;
            playBellSound();
          }

          if (data.max_emergency_id > lastEmergId) {
            var newAlerts = [];
            for (var i = 0; i < data.emergency_alerts.length; i++) {
              if (data.emergency_alerts[i].id > lastEmergId) {
                newAlerts.push(data.emergency_alerts[i]);
              }
            }
            lastEmergId = data.max_emergency_id;
            for (var j = 0; j < newAlerts.length; j++) {
              pendingQueue.push(newAlerts[j]);
            }
            if (!popupVisible) showNextFromQueue();
          }
        }
      }
    };
    xhr.send();
  }

  function updateBadges(data) {
    var badges = document.querySelectorAll('.badge-count');
    for (var i = 0; i < badges.length; i++) {
      var b = badges[i];
      var parent = b.parentElement;
      if (!parent) continue;
      var title = parent.getAttribute('title') || '';
      if (title === 'Notifications') {
        b.textContent = data.unread_notifications_count;
      } else if (title === 'Emergency Alerts') {
        b.textContent = data.emergency_alerts_count;
      }
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function() {
      fetchCounts();
      setInterval(fetchCounts, 5000);
    });
  } else {
    fetchCounts();
    setInterval(fetchCounts, 5000);
  }
})();
