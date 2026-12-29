(() => {
  const form = document.querySelector('#process-form');
  const messageInput = document.querySelector('#original-message');
  const characterCount = document.querySelector('#character-count');
  const clearButton = document.querySelector('#clear-button');
  const processButton = document.querySelector('#process-button');
  const notification = document.querySelector('#notification');
  const notificationMessage = notification?.querySelector('.toast-message');
  const dismissButton = notification?.querySelector('.toast-close');
  const loadingIndicator = document.querySelector('#processing-indicator');
  const status = document.querySelector('#workflow-status');
  let dismissTimer;

  if (!form || !messageInput || !characterCount || !clearButton || !processButton || !notification || !notificationMessage) {
    return;
  }

  function updateCharacterCount() {
    characterCount.textContent = `${messageInput.value.length.toLocaleString()} / 2,000`;
  }

  function showNotification(message) {
    notificationMessage.textContent = message;
    notification.hidden = false;
    window.clearTimeout(dismissTimer);
    dismissTimer = window.setTimeout(() => {
      notification.hidden = true;
    }, 5500);
  }

  function setResult(outputId, placeholderId, footnoteId, value, footnote) {
    const output = document.querySelector(`#${outputId}`);
    const placeholder = document.querySelector(`#${placeholderId}`);
    const note = document.querySelector(`#${footnoteId}`);
    output.textContent = value;
    output.hidden = false;
    placeholder.hidden = true;
    note.textContent = footnote;
  }

  function updateDetectionSummary(payload) {
    const counts = Object.fromEntries(payload.detected_categories.map(({ entity_type, count }) => [entity_type, count]));
    const countFor = (types) => types.reduce((sum, type) => sum + (counts[type] || 0), 0);
    const summaryValues = {
      total: payload.total_detected_entities,
      person: countFor(['PERSON']),
      email: countFor(['EMAIL_ADDRESS']),
      phone: countFor(['PHONE_NUMBER', 'IN_PHONE_NUMBER']),
      financial: countFor(['CREDIT_CARD', 'IN_PAN', 'IN_AADHAAR', 'IN_GSTIN', 'IN_BANK_ACCOUNT']),
    };
    Object.entries(summaryValues).forEach(([key, value]) => {
      const counter = document.querySelector(`[data-count="${key}"]`);
      if (counter) counter.textContent = String(value);
    });

    const caption = document.querySelector('#summary-caption');
    const categoryList = document.querySelector('#detected-categories');
    categoryList.replaceChildren();
    if (payload.detected_categories.length === 0) {
      const item = document.createElement('li');
      item.textContent = 'No supported PII categories detected.';
      categoryList.append(item);
    } else {
      payload.detected_categories.forEach(({ entity_type, count }) => {
        const item = document.createElement('li');
        item.textContent = `${entity_type.replaceAll('_', ' ')} · ${count}`;
        categoryList.append(item);
      });
    }
    categoryList.hidden = false;
    caption.textContent = 'Local detector category counts for this request; detected values are not displayed.';
  }

  function clearPreviousResults() {
    status.textContent = 'Waiting for input';
    notification.hidden = true;
    document.querySelector('#redacted-output').textContent = '';
    document.querySelector('#redacted-output').hidden = true;
    document.querySelector('#redacted-placeholder').hidden = false;
    document.querySelector('#redacted-footnote').textContent = 'Waiting for a validated result';
    document.querySelector('#ai-response-output').textContent = '';
    document.querySelector('#ai-response-output').hidden = true;
    document.querySelector('#response-placeholder').hidden = false;
    document.querySelector('#response-footnote').textContent = 'Waiting for an AI response';
    document.querySelectorAll('[data-count]').forEach((counter) => { counter.textContent = '—'; });
    document.querySelector('#detected-categories').replaceChildren();
    document.querySelector('#detected-categories').hidden = true;
    document.querySelector('#summary-caption').textContent = 'Counts show detected categories only; detected values are not displayed.';
  }

  messageInput.addEventListener('input', () => {
    updateCharacterCount();
    clearPreviousResults();
  });

  clearButton.addEventListener('click', () => {
    messageInput.value = '';
    clearPreviousResults();
    updateCharacterCount();
    messageInput.focus();
    showNotification('Message cleared from the editor.');
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (processButton.disabled) return;
    if (!messageInput.value.trim()) {
      showNotification('Enter a message before processing.');
      messageInput.focus();
      return;
    }
    if (messageInput.value.length > 2000) {
      showNotification('Messages must be 2,000 characters or fewer.');
      messageInput.focus();
      return;
    }

    clearPreviousResults();
    processButton.disabled = true;
    messageInput.readOnly = true;
    status.textContent = 'Processing…';
    clearButton.disabled = true;
    processButton.querySelector('.button-label').textContent = 'Processing…';
    loadingIndicator.hidden = false;

    try {
      const response = await fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
        credentials: 'same-origin',
      });
      const payload = await response.json();
      if (payload.redacted_message) {
        setResult('redacted-output', 'redacted-placeholder', 'redacted-footnote', payload.redacted_message, 'Validated locally');
        updateDetectionSummary(payload);
      }
      if (!response.ok) {
        status.textContent = payload.redacted_message ? 'Local results only' : 'Processing failed';
        setResult('ai-response-output', 'response-placeholder', 'response-footnote', payload.error, 'No AI response');
        showNotification(payload.error || 'Message processing failed. Please try again.');
        return;
      }

      status.textContent = 'Complete';
      setResult('ai-response-output', 'response-placeholder', 'response-footnote', payload.ai_response, 'Generated from the redacted message');
      showNotification('Processing complete. Only the validated redacted text was sent to Gemini.');
    } catch (_error) {
      status.textContent = 'Request failed';
      showNotification('The request could not be completed. Check your connection and try again.');
    } finally {
      processButton.disabled = false;
      messageInput.readOnly = false;
      clearButton.disabled = false;
      processButton.querySelector('.button-label').textContent = 'Process Message';
      loadingIndicator.hidden = true;
    }
  });

  document.querySelectorAll('[data-placeholder-link]').forEach((link) => {
    link.addEventListener('click', (event) => {
      event.preventDefault();
      showNotification('Settings will be available in a future phase.');
    });
  });

  dismissButton?.addEventListener('click', () => {
    notification.hidden = true;
    window.clearTimeout(dismissTimer);
  });
})();
