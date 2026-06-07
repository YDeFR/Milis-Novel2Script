/**
 * SSE (Server-Sent Events) EventSource wrapper with auto-reconnect.
 *
 * Exposes a single `connectSSE(taskId)` function. Incoming events are
 * dispatched via `window._sseHandlers` callbacks.
 */

let _sseSource = null;
let _sseReconnectTimer = null;
let _sseTaskId = null;

/**
 * Connect to the SSE stream for a task.
 * Automatically reconnects on error/close.
 *
 * @param {string} taskId
 */
function connectSSE(taskId) {
    // Close existing connection
    disconnectSSE();

    _sseTaskId = taskId;
    const url = `/api/tasks/${taskId}/stream`;

    _sseSource = new EventSource(url);

    _sseSource.onopen = function () {
        console.log('[SSE] Connected for task', taskId);
        clearReconnectTimer();
    };

    // Generic event listener for all known event types
    const eventTypes = [
        'stage_started', 'stage_completed', 'stage_failed',
        'pipeline_started', 'pipeline_complete', 'pipeline_failed',
    ];

    eventTypes.forEach(function (evt) {
        _sseSource.addEventListener(evt, function (e) {
            let data;
            try {
                data = JSON.parse(e.data);
            } catch (err) {
                data = {};
            }
            console.log('[SSE]', evt, data);
            if (window._sseHandlers && window._sseHandlers[evt]) {
                window._sseHandlers[evt](data);
            }
        });
    });

    // On 'pipeline_complete' or 'pipeline_failed', stop reconnecting
    _sseSource.addEventListener('pipeline_complete', function () {
        disconnectSSE();
    });
    _sseSource.addEventListener('pipeline_failed', function () {
        disconnectSSE();
    });

    _sseSource.onerror = function (e) {
        console.warn('[SSE] Connection error, reconnecting in 3s...');
        // EventSource will auto-reconnect, but if it's a hard failure, we do manual reconnect
        if (_sseSource && _sseSource.readyState === EventSource.CLOSED) {
            scheduleReconnect();
        }
    };
}

/**
 * Disconnect the SSE stream.
 */
function disconnectSSE() {
    clearReconnectTimer();
    if (_sseSource) {
        _sseSource.close();
        _sseSource = null;
    }
    _sseTaskId = null;
}

function scheduleReconnect() {
    clearReconnectTimer();
    if (!_sseTaskId) return;
    _sseReconnectTimer = setTimeout(function () {
        console.log('[SSE] Reconnecting...');
        connectSSE(_sseTaskId);
    }, 3000);
}

function clearReconnectTimer() {
    if (_sseReconnectTimer) {
        clearTimeout(_sseReconnectTimer);
        _sseReconnectTimer = null;
    }
}
